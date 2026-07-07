/* TalentSphere AI frontend.
   Plain JS + fetch, no framework: the app has three lists and two forms,
   so a build step would add more complexity than it removes. State lives
   on the server; the UI re-fetches after every mutation. */

const API = "/api";

// --- tiny helpers -----------------------------------------------------------

const $ = (selector) => document.querySelector(selector);

function toast(message, isError = false) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  el.style.background = isError ? "var(--danger)" : "var(--ink)";
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => (el.hidden = true), 2500);
}

async function api(path, options = {}) {
  // For FormData bodies the browser must set the Content-Type itself
  // (it includes the multipart boundary), so only default to JSON
  // when the body is a plain string.
  const isForm = options.body instanceof FormData;
  const response = await fetch(API + path, {
    headers: isForm ? {} : { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch (_) { /* non-JSON error body */ }
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// --- state ------------------------------------------------------------------

let selectedJobId = null;

// --- jobs -------------------------------------------------------------------

async function loadJobs() {
  const jobs = await api("/jobs");
  const list = $("#job-list");
  list.replaceChildren();

  if (jobs.length === 0) {
    list.append(el("p", "empty", "No jobs yet — add one above."));
    return;
  }

  for (const job of jobs) {
    const item = el("li");
    if (job.id === selectedJobId) item.classList.add("selected");

    const row = el("div", "row");
    row.append(el("span", "name", job.title));

    const actions = el("div");
    const rankBtn = el("button", "ghost", "Rank candidates");
    rankBtn.addEventListener("click", () => showMatches(job.id));
    const delBtn = el("button", "delete", "Delete");
    delBtn.addEventListener("click", () => removeJob(job.id));
    actions.append(rankBtn, delBtn);
    row.append(actions);

    item.append(row, el("p", "snippet", job.description));
    list.append(item);
  }
}

async function removeJob(id) {
  await api(`/jobs/${id}`, { method: "DELETE" });
  if (selectedJobId === id) {
    selectedJobId = null;
    $("#results").replaceChildren();
    $("#results-hint").hidden = false;
  }
  toast("Job deleted");
  loadJobs();
}

$("#job-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/jobs", {
      method: "POST",
      body: JSON.stringify({
        title: $("#job-title").value.trim(),
        description: $("#job-description").value.trim(),
      }),
    });
    event.target.reset();
    toast("Job added");
    loadJobs();
  } catch (error) {
    toast(error.message, true);
  }
});

// --- candidates ---------------------------------------------------------------

async function loadCandidates() {
  const candidates = await api("/candidates");
  const list = $("#candidate-list");
  list.replaceChildren();

  if (candidates.length === 0) {
    list.append(el("p", "empty", "No candidates yet — add one above."));
    return;
  }

  for (const candidate of candidates) {
    const item = el("li");
    const row = el("div", "row");
    row.append(el("span", "name", candidate.name));

    const delBtn = el("button", "delete", "Delete");
    delBtn.addEventListener("click", async () => {
      await api(`/candidates/${candidate.id}`, { method: "DELETE" });
      toast("Candidate deleted");
      loadCandidates();
    });
    row.append(delBtn);

    item.append(row, el("p", "snippet", candidate.profile_text));
    list.append(item);
  }
}

$("#candidate-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const name = $("#candidate-name").value.trim();
  const profileText = $("#candidate-profile").value.trim();
  const file = $("#candidate-file").files[0];

  try {
    if (file) {
      // CV upload path: multipart form to the extraction endpoint.
      const form = new FormData();
      form.append("name", name);
      form.append("file", file);
      await api("/candidates/upload", { method: "POST", body: form });
    } else if (profileText) {
      await api("/candidates", {
        method: "POST",
        body: JSON.stringify({ name, profile_text: profileText }),
      });
    } else {
      toast("Paste a profile or choose a CV file", true);
      return;
    }
    event.target.reset();
    toast("Candidate added");
    loadCandidates();
  } catch (error) {
    toast(error.message, true);
  }
});

// --- matching -----------------------------------------------------------------

async function showMatches(jobId) {
  selectedJobId = jobId;
  loadJobs(); // refresh selection highlight

  const container = $("#results");
  $("#results-hint").hidden = true;
  container.replaceChildren(el("p", "hint", "Ranking…"));

  const mode = $("#hybrid-mode").checked ? "hybrid" : "semantic";

  try {
    const data = await api(`/jobs/${jobId}/matches?limit=20&mode=${mode}`);
    container.replaceChildren();
    container.append(el("p", "results-job", `Ranking for: ${data.job.title}`));

    if (data.matches.length === 0) {
      container.append(el("p", "empty", "No candidates to rank yet."));
      return;
    }

    data.matches.forEach((match, index) => {
      const wrap = el("div", "match");

      const head = el("div", "head");
      // The name is a toggle button: the chevron hints there's more to see.
      const toggle = el("button", "expand");
      toggle.type = "button";
      toggle.setAttribute("aria-expanded", "false");
      const chevron = el("span", "chevron", "\u25B8"); // ▸
      chevron.setAttribute("aria-hidden", "true");
      toggle.append(
        chevron,
        el("span", "rank", `#${index + 1}`),
        document.createTextNode(match.candidate.name)
      );
      // Scores are displayed as percentages for recruiters; negative
      // semantic similarities clamp to 0%.
      const pct = Math.max(0, Math.round(match.score * 100));
      head.append(toggle, el("span", "score-label", `${pct}%`));

      const bar = el("div", "scorebar");
      const fill = el("span");
      fill.style.width = `${pct}%`;
      bar.append(fill);

      wrap.append(head, bar);

      if (match.keyword_score !== null && match.keyword_score !== undefined) {
        const semanticPct = Math.max(0, Math.round(match.semantic_score * 100));
        const keywordPct = Math.round(match.keyword_score * 100);
        wrap.append(
          el("p", "breakdown", `semantic ${semanticPct}% · keyword coverage ${keywordPct}%`)
        );
      }

      const profile = el("p", "snippet profile-full", match.candidate.profile_text);
      profile.hidden = true;
      toggle.addEventListener("click", () => {
        const open = profile.hidden;
        profile.hidden = !open;
        toggle.setAttribute("aria-expanded", String(open));
        chevron.classList.toggle("open", open);
      });

      wrap.append(profile);
      container.append(wrap);
    });
  } catch (error) {
    container.replaceChildren();
    toast(error.message, true);
  }
}

// Re-rank with the new mode if a job is already selected.
$("#hybrid-mode").addEventListener("change", () => {
  if (selectedJobId !== null) showMatches(selectedJobId);
});

// --- init ----------------------------------------------------------------------

loadJobs().catch((e) => toast(e.message, true));
loadCandidates().catch((e) => toast(e.message, true));
