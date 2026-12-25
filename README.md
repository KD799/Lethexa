<div align="center">

<img src="frontend/public/lethexa-logo.png" alt="LETHEXA Logo" width="120" />

# LETHEXA

### Automated PII Discovery, Safe DSR Orchestration & Verifiable AI/RAG Erasure

**Self-hostable privacy engineering infrastructure built for India's DPDP Act 2023 (Rules 2025) and EU GDPR.**

[![Backend Tests](https://img.shields.io/badge/backend%20tests-48%20passed-00A8FF?style=flat-square)](#verified-metrics--release-gates)
[![Detector Tests](https://img.shields.io/badge/detector%20tests-101%20passed-00D4FF?style=flat-square)](#verified-metrics--release-gates)
[![Synthetic Benchmark](https://img.shields.io/badge/PII%20precision%20%2F%20recall-100%25%20%2F%20100%25-10B981?style=flat-square)](#detector-accuracy--threshold-sensitivity)
[![Stack](https://img.shields.io/badge/stack-FastAPI%20%7C%20Next.js%20%7C%20PostgreSQL%20%7C%20pgvector-050D1F?style=flat-square)](#tech-stack)

</div>

---

## Executive Summary

Modern startups scatter personal data (emails, phone numbers, PAN, Aadhaar, payment cards, IP addresses, support notes) across transactional PostgreSQL databases, object storage (S3), and AI **Retrieval-Augmented Generation (RAG)** vector stores.

When a user exercises a **Right to Erasure** or **Right to Access** under **India's DPDP Act 2023 / Rules 2025** or **GDPR**, engineering teams typically fall back on ad-hoc, unversioned SQL scripts — risking broken foreign keys, violated tax/audit retention laws, silent partial deletes, and forgotten vector embeddings still surfaced by AI assistants.

**LETHEXA** replaces ad-hoc scripts with a **self-hostable, VPC-ready execution engine**:

1. **Discover** sensitive columns using read-only connectors and multi-signal detectors (regex + Verhoeff + Luhn + contextual rules + optional Presidio NER) — persisting **metadata only** (zero raw customer values stored during scanning).
2. **Orchestrate** Data Subject Requests (DSRs) through a guarded **7-state workflow** with identity verification, foreign-key graph traversal, topological dry-run previews, **Four-Eyes separation-of-duties approval**, and GST/RBI/Rule 8(3) retention safeguards.
3. **Verify AI/RAG Erasure** by deleting `pgvector` embeddings and source chunks inside an atomic SQL transaction, then running automated **metadata + k-NN cosine similarity canary probes** anchored to a tamper-evident **SHA-256 hash-chained audit ledger** and ReportLab **PDF evidence report**.

> **Positioning & Legal Guardrail:** LETHEXA is a technical privacy engineering and orchestration platform — **not** legal advice, statutory certification, or a guarantee of absolute legal compliance. Verification probes provide **retrieval-based technical evidence** against indexed vector stores, **not** LLM model weight unlearning or mathematical proof of erasure across external caches, summaries, or chat logs.

---

## Why LETHEXA Wins (Market Wedge)

| Segment | What They Do | The Gap LETHEXA Fills |
|---|---|---|
| **Consent Managers** *(e.g., DPDP consent banners/artifacts)* | Capture consent & emit withdrawal webhooks | Provide no backend engine to locate, mask, delete, or verify database & vector data |
| **Enterprise DSPM Suites** *(e.g., BigID, OneTrust, Securiti)* | Heavy, high-ACV governance dashboards | Long sales cycles; rarely enforce atomic multi-table execution + live `pgvector` canary verification |
| **LETHEXA** | **Developer-first, self-hostable execution engine** | Plugs into consent webhooks, runs inside a startup's VPC, enforces safe transactional execution + Four-Eyes RBAC, and produces verifiable AI/RAG erasure evidence |

---

## Architecture

```mermaid
flowchart LR
    U["DPO / Operator / Approver"] --> UI["Next.js Console<br/>(Data Map, DSRs, AI/RAG, Audit)"]
    CM["Consent Manager<br/>Webhook"] --> API["FastAPI Orchestrator<br/>(RBAC, 7-State FSM, Safety Gates)"]
    UI --> API

    API --> DISC["Read-Only Discovery<br/>(Regex, Luhn, Verhoeff, NER)"]
    DISC -->|"SELECT-only"| SRC[("Customer PostgreSQL<br/>/ Supabase + pgvector")]
    DISC -->|"Read-only stream"| S3[("AWS S3 Buckets<br/>(CSV / JSON / Logs)")]

    API --> APP[("lethexa_app DB<br/>(Metadata, HMAC Hashes,<br/>Scan History, Audit Chain)")]
    API --> EXEC["Scoped Executor<br/>(Single BEGIN..COMMIT / ROLLBACK)"]
    EXEC -->|"HARD_DELETE /<br/>MASK_ANONYMIZE"| SRC
    EXEC -->|"Atomic vector delete +<br/>QA-09 Canary Probe"| SRC

    API --> PDF["ReportLab PDF<br/>Evidence Report"]
```

### Non-Negotiable Safety Gates (`P0`)
- **Read-Only Discovery (`QA-01`):** Active canary write-probe verifies discovery roles cannot write to customer databases.
- **Zero-Raw-PII Scanning:** Raw sample values are classified in memory and immediately discarded. Only schema metadata, categories, confidence scores, and counts are written to `lethexa_app`.
- **Topological Dry-Run Preview:** Foreign-key dependency expansion orders child rows before parents and displays row counts + `HARD_DELETE` vs. `MASK_ANONYMIZE` policies before execution.
- **Four-Eyes Approval Gate:** Requesters/operators cannot approve their own deletions; independent `REVIEWER` / `ADMIN` approval is mandatory.
- **Atomic Single-Transaction Execution (`FR-10`):** Requires explicit `confirm_permanent=true` + prior rolled-back dry-run. Any mid-transaction error triggers a full `ROLLBACK` (zero partial wipes).
- **Partial-Completion Honesty:** If external sources outside the SQL transaction (e.g., read-only S3 buckets) are registered, execution reports `completion_status: "partially_completed"` with `unresolved_systems` rather than falsely claiming complete erasure.
- **Tamper-Evident Audit Ledger (`FR-11`):** Append-only SHA-256 hash chain serialized with PostgreSQL advisory locks; optional S3 Object Lock root anchoring.
- **Keyed Subject Hashing:** Evidence reports, inactivity scans, and OTP checks use domain-separated **HMAC-SHA256** (`HMAC_SUBJECT_KEY`) instead of plain guessable SHA-256 hashes.

---

## Verified Metrics & Release Gates

All metrics below are generated from synthetic test datasets (zero real customer PII) and reproducible from this repository:

| Release Gate / Metric | Target | Current Result | Verification Command |
|---|---:|---:|---|
| Column Precision *(synthetic, 62 cols)* | ≥ 90.0% | **100.0%** | `python -m detectors.accuracy_check` |
| Column Recall *(synthetic, 62 cols)* | ≥ 85.0% | **100.0%** | `python -m detectors.accuracy_check` |
| Detector Unit & Boundary Tests | 100% pass | **101 passed, 1 xfailed** | `pytest detectors/tests -q` |
| Backend API, MongoDB & Chaos Rollback Tests | 100% pass | **48 passed** | `pytest backend/tests -q` |
| Zero-Raw-PII Gate *(scanning & audit tables)* | 0 hits | **PASS (0 hits / 40 rows)** | `python backend/scripts/check_zero_raw_pii.py` |
| Audit Chain Integrity & Tamper Detection | 100% detect | **PASS (18/18 valid, 4/4 caught)** | `python backend/scripts/check_audit_chain.py` |
| Live `pgvector` Erasure & Canary Probe | 0 residual hits | **Verified live on Supabase** | UI → **AI / RAG** (`FR-13`) |
| Frontend TypeScript Check | 0 errors | **0 errors** | `npx tsc --noEmit` |

---

## Detector Accuracy & Threshold Sensitivity

Measured on a deterministic synthetic dataset (`seed 2026`, `200` customers, `10` tables, `62` columns — `16` hold PII). All results are based on synthetic data and do not represent real-world detection accuracy.

### Per-Category Breakdown (`DEFAULT_MIN_RATIO = 0.9` / `90%`)

| Category | Found | Missed | Wrong | Precision | Recall | Values Detected |
|---|---:|---:|---:|---:|---:|---:|
| `EMAIL` | 3 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| `PHONE` | 4 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| `PAN` | 2 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| `AADHAAR` | 1 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| `CREDIT_CARD` | 1 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| `IP_ADDRESS` | 1 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| `DATE_OF_BIRTH` | 1 | 0 | 0 | 100.0% | 100.0% | n/a (uses column name) |
| `NAME` | 2 | 0 | 0 | 100.0% | 100.0% | 100.0% |
| `ADDRESS` | 1 | 0 | 0 | 100.0% | 100.0% | 100.0% |

### Look-Alike Columns Filtered Out

| Column | Values Flagged | Checked | Share |
|---|---:|---:|---:|
| `payments.payment_ref` | 31 | 301 | 10.3% |
| `delivery_logs.tracking_number` | 27 | 301 | 9.0% |

### Threshold Sensitivity Sweep

| Threshold | Precision | Recall | Wrong Flags | Missed |
|---|---:|---:|---:|---:|
| 5% | 88.9% | 100.0% | 2 | 0 |
| 10% | 94.1% | 100.0% | 1 | 0 |
| 20% | 100.0% | 100.0% | 0 | 0 |
| 30% | 100.0% | 100.0% | 0 | 0 |
| 50% | 100.0% | 100.0% | 0 | 0 |
| 70% | 100.0% | 100.0% | 0 | 0 |
| **90% (current)** | **100.0%** | **100.0%** | **0** | **0** |

> For mixed or noisy real-world columns (where fewer than 90% of non-empty values match PII), pass an explicit `min_ratio` (e.g., `0.30`) to `classify_column(...)`.

---

## Tech Stack

- **Backend:** Python, FastAPI, Pydantic v2, `psycopg` v3, Cryptography (Fernet + HMAC-SHA256), ReportLab (PDF), `pytest`
- **Frontend:** Next.js (App Router), React, TypeScript, custom design system
- **Databases & AI:** PostgreSQL 16/17, **Supabase** (`pgvector` 384-dim embeddings, RLS-aware policies), **MongoDB** (read-only `pymongo` connector with write-block probe)
- **Storage & Infra:** AWS S3 connector (read-only scanning + Object Lock anchoring), Docker Compose, GitHub Actions CI

---

## Repository Structure

```text
Lethexa/
├── backend/
│   ├── app/
│   │   ├── api/            # auth, orgs, sources, discovery, requests, approvals,
│   │   │                   # deletion, rag, compliance, audit, reports, webhooks
│   │   ├── connectors/     # executor, dependency graph, pgvector, MongoDB, S3
│   │   ├── core/           # config, security (RBAC), crypto (HMAC-SHA256)
│   │   ├── schemas/        # Pydantic models (incl. GDPR / DPDP jurisdiction)
│   │   └── services/       # deletion_plan, deletion_execution, rag_probe,
│   │                       # report_generator, audit_logger, retention_breach, scan_history
│   ├── migrations/         # 001_initial_schema.sql → 010_add_mongodb_source_type.sql
│   ├── scripts/            # check_zero_raw_pii.py, check_audit_chain.py
│   └── tests/              # API, RBAC, FR-10 rollback chaos, FR-13 RAG erase, compliance
├── connectors/             # Read-only PostgreSQL & S3 connectors + smoke tests
├── detectors/              # Multi-signal classifier, rules (Luhn/Verhoeff), NER fallback
├── scanner/                # Reservoir-sampled DB & S3 scanner + FK subject locator
├── data/                   # Synthetic schema & deterministic seed generator
├── frontend/               # Next.js admin console (Data Map, DSRs, AI/RAG, Org & Billing)
└── infra/                  # VPC deployment checklist & container tooling
```

---

## Quickstart (Local Development)

### 1. Backend (FastAPI)
```powershell
cd Lethexa
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-connectors.txt
pip install -r backend\requirements.txt

# Configure Lethexa\backend\.env with DB credentials, JWT_SECRET, HMAC_SUBJECT_KEY, SMTP (optional)
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend (Next.js)
```powershell
cd Lethexa\frontend
npm install
# Ensure .env.local contains: LETHEXA_API_URL=http://127.0.0.1:8000
npm run dev
```
Open **[http://localhost:3000](https://lethexa-ten.vercel.app/)**.

### 3. Run Release Gates & Tests
```powershell
# From Lethexa/
.\.venv\Scripts\python.exe -m pytest backend\tests -q
.\.venv\Scripts\python.exe -m pytest detectors\tests -q
.\.venv\Scripts\python.exe backend\scripts\check_zero_raw_pii.py
.\.venv\Scripts\python.exe backend\scripts\check_audit_chain.py
.\.venv\Scripts\python.exe -m detectors.accuracy_check
```

---

## Key Compliance Notes & Known Limitations

We prefer engineering transparency over hype:

- **Zero-Raw-PII Scope:** Applies strictly to **discovery scanning, finding reviews, and audit metadata**. DSR intake (`dsr_requests`) necessarily stores the subject's email/phone for request routing and identity verification.
- **S3 Object Storage:** Currently **read-only scanned**. Registered S3 sources are surfaced as `unresolved_systems` with `completion_status: "partially_completed"` until automated S3 object deletion + retry workflows are enabled.
- **Multi-System Atomicity:** A single SQL transaction covers one PostgreSQL database; separate vector stores or object buckets require compensating jobs and partial-completion tracking.
- **DPDP & GDPR Nuances:**
  - **SLAs:** GDPR mandates **1 month** (extendable by 2 months); DPDP's **90-day** figure is the grievance redressal limit.
  - **3-Year Inactivity Rule:** DPDP Third Schedule primarily covers large e-commerce, online gaming, and social media platforms — most seed-stage startups fall outside it.
  - **Rule 8(3) 1-Year Minimum:** `app_logs` and `delivery_logs` emit `retention_warnings` during preview so legal counsel can review before hard deletion.
- **Supabase RLS:** Customer tables with Row Level Security enabled require explicit `FOR SELECT TO lethexa_reader USING (true)` policies (do **not** disable RLS on production tables).
- **Synthetic Data Only:** All local, CI, and benchmark data is synthetic.

---

## Roadmap

- [x] Core `FR-01`–`FR-18` privacy engine, RBAC, Four-Eyes approval, SHA-256 audit chain, PDF report
- [x] Multi-tenant organizations, subscription tiers, OTP-verified onboarding
- [x] Live Supabase `pgvector` retrieval, `QA-09` canary probe, and scoped atomic vector erasure
- [x] Keyed `HMAC-SHA256` hashing, Rule 8(3) retention warnings, `partially_completed` S3 reporting
- [x] Read-only **MongoDB** connector (`MONGODB`) with `QA-01` write-block probe & field-level discovery
- [x] Live dashboard metrics across **Overview**, **PII discovery**, and **Data map**
- [x] Clean DSR queue (`Active` / `Completed` / `All`, search, single-row workflow actions, `Locate` shortcut)
- [x] Public **customer self-service OTP verification** page (`/verify/[requestId]`) emailed directly to the subject
- [ ] Automated S3 object deletion & distributed retry queue
- [ ] Field-level encryption at rest for `dsr_requests` intake identifiers
- [ ] Real dense embeddings for semantic `pgvector` probes (replacing offline deterministic vectors)
- [ ] Production VPC deployment, TLS 1.3 termination, Redis session revocation, and pilot onboarding

---

## Team

Built by — Kanai Das (Product & Project Lead), Youraj Singh (Backend & Connectors), and Sampurn Alok (Frontend, Security & Privacy).

---

