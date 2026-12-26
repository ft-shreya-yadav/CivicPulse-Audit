# CivicPulse Audit — System Architecture

## 1. High-Level Architecture

CivicPulse Audit uses a clean layered architecture implemented inside a single integrated Streamlit + Python + SQLite application:

```text
Streamlit Interface (app.py + pages/*.py + civicpulse/dashboard.py)
        ↓
Python Service & Analytics Layer (complaint_service, ingestion, analytics, priority, sentiment, profiling, reporting)
        ↓
Database Access Layer (repository.py + database.py + models.py via SQLAlchemy ORM)
        ↓
SQLite Persistent Database (database/civicpulse.db)
```

Auxiliary pipelines feeding the same database:

- **Synthetic Data Generator** (`scripts/generate_sample_data.py`) → CSV/ZIP sample files under `data/sample/`
- **CSV / ZIP Import Pipeline** (`preprocessing.py` → `ingestion.py`) → SQLite (`complaints`, `status_history`, `feedback`, `import_batches`)
- **Audit & Analytics Engine** (`analytics.py`, `priority.py`, `sentiment.py`, `profiling.py`) → Interactive Plotly charts & KPIs
- **Report Generator** (`reporting.py` + `templates/report.html`) → Downloadable CSV & printable HTML audit reports

```mermaid
flowchart TD
    UI["Streamlit Web Interface"] --> SVC["Service Layer (complaint_service, ingestion)"]
    UI --> AN["Analytics & NLP (analytics, priority, sentiment, profiling)"]
    UI --> REP["Reporting Engine (CSV + Jinja2 HTML)"]
    GEN["Synthetic Data Generator (generate_sample_data.py)"] --> CSV["CSV / ZIP Datasets (data/sample/)"]
    CSV --> SVC
    SVC --> REPO["Repository Layer (repository.py)"]
    AN --> REPO
    REP --> REPO
    REPO --> ORM["SQLAlchemy ORM (models.py / database.py)"]
    ORM --> DB[("SQLite Database (database/civicpulse.db)")]
```

## 2. Module Responsibilities

| File | Responsibility |
| --- | --- |
| `app.py` | Application entry point, CSS loading, DB initialization, sidebar navigation, footer metadata. |
| `civicpulse/config.py` | Central settings, paths (`pathlib`), domain constants, department/category catalog, scoring weights. |
| `civicpulse/utils.py` | Datetime parsing/formatting, `CP-XXXXXX` reference helpers, SHA-256 hashing, regex PII masking. |
| `civicpulse/models.py` | SQLAlchemy 2.0 ORM definitions for `departments`, `complaints`, `status_history`, `feedback`, `import_batches`. |
| `civicpulse/database.py` | Engine creation (SQLite default with foreign keys ON, optional configurable DB URL), session context manager, idempotent table/department init. |
| `civicpulse/repository.py` | Reusable SQL queries, unique reference generator, DataFrame loader, import history lookup. |
| `civicpulse/complaint_service.py` | Transactional live complaint registration, validated status transitions + history insertion, feedback saving with sentiment. |
| `civicpulse/preprocessing.py` | Safe in-memory CSV/ZIP reader, header standardization, alias mapping, whitespace normalization. |
| `civicpulse/profiling.py` | Missing-value analysis, duplicate/date checks, and 0–100 Data Quality Score calculation. |
| `civicpulse/ingestion.py` | Row-by-row validation, duplicate reference & SHA-256 hash checks, atomic batch commit, validation summary export. |
| `civicpulse/analytics.py` | KPI computation, volume breakdowns, resolution statistics, IQR/Z-score outliers, SciPy skewness/kurtosis & Kruskal–Wallis test, rolling monthly spikes, department comparison, overdue audit. |
| `civicpulse/eda_plots.py` | Static Matplotlib & Seaborn EDA figures (Department × Year heatmap, Resolution Time histogram/KDE) with PNG export. |
| `civicpulse/priority.py` | Explainable deterministic 0–100 priority scoring engine for active complaints. |
| `civicpulse/sentiment.py` | Offline TextBlob polarity classification and Scikit-learn TF-IDF keyword extraction. |
| `civicpulse/reporting.py` | Filtered CSV export (with calculated fields & PII masking) and Jinja2 HTML audit report rendering. |
| `civicpulse/dashboard.py` | Shared Plotly theme, KPI card markup, demo dataset loader, and Dashboard Overview UI. |
| `pages/register_complaint.py` | Live complaint entry form with dependent dropdowns and rerun duplicate protection. |
| `pages/complaint_management.py` | Searchable/filterable complaint table, detail inspector, status update form, history table, feedback form. |
| `pages/data_import.py` | CSV/ZIP upload, preview, validation download, data quality profile tabs, import history log. |
| `pages/audit_analytics.py` | Interactive audit workspace covering performance, outliers, spikes, overdue audit, priority queue, and NLP. |
| `pages/reports.py` | Filterable dataset preview, report generation trigger, CSV and HTML downloads. |

## 3. Database Relationships

```mermaid
erDiagram
    DEPARTMENTS ||--o{ COMPLAINTS : handles
    IMPORT_BATCHES ||--o{ COMPLAINTS : creates
    COMPLAINTS ||--o{ STATUS_HISTORY : logs
    COMPLAINTS ||--o| FEEDBACK : receives

    DEPARTMENTS {
        int department_id PK
        string department_name UK
        text description
    }
    COMPLAINTS {
        int complaint_id PK
        string complaint_reference UK
        int department_id FK
        string category
        string ward
        text description
        string location_description
        datetime submitted_at
        datetime resolved_at
        string status
        text resolution_remarks
        string source_type
        int import_batch_id FK
        datetime created_at
        datetime updated_at
    }
    STATUS_HISTORY {
        int history_id PK
        int complaint_id FK
        string previous_status
        string new_status
        text change_remarks
        datetime changed_at
    }
    FEEDBACK {
        int feedback_id PK
        int complaint_id FK
        text feedback_text
        float sentiment_polarity
        string sentiment_label
        datetime created_at
    }
    IMPORT_BATCHES {
        int batch_id PK
        string original_filename
        datetime imported_at
        int total_rows
        int accepted_rows
        int rejected_rows
        string import_status
        string file_hash
    }
```

## 4. Complaint Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Open: Live registration or import
    Open --> InProgress: Work assigned (history logged)
    Open --> Resolved: Direct resolution + remarks (demo shortcut)
    InProgress --> Resolved: Resolution remarks required (resolved_at set)
    Resolved --> Closed: Verification complete (resolved_at preserved)
    Closed --> [*]
```

Every transition validates the current state, updates `complaints.status` and `complaints.updated_at`, and appends a new row to `status_history` inside **one database transaction**. History rows are never overwritten or deleted on update.

## 5. CSV / ZIP Import Workflow

1. User uploads `.csv` or `.zip` file.
2. `preprocessing.py` reads the bytes **directly in memory** (no arbitrary disk extraction), handles multiple CSVs inside ZIP, decodes UTF-8/CP1252/Latin-1, standardizes column headers, and trims whitespace.
3. `ingestion.py` computes the SHA-256 hash to warn if the same file was imported before.
4. Every row is checked for required fields, valid department, valid status, parseable dates, date-status consistency, and duplicate complaint references (both within the file and against SQLite).
5. User previews accepted/rejected counts and can download a row-level validation summary CSV.
6. Upon confirmation, accepted rows, status histories, optional feedback sentiment, and the `import_batches` log are committed atomically.

## 6. Analytics & Reporting Workflow

1. `repository.load_complaints_dataframe()` loads filtered complaints joined with department and feedback into a Pandas DataFrame.
2. `analytics.enrich_complaints_dataframe()` computes `resolution_time_days` (strictly `NaN` for unresolved tickets), `age_days`, `is_overdue`, and calendar keys.
3. Statistical functions compute KPIs, volume trends, department summaries, IQR/Z-score outliers, SciPy distribution shape (`skew`, `kurtosis`) and Kruskal–Wallis H-test (`scipy.stats.kruskal`), and rolling monthly spikes (strictly excluding the current month via `.shift(1)`).
4. `eda_plots.py` builds static Seaborn/Matplotlib figures (Department × Year heatmap and Resolution Time histogram/KDE) downloadable as PNG alongside the interactive Plotly charts.
5. `priority.score_active_complaints()` evaluates only `Open` and `In Progress` records on a capped 0–100 scale.
6. `sentiment.py` summarizes TextBlob feedback polarity (excluding missing feedback) and extracts TF-IDF keywords.
7. `reporting.py` packages all live calculated outputs into CSV bytes or renders `templates/report.html` via Jinja2.

---

## 7. Optional MySQL Support (SQLite Remains Default)

- `database/mysql_schema.sql` provides equivalent MySQL 8+ DDL (`ENGINE=InnoDB`, `utf8mb4`) matching all five SQLAlchemy tables.
- `scripts/mysql_demo.py` validates an explicit `mysql+pymysql://...` URL, runs opt-in table creation (`--create-tables`), and executes parameterized read-only SQL verification queries (`COUNT`, `GROUP BY`, `JOIN`).
- It **never** touches, drops, or modifies the default SQLite database (`database/civicpulse.db`), and **creating the MySQL schema does NOT automatically migrate existing SQLite records**.
- Separately verified against MySQL Server `26.10.0` with 5 empty tables created (`complaints`, `departments`, `feedback`, `import_batches`, `status_history`; `Total complaints in MySQL: 0`). Never commit MySQL passwords or connection strings.

---

## 8. Security & CIA Triad Mapping (Academic Scope)

> **Not Production-Secure:** CivicPulse Audit is a local academic demonstration application. It intentionally has **no user login, no role-based access control (RBAC), and no database/transport encryption**.

| CIA Pillar | Implemented Safeguards | Known Limitations |
| --- | --- | --- |
| **Confidentiality** | Best-effort regex masking for emails and phone numbers (`mask_sensitive_text` in `civicpulse/utils.py`); `.gitignore` excludes `.env`, `*.db`, credentials, and temporary uploads; synthetic-only bundled datasets. | No authentication, login, RBAC, password hashing, or database encryption at rest / TLS in transit. Regex masking is limited and cannot catch all personal identifiers. |
| **Integrity** | SQLite foreign-key enforcement (`PRAGMA foreign_keys=ON`); unique `complaint_reference` and 1:1 `feedback` constraints; atomic SQLAlchemy transactions with rollback on error; append-only `status_history`; SHA-256 `file_hash` duplicate-file checks; strict import row validation; Data Quality Score (0–100). | Anyone with local machine access to `civicpulse.db` could modify the file directly outside the app. No cryptographic signing of audit logs. |
| **Availability** | Offline local execution (no external API dependency); persistent SQLite storage surviving restarts; graceful exception handling and empty states; file upload size (`25 MB`) and row-count (`50,000`) safety caps; safe in-memory ZIP reading (no disk extraction); confirmation-gated `reset_demo_data.py`. | Single-file local SQLite is not designed for high-concurrency multi-user production traffic or automated HA backups. |
