### Task 7: Architecture Documentation

**Files:**
- Modify: `docs/architecture/MONOREPO_STRUCTURE.md`
- Create: `docs/architecture/dok_learning_pipeline.md`

**Interfaces:**
- Documents new tables, DOK flow, progression analyzer, and pipeline metrics.

- [ ] **Step 1: Create documentation file**

Create `docs/architecture/dok_learning_pipeline.md` with sections:

```markdown
# DOK Learning Pipeline

## SQLite Persistence

Describe `data/learning.sqlite3` and the four tables.

## SIGAA Login

Describe first-login student creation and stable `profile_id`.

## Chat Pipeline

List trace id, prompt classification, DOK classification, RAG/quick answer, persistence, progression analysis, and metrics.

## Cognitive Progression V1

Describe deterministic distribution, dominant level, trend, and observations.

## Operational Notes

Describe `LEARNING_DB_PATH`, `LUMIA_VERSION`, and the existing ChromaDB analytics relationship.
```

- [ ] **Step 2: Link from architecture index**

Add a bullet to `docs/architecture/MONOREPO_STRUCTURE.md` pointing to `dok_learning_pipeline.md`.

- [ ] **Step 3: Run documentation sanity checks**

Run:

```bash
git diff --check docs/architecture/MONOREPO_STRUCTURE.md docs/architecture/dok_learning_pipeline.md
```

Expected: no output.

- [ ] **Step 4: Commit**

Run:

```bash
git add docs/architecture/MONOREPO_STRUCTURE.md docs/architecture/dok_learning_pipeline.md
git commit -m "docs: document dok learning pipeline"
```


