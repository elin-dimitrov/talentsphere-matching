## Why we need class class Base(DeclarativeBase) and instead just to call DeclarativeBase directly?

Examined registry sharing mechanics and centralized configuration benefits
Examined registry sharing mechanics and centralized configuration benefits
Because of how SQLAlchemy 2.0's declarative system is designed: DeclarativeBase isn't meant to be used as a model's parent directly — an immediate subclass of DeclarativeBase is treated as a declarative base, not as a mapped class. The mapping machinery (via __init_subclass__) kicks in one level down: subclass DeclarativeBase once to create your base, and only classes inheriting from that get mapped to tables.

So if you wrote class Job(DeclarativeBase) directly, SQLAlchemy wouldn't map Job to a table at all — it would treat Job itself as a new base class. And if you did it for both models, Job and Candidate would each become separate bases with separate MetaData collections, which breaks the thing that makes the shared base useful.

That shared base gives you concretely:

One MetaData registry. Every model inheriting from Base registers its table in Base.metadata. That's what makes Base.metadata.create_all(bind=engine) in main.py create all tables in one call — and it's the same object Alembic would introspect for migrations later. Two independent bases = two metadata objects = tables silently missing from create_all.

One place for shared configuration. The pass body looks pointless, but it's the hook where cross-cutting model config lives as a project grows: a naming convention for constraints (which Alembic effectively requires), a type_annotation_map to customize how Python types map to column types, or common mixins. For example:

python
class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "fk": "fk_%(table_name)s_%(column_0_name)s",
        # ...
    })
The pattern is the 2.0-style equivalent of the old Base = declarative_base() factory call from SQLAlchemy 1.x — same idea, but as a real class, which plays better with type checkers and IDEs (that's a decent bonus point if the topic comes up, given the project uses the modern Mapped/mapped_column typed syntax throughout).

So the short answer: "DeclarativeBase subclasses become bases, not models — you subclass it once to get a shared registry and MetaData, which is what lets create_all and future Alembic migrations see every table, and it's the natural home for project-wide model config."
## Please explain : class Embedder(Protocol):     def embed(self, texts: Sequence[str]) -> np.ndarray:         """Return one L2-normalized vector per input text, shape (n, dim)."""         ...


Examined structural typing's role in flexible dependency injection patterns
Examined structural typing's role in flexible dependency injection patterns
This is a typing.Protocol — Python's way of formalizing duck typing. Let me unpack each piece and then why it's the linchpin of the whole testing strategy.

What it declares. The class says: "an Embedder is anything with an embed method that takes a sequence of strings and returns a numpy array." The ... (Ellipsis) is just the idiomatic "no body" placeholder for protocol methods — the method is a signature, not an implementation. The docstring rides along to document the contract: one L2-normalized vector per input text, shaped (n, dim).

The crucial property: nobody inherits from it. Look at the two implementations in the project — SentenceTransformerEmbedder and the test suite's FakeEmbedder. Neither declares (Embedder) as a parent. They satisfy the protocol purely by having the right method with the right shape. That's called structural typing ("if it walks like a duck…"), in contrast to nominal typing with abstract base classes, where a class must explicitly inherit from ABC to count. When a type checker like mypy sees a function annotated to accept Embedder, it checks whether the object passed has a matching embed method — inheritance is irrelevant.

Why Protocol instead of an ABC here? Three reasons, and they're worth being able to articulate:

Zero coupling. FakeEmbedder in conftest.py doesn't need to import anything from app.embeddings to be a valid embedder. With an ABC, every implementation must import and inherit from the base — the dependency arrow points the wrong way.
It matches the actual need. An ABC earns its keep when you want shared implementation (concrete helper methods on the base) or runtime enforcement (instantiating an incomplete subclass raises). This project needs neither — there's nothing to share between a real model wrapper and a keyword-counting fake, and the contract is enforced at type-check time.
It documents the seam. The protocol is four lines that tell any reader: this is the entire surface the application depends on for ML. Not sentence-transformers, not torch — one method. Swapping to a hosted embedding API means writing one new class with one method.

Return one L2-normalized vector per input text, shape (n, dim).""" give me exmaples

Orchestrated technical explanation with numeric code examples
Orchestrated technical explanation with numeric code examples
Let's make it concrete with actual numbers.

The shape (n, dim) part — you pass in n texts, you get back a 2-D array with one row per text, each row dim numbers long:

python
embedder.embed(["python developer", "react frontend", "ml engineer"])
n = 3 texts in, dim = 384 for all-MiniLM-L6-v2
→ array of shape (3, 384):
[[ 0.021, -0.043, 0.011, ..., 0.007],   ← vector for "python developer"
[-0.015,  0.038, 0.052, ..., -0.019],  ← vector for "react frontend"
[ 0.033, -0.011, 0.048, ..., 0.024]]   ← vector for "ml engineer"
So result[0] is the embedding of the first text, result[0][5] is its 6th coordinate. In the tests, the FakeEmbedder returns shape (n, 5) — same contract, tiny dimension.

The L2-normalized part — L2 norm is just the vector's geometric length (Euclidean): ‖v‖ = √(v₁² + v₂² + ... + v_dim²). "L2-normalized" means each row has been divided by its own length, so every vector's length is exactly 1.0 — a unit vector. Tiny example in 3 dimensions: