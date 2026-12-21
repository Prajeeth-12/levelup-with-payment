# LevelUP + Obsidian Knowledge Graph Upgrade Plan (AWS Cloud-Ready HLD, LLD & UX)

> **Goal:** Run **LevelUP** as a **cloud-native AWS SaaS** that syncs with a user's **Obsidian Vault** (`.md` notes + `[[wikilinks]]`), stores raw markdown in **Amazon S3**, indexes structured links & mastery in **Amazon RDS (PostgreSQL)**, powers vault-aware AI tools, and renders an **interactive Mastery & Knowledge Graph directly inside the web app**.

---

## 1. Where Obsidian Fits in a Cloud Architecture

Because LevelUP runs on **AWS** (not on the user's local filesystem), the backend cannot directly read `C:\Users\...`:

| Layer | Where It Lives | Responsibility |
| :--- | :--- | :--- |
| **User's Local Vault** | User's PC / Obsidian app | User writes & organizes `.md` notes offline in Obsidian as usual. |
| **Browser / CLI Sync Bridge** | React (`webkitdirectory` folder picker / `.zip` upload) | Browser hashes `.md` files locally, uploads **only changed markdown files** to AWS via presigned S3 URLs or `/api/v1/vault/sync`. |
| **Raw Markdown Storage** | **Amazon S3** (`s3://<bucket>/vaults/{user_id}/...`) | Durable, low-cost cloud storage for raw `.md` files, resumes, and exported roadmap bundles. |
| **Structured Index, Links & Mastery** | **Amazon RDS (PostgreSQL)** (`vault_notes`, `note_links`, `skills`, `roadmaps`, `tasks`) | Fast relational queries, `[[wikilink]]` graph edges, Free/Pro `QuotaGuard`, and full ACID transactions. |

---

## 2. AWS Cloud High-Level Design (HLD)

```mermaid
flowchart LR
    subgraph CLIENT["User Device"]
        OBS["Obsidian Vault (.md files)"]
        FE["LevelUP React SPA\n(Folder Picker / Graph UI / Ask AI)"]
        OBS <-->|"Select folder / Drop .zip\nExport .md bundle"| FE
    end

    subgraph AWS["AWS Cloud Infrastructure"]
        CF["CloudFront + S3\n(Static Frontend)"]
        API["App Runner / ECS Fargate\n(FastAPI 4-Layer Backend)"]
        S3[("Amazon S3\nRaw .md Notes & Resumes")]
        RDS[("Amazon RDS PostgreSQL\n3NF Schema + vault_notes + note_links")]
        AI["LLMProvider Strategy\n(Amazon Bedrock / OpenAI-Compatible)"]
    end

    FE -->|"HTTPS + Auth Token"| API
    FE -->|"Direct Upload (Presigned URL, optional)"| S3
    API -->|"Read / Write .md"| S3
    API -->|"SQLAlchemy + UnitOfWork"| RDS
    API -->|"Quiz / RAG / Gap Check"| AI
```

### AWS Services Mapping (Minimal & Production-Ready)
* **Amazon S3:** Stores raw `.md` vault files (`vaults/{user_id}/{file_path}`), uploaded resumes, and generated roadmap `.zip` exports.
* **Amazon RDS (PostgreSQL):** Stores all 3NF relational tables (`users`, `skills`, `roadmaps`, `tasks`, `plans`, `subscriptions`, `payment_transactions`, `usage_quotas`, `vault_notes`, `note_links`). Local dev & tests still use SQLite with zero config.
* **AWS App Runner / ECS Fargate:** Runs the containerized FastAPI backend (`uvicorn`).
* **Amazon CloudFront + S3:** Hosts the built Vite/React frontend (`frontend/dist`).
* **Amazon Bedrock (optional via `LLMProvider` Strategy):** Swaps in Claude/Titan/Llama models via config without changing business logic.
* **Amazon SQS (optional scale step):** Decouples bulk 500+ note `.zip` indexing into a background worker if needed later.

---

## 3. Minimal 3NF DBMS Extensions (PostgreSQL / SQLite)

Only **two new tables** are added to [models.py](file:///c:/WORKS/VsCode/LevelUp/backend/app/domain/models.py):

```mermaid
erDiagram
    USERS ||--o{ VAULT_NOTES : "owns"
    USER_SKILLS ||--o{ VAULT_NOTES : "linked to (optional)"
    VAULT_NOTES ||--o{ NOTE_LINKS : "links from (source_note_id)"
    VAULT_NOTES ||--o{ NOTE_LINKS : "links to (target_note_id)"
```

| Table | Key Columns & Constraints | Purpose |
| :--- | :--- | :--- |
| `vault_notes` | `id (PK)`, `user_id (FK -> users.id CASCADE)`, `user_skill_id (FK SET NULL)`, `file_path`, `title`, `s3_key`, `tags_json`, `content_excerpt`, `content_hash`, `updated_at`, **`UNIQUE(user_id, file_path)`** | Tracks note metadata, S3 pointer (`s3_key`), skill mapping, and SHA-256 `content_hash` for incremental cloud sync. |
| `note_links` | `id (PK)`, `user_id (FK CASCADE)`, `source_note_id (FK -> vault_notes.id CASCADE)`, `target_title`, `target_note_id (FK -> vault_notes.id SET NULL)` | Stores parsed `[[wikilinks]]` for fast in-app graph edges (`GET /api/v1/graph`). |

> **Why split S3 + RDS?** S3 holds full raw markdown files at pennies per GB, while RDS holds compact metadata, hashes, excerpts, and graph edges for millisecond queries.

---

## 4. Low-Level Design (LLD)

### Target Module Structure

```text
backend/app/
├── domain/
│   ├── models.py                # + VaultNote, NoteLink ORM models
│   └── markdown_parser.py       # Pure parser: frontmatter, [[wikilinks]], #tags, - [ ] tasks
├── adapters/
│   └── storage/
│       └── blob_store.py        # Strategy: BlobStore ABC (S3BlobStore, LocalMemoryBlobStore)
├── repositories/
│   └── vault_repo.py            # VaultRepository (upsert notes, prune deleted, search)
└── modules/
    ├── vault/
    │   ├── use_cases.py         # SyncVaultUseCase (incremental hash diff), ExportRoadmapBundleUseCase
    │   └── router.py            # POST /api/v1/vault/sync, GET /api/v1/vault/notes, GET /export
    └── graph/
        ├── builder.py           # Pure GraphBuilder: merges Roadmap/Skills + VaultNotes -> {nodes, edges}
        └── router.py            # GET /api/v1/graph?mode=all|skills|vault
```

### LLD Patterns & Class Diagram

```mermaid
classDiagram
    class BlobStore {
        <<interface>>
        +put_object(key, data)
        +get_object(key) bytes
        +delete_object(key)
    }
    class S3BlobStore
    class MemoryBlobStore
    BlobStore <|.. S3BlobStore
    BlobStore <|.. MemoryBlobStore

    class SyncVaultUseCase {
        -uow: UnitOfWork
        -store: BlobStore
        +execute(user_id, files) SyncReport
    }

    class GraphBuilder {
        +build(skills, roadmaps, notes, links, mode) GraphPayload
    }

    SyncVaultUseCase --> BlobStore
    SyncVaultUseCase --> UnitOfWork
```

| Pattern | Component | Why It Keeps Code Clean & Testable |
| :--- | :--- | :--- |
| **Strategy (`BlobStore`)** | `S3BlobStore` (prod AWS via `boto3`) / `MemoryBlobStore` (local dev & `pytest`) | Business logic never imports `boto3` directly; all tests run offline and instantaneously with `MemoryBlobStore`. |
| **Pure Functional Core** | `markdown_parser.py` & `GraphBuilder` | Deterministic markdown parsing and `{nodes, edges}` construction with zero AWS/DB dependencies. |
| **Incremental Hash Sync** | `SyncVaultUseCase` | Compares client/uploaded SHA-256 `content_hash` against `vault_notes.content_hash`—uploads to S3 and re-parses **only modified files**, pruning deleted paths in one `UnitOfWork` commit. |
| **QuotaGuard** | `QuotaGuard.require_pro` | Enforces Free (`20` synced notes) vs. Pro (unlimited notes, Vault Quiz, Vault-Aware Gap Check) cleanly at router entry. |

---

## 5. How Users Interact With It in the Cloud

```mermaid
sequenceDiagram
    actor U as Learner
    participant OBS as Local Obsidian Folder
    participant FE as LevelUP React SPA (CloudFront)
    participant API as FastAPI (App Runner / ECS)
    participant S3 as Amazon S3
    participant DB as Amazon RDS (PostgreSQL)

    U->>FE: Opens Skills -> Graph View -> Clicks "Sync Obsidian Folder"
    FE->>OBS: Browser folder picker reads *.md (ignores images/videos)
    FE->>FE: Computes SHA-256 per .md file
    FE->>API: POST /api/v1/vault/sync (changed files + full file_path manifest)
    API->>S3: Put changed .md objects (vaults/{uid}/{path})
    API->>DB: Upsert vault_notes + note_links, prune removed paths (1 transaction)
    API-->>FE: Sync summary (added, updated, deleted)

    FE->>API: GET /api/v1/graph?mode=all
    API->>DB: Query UserSkills + Roadmaps + VaultNotes + NoteLinks
    API-->>FE: Return {nodes, edges}
    FE-->>U: Interactive color-coded Graph + Node Inspector Drawer
```

### User Actions in Browser
1. **Sync From Any Browser (`Skills` → `Graph` → `Sync Obsidian Folder`):**
   * User selects their Obsidian folder once via the browser folder picker (`webkitdirectory`) or uploads a `.zip`.
   * Only `.md` files are read; unchanged files are skipped via SHA-256 hash; changed files save to **Amazon S3** and index into **RDS PostgreSQL**.
2. **Explore Visual Knowledge & Mastery Graph (`Skills` → `Graph` tab):**
   * Toggle **`All`**, **`Skill Mastery`**, or **`Obsidian Notes`**.
   * Click any node to preview the `.md` note (fetched cleanly from S3/excerpt), check subskills, run **Quiz Me From My Notes**, or create a Kanban task.
3. **Export Roadmaps Back to Obsidian (`Planner` → `Export .md Bundle`):**
   * Downloads a clean `.zip` (or uses browser folder write access) containing linked `.md` files for each roadmap phase and skill to drop straight into Obsidian.

---

## 6. Minimal 3-Phase Cloud Build Plan

| Phase | Scope | Key Deliverables & Verification |
| :--- | :--- | :--- |
| **Phase A: Cloud Storage & Vault Schema** | `BlobStore` (`S3BlobStore` + `MemoryBlobStore`), `vault_notes` + `note_links` models, Alembic migration, `markdown_parser.py`, `SyncVaultUseCase` | `pytest` with `MemoryBlobStore` verifying incremental hash skip, S3 key mapping, `[[wikilinks]]`, pruning, and rollback. |
| **Phase B: Graph API & Vault AI Tools** | `GraphBuilder`, `GET /api/v1/graph`, `POST /api/v1/ai-coach/vault-quiz` (Pro), `.zip` markdown export | `pytest` verifying merged DB+Vault graph, mastery colors, and `402` Pro quota gates. |
| **Phase C: In-App Graph UI & Folder Sync** | `Skills` `Cards / Graph` toggle, browser `.md` folder picker + `.zip` upload, interactive Graph canvas, Node Inspector Drawer | Vitest tests + `npm run build` + browser verification. |
