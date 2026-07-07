## Ok, great it quite better now. Question what will happen if more than 4 or 5 people using the service wouldn't then need it async approach?


Evaluated scaling thresholds and identified practical production solutions
Evaluated scaling thresholds and identified practical production solutions
Short answer: no — 4–5 concurrent users is nowhere near the point where async matters, and async wouldn't even be the right fix for this app's actual bottlenecks. This is worth understanding precisely, because it's a classic interview probe.

What happens right now with 5 simultaneous users. The endpoints are plain def, so FastAPI runs each request in a threadpool (AnyIO's default is 40 worker threads). Five concurrent requests simply occupy five threads and run in parallel. Match requests are milliseconds of numpy; the only slow operation is creating a job/candidate, because that runs embedding inference (tens to a couple hundred ms on CPU). Even if all five users upload CVs at the same instant, they queue on CPU cores at worst — nobody errors, a request just occasionally takes half a second instead of 100 ms. And note the GIL isn't the blocker here: PyTorch releases it inside its C++ kernels, so inference in threads genuinely runs in parallel.

Why converting to async def wouldn't help — and would actually hurt. Async shines when requests spend their time waiting on I/O (external APIs, slow DBs) and you have hundreds or thousands of concurrent connections — one event loop juggles them all instead of one thread each. This app's slow work is CPU-bound (inference) and its DB calls are sync SQLAlchemy. If you naively wrote async def and called those inside, they'd run on the event loop itself, blocking it — and then one person uploading a CV would freeze every other user's requests until inference finished. So the sync-in-threadpool design isn't a shortcut; it's the correct choice for this workload. Genuinely going async would require async SQLAlchemy with an async driver plus pushing inference into an executor — real complexity purchasing nothing at this scale.

What actually breaks first as users grow, in order:

SQLite's single-writer lock — around dozens of concurrent writers you'd start seeing "database is locked" contention. Fix: Postgres (a connection-string change plus a migration, thanks to SQLAlchemy).
CPU saturation from inference — many simultaneous uploads compete for cores and latency climbs. Fix isn't async, it's more processes (uvicorn --workers 4 uses more cores, caveat: each loads its own ~90 MB model copy) and, properly, moving embedding into a background job queue — API stores the row instantly, a worker embeds it, candidate becomes matchable seconds later. Your RabbitMQ/message-broker prep is exactly this pattern.
Only at hundreds+ of concurrent connections doing I/O-heavy work does async-per-se become the win.
The one-liner to deliver in the interview if asked: "Async solves waiting, not working. This app's cost is CPU-bound inference, so sync endpoints in FastAPI's threadpool are correct — async here would block the event loop. The real scaling path is Postgres for write concurrency and a message queue for embedding, and the architecture already isolates both behind seams that make those swaps cheap." That answer — knowing when async doesn't help — signals more seniority than reflexively reaching for it.

This is prep-file territory too (Q18 covers the core of it), so you're already set there.
## Since we have vectors data why we don't use postgresql?


Weighed SQLite's simplicity against PostgreSQL's vector capabilities
Weighed SQLite's simplicity against PostgreSQL's vector capabilities
Fair challenge — and pgvector would absolutely be the answer at scale. Not using it here is a deliberate trade-off, and the reasoning is worth having crisp because "why not Postgres + pgvector?" is a very likely interview question.

What pgvector buys you. A vector column type, SQL-native similarity operators (ORDER BY embedding <=> :query LIMIT 10 — that <=> is cosine distance), and crucially ANN indexes (HNSW/IVFFlat) that find nearest neighbors in roughly logarithmic time instead of scanning every row. It also combines vector search with ordinary SQL filtering in one query — "nearest candidates where location = Sofia and years >= 5" — which is where dedicated vector stores get awkward.

Why the prototype doesn't need any of that yet. The current dataset is hundreds, maybe thousands of candidates. A brute-force numpy dot product over 1,000 × 384-dim vectors takes well under a millisecond — genuinely faster than a network round-trip to Postgres. ANN indexes exist to avoid scanning millions of vectors; below tens of thousands, exact brute force is both faster and more accurate (ANN is approximate — it trades a little recall for speed, a cost worth paying only when exact search becomes too slow). So at this scale, pgvector would add a running database server, connection management, and docker-compose to the reviewer's setup — real friction — while delivering literally nothing measurable. The task explicitly rewards a smaller, well-reasoned solution over a complex one.

Where the crossover happens. The README documents this as a ladder: JSON-in-SQLite (now) → binary blobs (~10× less decode overhead, trivial change) → Postgres + pgvector once you need either write concurrency (SQLite's single-writer lock, from the async discussion) or vector-indexed search at ~50k–100k+ rows → dedicated vector store (Qdrant/Weaviate/pinecone-style) only at millions of vectors or multi-tenant scale. Notably, the two triggers for Postgres — concurrent writes and vector volume — tend to arrive together as usage grows, which is why pgvector is such a popular sweet spot: one boring, well-understood database solves both.

And the migration is deliberately cheap. Because storage is behind SQLAlchemy and scoring is isolated in matching.py, moving to pgvector means: change the connection string, swap the JSON column for a Vector(384) type, and replace the in-Python ranking call with an ORDER BY <=> query. The API, schemas, embedding layer, frontend, and most tests don't change. That's the design point worth emphasizing — the prototype doesn't use pgvector, but it's built so adopting it is a small PR, not a rewrite.

The interview one-liner: "We do have vector data, but we have thousands of vectors, not millions — brute-force exact search in numpy beats an indexed database round-trip at this size, and SQLite keeps the reviewer's setup to one command. pgvector is explicitly the documented next step, and the storage/scoring seams make that migration a connection string, a column type, and one query."

If you want, I can add a short "why not pgvector yet" sentence into the README's storage paragraph so the reasoning is visible to the reviewer before they even ask — it's two lines. But I'd stop short of actually adding Postgres to the project; it would work against the "right-sized solution" story you're telling.

yes, please . Add it that clarificcation


Ran 2 commands, edited a file, read a file
Ran 2 commands, edited a file, read a file
Done — two files updated:

README — the storage paragraph now explicitly poses and answers "why not Postgres + pgvector from the start, given the data is vectors?": ANN indexing solves a problem this dataset doesn't have (below tens of thousands of vectors, exact brute force is faster and more accurate), a database server adds setup friction for the reviewer, and the migration path is spelled out as deliberately cheap — connection string, Vector(384) column, one ORDER BY embedding <=> :query query.

walkthrough-prep.md — Q15 was rewritten to cover this exact question, including the detail that the two triggers for Postgres (write concurrency and vector volume) tend to arrive together, which is why pgvector is such a common sweet spot.

Only README.md changed in the actual repo, so that's the one file to copy over — no code, no test changes.

This kind of preemptive clarification is exactly the right instinct, by the way: the reviewer reading "here's the question you were about to ask, and here's my reasoning" is one of the strongest signals a take-home README can send. The project's in a really solid state — I'd resist adding much more and instead spend remaining time on running it end-to-end yourself and rehearsing the prep questions. And the last mechanical steps before submitting: export this conversation into ai-logs/, adjust the README's AI-usage section to your voice, push, and send the link.