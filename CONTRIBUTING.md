# Contributing to CSSA-DA

Thanks for contributing. This document covers **process**: how to set up, branch,
commit, open pull requests, and cut releases.

| Looking for | Go to |
|---|---|
| What the project is, how to run it | [README.md](README.md) |
| Local Docker workflows | [docs/local-development.md](docs/local-development.md) |
| What to build and when | [docs/roadmap/](docs/roadmap/) |
| Why something is designed a certain way | [docs/design/](docs/design/) |

---

## Table of contents

- [Getting started](#getting-started)
- [Language](#language)
- [Branching model](#branching-model)
- [Commit messages](#commit-messages)
- [Pull requests](#pull-requests)
- [Testing](#testing)
- [Database migrations](#database-migrations)
- [Code style](#code-style)
- [Versioning and releases](#versioning-and-releases)
- [Documentation](#documentation)

---

## Getting started

```bash
uv sync                    # installs the `dev` group by default (api + pipeline + test tooling)
cp .env.example .env       # set OPENAI_API_KEY, DATABASE_URL, CHAT_API_KEY
uv run pytest tests/unit -q
```

Full setup instructions are in the [README](README.md#setup). For running the
stack in Docker (Postgres + migrations + API), see
[docs/local-development.md](docs/local-development.md).

---

## Language

**Everything on GitHub is written in English**: issue titles, pull request titles
and descriptions, and review and comment threads. Commit messages are English too
— see [Commit messages](#commit-messages).

**Issue bodies are the one exception: they are bilingual.** English first, then
the same content in Chinese below a `---` and a `# 中文` heading. Issues are where
someone decides whether to pick work up, so the English has to be there; they are
also where this team argues about design, and that argument is sharper in the
language the team thinks in. Both halves are written as prose — a mechanical
restatement of the other half helps nobody.

The reason is who reads them. This repository already receives pull requests from
contributors outside the club who do not read Chinese. An issue they cannot read
is an issue they cannot pick up, and a review thread they cannot follow is one
they cannot answer. Keeping GitHub in one language is what makes the work
open to them at all.

Documents under `docs/` — roadmaps and design write-ups — stay in Chinese. They
are long-form, written for the team, and lose more in translation than they gain.
Changing that would be a separate and deliberate decision, not a side effect of
this rule.

This applies to new issues and pull requests. Existing Chinese ones are not being
rewritten.

---

## Branching model

`main` is always deployable. All changes land through a pull request; nobody
pushes directly to `main`.

### Naming

```
<category>/<short-description>/<author>
```

Examples:

```
feature/pluggable-retrieval/devin
fix/reranker-score-overflow/devin
chore/contributing-guide/devin
```

### Categories

| Prefix | Use for |
|---|---|
| `feature/` | New functionality |
| `fix/` | Bug fixes |
| `hotfix/` | Urgent production fixes |
| `chore/` | Config, dependencies, docs, refactors |
| `dev/` | Exploratory or experimental work |

> **Use only the prefixes above.** `unit-test.yml` runs on pushes to
> `main`, `feature/**`, `dev/**`, `chore/**` and `fix/**`. A branch named
> `bugfix/...` will not run unit tests on push (it still runs when you open a
> pull request).

### Keeping up to date

Rebase onto `main` rather than merging it in, so history stays linear:

```bash
git fetch origin
git rebase origin/main
# resolve conflicts, then:
git rebase --continue
git push --force-with-lease origin <your-branch>
```

Use `--force-with-lease` rather than `-f`: it refuses to overwrite work you have
not seen. **Never force-push `main`.**

---

## Commit messages

This repository follows [Conventional Commits](https://www.conventionalcommits.org/).
A consistent history lets the changelog and version bumps be generated
automatically once CI/CD is in place.

```
<type>(<scope>): <subject>

[optional body]

[optional footer(s)]
```

### Types

| Type | Meaning | Version impact |
|---|---|---|
| `feat` | New feature | MINOR |
| `fix` | Bug fix | PATCH |
| `perf` | Performance improvement | PATCH |
| `refactor` | Code change with no behaviour change | — |
| `test` | Tests only | — |
| `docs` | Documentation only | — |
| `build` | Dependencies, images, packaging | — |
| `ci` | CI configuration | — |
| `chore` | Anything else | — |

Mark breaking changes with `!` after the type, or a `BREAKING CHANGE:` footer.
Either triggers a MAJOR bump.

### Scopes

Use the module you touched: `api`, `rag`, `retriever`, `reranker`, `generator`,
`pipeline`, `storage`, `eval`, `infra`.

### Subject line

- Imperative mood: "add", not "added" or "adds"
- No trailing period
- Keep under ~72 characters

### Examples

```
feat(api): protect /chat with structured logging, security headers and rate limiting
fix(retriever): return stable doc_id instead of a per-request random UUID
build: lock dependencies with uv and split api/pipeline images
docs(roadmap): split future_plan into platform, data and rag tracks
```

```
feat(api)!: change ChatResponse.sources[].article.id semantics

BREAKING CHANGE: `id` is now a stable corpus doc_id instead of a random UUID.
Clients that persisted the old value must re-fetch.
```

---

## Pull requests

### Before opening

- [ ] Rebased onto the latest `main`
- [ ] Unit tests pass locally
- [ ] Integration tests pass if you touched the database or retrieval path
- [ ] The [generator contract suite](#the-generator-contract-suite) passes, with
      its output in the PR description, if you touched the system prompt, the
      generator model or temperature, the context limits, or how the model's
      input is built
- [ ] New behaviour is covered by tests
- [ ] Breaking changes are flagged in the commit **and** the PR description
- [ ] Roadmap items you completed are ticked in [docs/roadmap/](docs/roadmap/), in
      this PR — see [Finishing a roadmap item](#finishing-a-roadmap-item)
- [ ] The design write-up under [docs/design/](docs/design/) is added or updated in
      the same PR

### CI

| Workflow | Runs on |
|---|---|
| `unit-test.yml` | PRs to `main`; pushes to `main`, `feature/**`, `dev/**`, `chore/**`, `fix/**` |
| `integration-test.yml` | PRs to `main`; pushes to `main` (requires Postgres) |
| `docker-check.yml` | PRs to `main`; pushes to `main` |

All checks must be green before merge.

The [generator contract suite](#the-generator-contract-suite) is deliberately in
none of these. It runs by hand, at the points listed in that section.

### Review and merge

- At least one approving review.
- **Squash and merge** by default — one commit per PR keeps `main` readable, and
  the squashed subject becomes the changelog entry, so make it a valid
  Conventional Commit.
- Use **rebase and merge** only when the individual commits are each meaningful
  and independently valid.
- Delete the branch after merge.

---

## Testing

```bash
uv run pytest tests/unit -q                     # fast, no external services

RUN_INTEGRATION_TESTS=1 \
  DATABASE_URL=postgresql://... \
  uv run pytest tests/integration -q            # requires Postgres + pgvector

RUN_GENERATOR_CONTRACT=1 \
  uv run pytest tests/generator_contract -v     # calls OpenAI for real, see below
```

- `tests/unit/` must not touch the network, the database, or model downloads.
- `tests/integration/` may use a real Postgres with pgvector; mark them with
  `@pytest.mark.integration` (registered in `pytest.ini`).
- `tests/generator_contract/` calls OpenAI with a real `OPENAI_API_KEY`. It is
  marked `@pytest.mark.generator_contract` and skipped unless
  `RUN_GENERATOR_CONTRACT=1`.
- Add a regression test with every bug fix.

### The generator contract suite

**You must run it, and paste its output into the pull request, when you
change** the system prompt, the generator's `model_name` or `temperature`, or
the `context` limits in
[rag-config.yaml](app/core/config/rag-config.yaml), or the code that builds
the model's input
([chatgpt_generator.py](app/services/rag/generator/chatgpt_generator.py)'s
messages, [context_formatter.py](app/services/rag/generator/context_formatter.py)).
**It also runs once before every release tag.** The first line of its output
names the model, temperature and prompt fingerprint it tested; keep that line
in what you paste.

It checks that, given material that is relevant but does not contain the
answer, the generator says the material is insufficient and invents nothing.
That behaviour rests on one line of the prompt, with no code behind it.

It is not in CI on purpose. It is non-deterministic, and a test that sometimes
fails ends up skipped, after which it protects nothing. For the same reason
**a failure is a finding: do not re-run until it passes.** A pass does not
mean the model never hallucinates, only that this configuration did not
obviously break the behaviour. The reasoning, and how to add a case, are in
[refusal-contract.md](docs/design/implemented/refusal-contract.md).

**It guards one direction only.** Every case rewards refusing, so a prompt
that refuses everything also passes 20/20. Until the answerable cases of
ROADMAP_rag.md item 3.2 are in the suite, a change that makes the prompt
more cautious also needs a check, by hand and stated in the pull request,
that questions whose answer *is* in the material still get answered.

---

## Database migrations

**The rule: after a migration runs, the previous version of the code must still
work.**

Rolling back a deploy swaps the container image. It does not touch the database
— the migration that already ran stays applied. A rollback therefore leaves you
with *old code on the new schema*, and if that combination does not work, the
rollback made things worse rather than better.

This is not only about rollbacks. During a rolling deploy some tasks run the new
image while others still run the old one, so old code meets the new schema on
every normal deploy, for a few minutes, whether or not anything went wrong.

The pattern has a name — **expand/contract**, also called parallel change. The
guarantee it gives is **N-1**: one version back, not two.

### Safe in a single deploy

- Adding a table — old code does not know it exists
- Adding a **nullable** column, or one with a default
- Adding an index — but see [Not covered here: locking](#not-covered-here-locking)

### Needs two deploys

| Goal | Deploy 1 | Deploy 2 |
|---|---|---|
| Drop a column | Ship code that no longer reads or writes it (the column stays) | Once stable, migrate to drop it |
| Add a NOT NULL column | Add it nullable, ship code that fills it, then backfill | Add the NOT NULL constraint |
| Change a column type | Add the new column, dual-write, read the new one | Drop the old column |
| Rename a column | Same as "add a new column + drop the old one" | |

**The order matters: the code learns to fill the column first, and the
constraint follows.** A constraint ratifies a fact that already holds — it
cannot create it. Do it the other way round and every writer that has not caught
up breaks the moment the constraint lands.

Roll back at any point in between and the code you return to still agrees with
the schema as it stands.

Two practical notes on the NOT NULL case:

- **Backfill only after deploy 1 has fully rolled out.** Tasks still running the
  old image keep inserting NULLs, so backfilling early accomplishes nothing.
- `SELECT count(*) FROM <table> WHERE <col> IS NULL` must be 0 before deploy 2.
  If it is not, deploy 2's migration fails — which is the right outcome. It
  stops the deploy before it breaks writes.

### Do not rely on `downgrade()`

Alembic generates a `downgrade()` for every migration. It is not an escape
hatch: `downgrade()` on a dropped column recreates the column, but the data that
was in it is gone.

**Roll forward, not back.** The database has one current state and only moves
forward — "return to yesterday's schema" is not an operation that exists. When a
migration turns out to be wrong, ship another one that corrects it.

### Not covered here: locking

The lists above classify changes by *logical* compatibility — whether old code
can still run. There is a second axis, **how long a migration holds a lock**,
which this section does not cover.

The clearest example is the one listed as safe above: `CREATE INDEX` takes a
lock that blocks writes to the table for as long as the build takes. Logically
harmless, operationally a write outage. `CREATE INDEX CONCURRENTLY` avoids it
but cannot run inside a transaction, and `migrations/env.py` wraps every
migration in one.

> At the current scale — thousands of rows — every operation here finishes in
> milliseconds and none of this binds. **Revisit when any table reaches the
> hundred-thousand-row range.** The tools then are `CONCURRENTLY`, validating a
> `CHECK` constraint instead of a direct `SET NOT NULL`, and a `lock_timeout`
> with retries.

### Why a document and not a CI check

For now this is a convention enforced at review. Verifying backward
compatibility automatically — parsing the Alembic operations and diffing them
against what the previous version reads and writes — is not worth building, and
a false negative would give false confidence.

That is not an argument against automation as such. The cheap version does not
try to prove compatibility: it blocks a list of known-dangerous operations
(`drop_column`, `alter_column`, `drop_table`, `drop_constraint`) unless the
migration carries an explicit justification. That is a reasonable next step once
there is a production database to protect.

The reasoning behind the rule is recorded in
[ROADMAP_platform.md](docs/roadmap/ROADMAP_platform.md) item 11.1.

---

## Code style

- Follow PEP 8 and the conventions of the surrounding code.
- Type-annotate public functions. `mypy` is available in the `dev` group.
- Keep comments about **why**, not **what**.
- Docstrings on modules and non-obvious functions; single-line is fine.

> **Known gap:** no linter or formatter is enforced in CI today, and `mypy` has
> no configuration. Ready-to-apply `ruff` + `mypy` configuration, the CI job, and
> a two-step rollout plan are in
> [ROADMAP_platform.md](docs/roadmap/ROADMAP_platform.md) Phase 4.2.
>
> Note what lint will *not* buy you: every significant defect found in this
> project so far has been semantic (a broken id chain, an inconsistent metric, an
> unbounded input), and a linter catches none of those. Treat it as cheap
> insurance, not as a quality strategy — tests and clear contracts do that work.

---

## Versioning and releases

### Milestones are not version numbers

| | Answers | Lives in |
|---|---|---|
| **Milestone** (v1 "runs", v2 "useful", …) | When can we give this to whom | [docs/roadmap/ROADMAP_versions.md](docs/roadmap/ROADMAP_versions.md) |
| **Version number** (`v0.1.0`) | Which exact build is in production right now | Git tags |

They are many-to-one — a single milestone ships many times:

```
Milestone v1 "runs"
  ├── v0.1.0  first deployment
  ├── v0.1.1  refusal-behaviour fix
  └── v0.2.0  reranker swap
```

### Four version coordinates

When something breaks in production you must be able to answer, within a minute:
*which code, which image, which corpus, which models produced this?* All four are
recorded on every `chat_interactions` row (see
[ROADMAP_rag.md](docs/roadmap/ROADMAP_rag.md) Phase 4.5):

| Coordinate | Form | Notes |
|---|---|---|
| Code | Git tag `v0.1.0` | Immutable once pushed |
| Artifact | Image tag = Git SHA | Never deploy `latest` |
| API contract | `/v1/chat` | Tells the frontend which schema applies |
| Data | Corpus `sha256` | Metrics only compare within one corpus |

### Version numbers

Semantic versioning, staying on `v0.x.y` until public launch:

- `x` tracks the milestone (milestone v1 → `v0.1.*`)
- `y` is a patch
- Public launch bumps to `v1.0.0`

The format matters less than the property: **tags are immutable**. To withdraw a
release, publish a new version — never move an existing tag.

### API versioning

Once the frontend consumes `/v1/chat`, any change to the response schema is
breaking. Therefore:

- Version the path: `/v1/chat`
- For a breaking change, run `/v1` and `/v2` **side by side** so clients can
  migrate on their own schedule instead of coordinating a simultaneous release
- Announce removal of an old version ahead of time and record it in the changelog

> The `/v1/` prefix landed in #73 (2026-08-20), while there were still no API
> consumers — the cheapest possible moment. See
> [ROADMAP_rag.md](docs/roadmap/ROADMAP_rag.md) Phase 0.1.

### Cutting a release

```bash
# 1. main is green
# 2. The generator contract suite passes on main (see Testing)
RUN_GENERATOR_CONTRACT=1 uv run pytest tests/generator_contract -v
# 3. Tag
git tag -a v0.1.0 -m "v0.1.0: first internal beta deployment"
git push origin v0.1.0
# 4. Build the image, tagged with the Git SHA
# 5. Run migrations before deploying (ROADMAP_platform item 11)
# 6. Run the smoke test after deploying
```

Automated changelog generation and tagging land with CI/CD
([ROADMAP_platform.md](docs/roadmap/ROADMAP_platform.md) Phase 4). Until then a
hand-maintained changelog tends to rot, so **only tagging is required**.

---

## Documentation

| Writing about | Put it in |
|---|---|
| What to build, in what order, what blocks what | `docs/roadmap/` |
| Why a design was chosen, and the trade-offs | `docs/design/` |
| How to run and operate the project | `README.md`, `docs/local-development.md` |
| How to collaborate | This file |

Roadmaps answer *what and when*; design documents answer *why and how*. Link
between them rather than duplicating content.

### Finishing a roadmap item

An item is not finished when the code merges. It is finished when the next person
can tell that it is done, and why it was built that way. Two things are therefore
part of the same pull request as the code — not a follow-up PR, not a docs-only
branch afterwards:

**1. Tick the box.** Find the item in [docs/roadmap/](docs/roadmap/) — usually in
[ROADMAP_versions.md](docs/roadmap/ROADMAP_versions.md) and in the line's own
roadmap — change `- [ ]` to `- [x]`, and append the date and the PR number:

```markdown
- [x] 0.8 `/chat` 输入体积上限 —— **已落地(2026-09-13,#98)**:body 上限在路由、
      解析和鉴权之前就执行,拒绝路径不碰下游
```

An unticked box that is actually done is worse than no box: it makes the roadmap
something people stop trusting, and then stop reading.

**2. Write the design document.** Add or update the write-up under
[docs/design/implemented/](docs/design/implemented/), then add its row to that
directory's [README.md](docs/design/implemented/README.md) table.

Use the [`design-details-md`](.claude/skills/design-details-md/SKILL.md) skill to
write it — it is a Claude Code skill kept in this repository, and it defines the
house shape for these documents: background first, then one big-picture
walkthrough of the whole flow, then the fundamentals grouped into clusters that
build on each other, then the implementation steps linking back to them. It also
draws the line on detail: concepts, architecture, attack scenarios and the *why*
belong in the document; line-by-line code mechanics do not, so that the document
survives a refactor. The audience is a teammate who does not already know the
framework.

Not every commit needs a new document. A change that only fixes a bug inside a
design that is already written up **updates that document** instead — a document
that no longer matches the code is worse than no document. But a roadmap item that
made a decision — an architecture, a contract, a trade-off someone will ask about
in six months — gets one.
