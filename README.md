# CivicPulse Audit

**Municipal Complaint Management, Analytics and Accountability System**  
*Report. Track. Analyse. Improve.*

---

## 1. Project Overview

**CivicPulse Audit** is a complete Python-based interactive web application built for a third-semester Computer Science Engineering Python internship project. It demonstrates the full lifecycle of municipal civic complaints — from live complaint submission and permanent SQLite persistence through status updates, chronological audit history, CSV/ZIP bulk imports, data quality profiling, statistical auditing, explainable priority scoring, basic offline NLP, and printable HTML/CSV audit reports.

All six application sections share a single persistent SQLite database. Every metric, chart, table, and report is dynamically computed from stored records — nothing is hardcoded.

---

## 2. Problem Statement

Conventional complaint-logging forms only store individual tickets without helping administrators or auditors detect slow-moving departments, unusually delayed resolutions, recurring ward hotspots, or sudden monthly surges. CivicPulse Audit solves this by uniting live complaint management with automated data validation, statistical auditing, and decision-support prioritization inside one clean, beginner-friendly Python application.

---

## 3. Objectives

- Enable live civic complaint entry with strict validation and automatic unique reference generation (`CP-XXXXXX`).
- Persist complaints, append-only status history, feedback, and import batches permanently in SQLite using SQLAlchemy.
- Generate and validate a reproducible 5-year synthetic dataset (`1,650` records) plus small CSV and ZIP samples.
- Audit service performance using Pandas and NumPy (KPIs, overdue detection, IQR & Z-score outliers, rolling monthly complaint spikes).
- Prioritize active unresolved complaints using an explainable 0–100 rule-based score.
- Analyse post-resolution feedback using offline TextBlob sentiment polarity and extract keywords via Scikit-learn TF-IDF.
- Export filtered complaints to CSV and generate professional printable Jinja2 HTML audit reports.

---

## 4. Key Features

1. **Overview Dashboard:** 6 live KPI cards, dataset composition strip (Synthetic vs. Manual Entry vs. CSV Import), date/department/ward/status filters with reset, and 5 interactive Plotly charts.
2. **Register Complaint:** Dependent department → category dropdowns, ward selector (`Ward 01`–`Ward 25`), optional location landmark, duplicate-rerun protection, automatic `CP-XXXXXX` reference & timestamp, and instant navigation to management.
3. **Complaint Management:** Searchable/filterable table, detail panel, validated lifecycle transitions (`Open → In Progress → Resolved → Closed`, plus `Open → Resolved`), required resolution remarks, preserved `resolved_at`, append-only status history, and single-entry TextBlob feedback form.
4. **Data Import and Quality:** In-memory `.csv` and `.zip` uploads (supports multi-CSV selection inside ZIP), alias standardization, SHA-256 duplicate-file warnings, row-level rejection reasons with downloadable validation CSV, sample CSV template, one-click synthetic demo loader, import batch log, and transparent 0–100 Data Quality Score.
5. **Audit and Analytics:** Configurable academic SLA target and outlier thresholds, department accountability comparison table, IQR box plot & Z-score outlier tables, rolling 3-month spike detection (strictly excluding current month), overdue audit with CSV export, rule-based active Priority Queue, and TextBlob + TF-IDF NLP tabs.
6. **Reports and Exports:** Filtered dataset preview, CSV complaint export (with calculated resolution/age/overdue columns and best-effort regex email/phone masking), and printable Jinja2 HTML audit report (Print → Save as PDF from any browser).

---

## 5. Application Scope

This is an **academic local Python application**, not a production government portal. By design, it excludes citizen/admin login, registration, OTPs, payments, cloud infrastructure, microservices, and external paid APIs. It runs entirely offline once dependencies are installed.

---

## 6. Technology Stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.12 (compatible with Python 3.11+) |
| Web Interface | Streamlit |
| Database | SQLite (default; optional MySQL DDL & demo script via `PyMySQL`) |
| ORM | SQLAlchemy 2.x |
| Data Processing & Stats | Pandas, NumPy, SciPy (`scipy.stats`) |
| Visualization | Plotly (interactive), Matplotlib & Seaborn (static downloadable PNG EDA charts) |
| Basic NLP | TextBlob (sentiment polarity), Scikit-learn (`TfidfVectorizer`) |
| Reporting | Jinja2 HTML templates, Pandas CSV export |
| Utilities | `pathlib`, `zipfile`, `io`, `hashlib`, `re`, `python-dotenv`, Pandas CSV I/O |
| Testing | Pytest + Streamlit `AppTest` |

---

## 7. System Architecture

```text
Streamlit Interface (app.py + pages/*.py + civicpulse/dashboard.py)
        ↓
Python Service & Analytics Layer (civicpulse/*)
        ↓
Database Access Layer (repository.py + database.py + models.py)
        ↓
SQLite Database (database/civicpulse.db)
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for Mermaid diagrams and full module descriptions.

---

## 8. Folder Structure

```text
CivicPulse-Audit/
├── app.py                     # Main Streamlit entry point
├── requirements.txt           # Python dependencies
├── pytest.ini                 # Pytest configuration
├── .env.example               # Optional environment variable overrides
├── .gitignore
├── .streamlit/config.toml     # Theme & clean sidebar config
├── civicpulse/                # Core backend, DB, analytics, NLP, reporting
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── repository.py
│   ├── complaint_service.py
│   ├── ingestion.py
│   ├── preprocessing.py
│   ├── profiling.py
│   ├── analytics.py
│   ├── eda_plots.py
│   ├── sentiment.py
│   ├── priority.py
│   ├── reporting.py
│   ├── dashboard.py
│   └── utils.py
├── pages/                     # Streamlit UI page modules
│   ├── register_complaint.py
│   ├── complaint_management.py
│   ├── data_import.py
│   ├── audit_analytics.py
│   └── reports.py
├── data/
│   ├── sample/                # Generated CSV & ZIP sample datasets
│   ├── incoming/
│   └── processed/
├── database/                  # Local SQLite database (civicpulse.db) + mysql_schema.sql
├── reports/
├── templates/report.html      # Jinja2 printable audit report template
├── assets/style.css           # Navy + Teal civic-tech CSS
├── scripts/
│   ├── generate_sample_data.py
│   ├── seed_database.py
│   ├── reset_demo_data.py
│   └── mysql_demo.py          # Optional standalone MySQL verification script
├── tests/                     # Pytest suite (automated tests)
└── docs/                      # Architecture, Data Dictionary, Report, Viva, Demo Guide
```

---

## 9. Database Design

SQLite file location: **`database/civicpulse.db`**. Closing or restarting Streamlit **never** erases stored records.

Tables: `departments`, `complaints`, `status_history`, `feedback`, and `import_batches`. Foreign keys are enforced on every connection via `PRAGMA foreign_keys=ON`. See [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) for full field-level specs.

---

## 10. Data Source & Synthetic Data Generation

All preloaded records are **synthetic academic demonstration data** generated programmatically by `scripts/generate_sample_data.py` (fixed seed `42`) — **not** real government records.

Generated artifacts inside `data/sample/`:
- `civic_complaints_5_years.csv` — **1,650** synthetic complaints spanning ~5 years.
- `civic_complaints_small.csv` — **40** complaints for quick inspection.
- `civic_complaints_sample.zip` — Valid ZIP containing `civic_complaints_zip_sample.csv` (**120** distinct complaints for import demos).

---

## 11. Installation & Running the Application

### Windows PowerShell

```powershell
# 1. Open the project folder (already inside CivicPulse-Audit)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. (Optional — already generated & seeded in this workspace)
python scripts\generate_sample_data.py
python scripts\seed_database.py

# 4. Run the application
streamlit run app.py
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# (Optional — regenerate & seed)
python scripts/generate_sample_data.py
python scripts/seed_database.py

streamlit run app.py
```

---

## 12. Everyday Usage Walkthrough

- **Load Demo Data:** On an empty database, click **Load Synthetic Demo Data** on Overview (or run `python scripts/seed_database.py`). Repeated runs safely skip duplicates.
- **Register a Complaint:** Open **Register Complaint**, select Department, Category, Ward, enter description (≥ 10 chars), optionally add location, and click **Submit Complaint**.
- **Update Status & View History:** Open **Complaint Management**, select a complaint, update status (`In Progress`, `Resolved`, or `Closed`), provide resolution remarks when resolving, and inspect the **Chronological Status History** table.
- **Import CSV / ZIP:** Open **Data Import & Quality**, upload `.csv` or `.zip`, review accepted/rejected rows, download the validation summary if needed, and click **Confirm Import**.
- **Reset Demo Data Safely:** Run `python scripts/reset_demo_data.py`. It requires typing `RESET` and preserves manually entered complaints unless `--include-manual` is passed.
- **Generate Reports:** Open **Reports & Exports**, choose filters, click **Generate Report**, and download CSV or HTML. Open the HTML file in a browser and press `Ctrl+P` → **Save as PDF**.

---

## 13. Analytics, Priority, Sentiment & Quality Methodologies

- **Data Quality Score (0–100):** `Completeness (35%) + Uniqueness (20%) + Validity (25%) + Consistency (20%)`.
- **Resolution Time:** `(resolved_at - submitted_at)` in days for `Resolved`/`Closed` tickets only (unresolved tickets are never treated as zero).
- **Overdue Complaints:** Active (`Open`/`In Progress`) tickets older than the configurable target (default **7 days**, academic assumption).
- **IQR Outliers:** `IQR = Q3 − Q1`; upper threshold `Q3 + 1.5 × IQR`.
- **Z-Score Outliers:** `Z = (x − mean) / std`; flagged when `Z > 3.0` (division-by-zero protected).
- **Monthly Spikes:** Rolling 3-month baseline excluding the current month (`shift(1).rolling(3).mean()`); flagged when `actual > 1.5 × baseline` and `actual ≥ 4`.
- **Distribution Shape & Hypothesis Test (SciPy):** `scipy.stats.skew` / `kurtosis` and non-parametric `scipy.stats.kruskal` across departments with `n ≥ 5` valid resolved complaints (a significant `p < 0.05` shows a difference somewhere among departments, not which specific pairs differ).
- **Static EDA Plots (Matplotlib & Seaborn):** Department × Year heatmap and Resolution Time histogram/KDE with mean/median lines, downloadable as PNG in **Audit & Analytics → Volume & Performance**.
- **Priority Score (0–100, active only):** Age (25) + Overdue (25) + Category Urgency (25) + Negative Feedback (10, 0 if missing) + Similar Ward Complaints in 30d (15). Bands: Low (0–29), Medium (30–59), High (60–79), Critical (80–100).
- **Sentiment (TextBlob):** Polarity in `[-1, +1]`; Positive `> 0.1`, Negative `< -0.1`, Neutral `[-0.1, 0.1]`. Blank feedback is stored as `None`, never `Neutral`.
- **TF-IDF Keywords:** Scikit-learn `TfidfVectorizer` with English + civic filler stop words.

---

## 14. Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Latest verified result: **36 passed, 0 failed, 0 skipped** (isolated temporary SQLite databases — never modifies `database/civicpulse.db`).

---

## 15. Optional MySQL Configuration (SQLite Remains Default)

SQLite (`database/civicpulse.db`) works automatically with no `.env` file. To experiment with MySQL separately without touching SQLite:

1. Install **MySQL Community Server** (Windows installer) and create an empty database:
   ```sql
   CREATE DATABASE civicpulse_audit CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```
2. Verify connectivity (and optionally opt in to creating empty tables via `--create-tables`):
   ```powershell
   .\.venv\Scripts\python.exe scripts\mysql_demo.py --url "mysql+pymysql://YOUR_USER:YOUR_PASSWORD@localhost:3306/civicpulse_audit" --create-tables
   ```
3. Schema file: [database/mysql_schema.sql](database/mysql_schema.sql). The script **never** drops tables, auto-migrates SQLite records, or modifies SQLite.
4. **Verified MySQL 26.10.0 check (user-verified separately):** Successfully connected (`Connected to MySQL version: 26.10.0`), applied 5 `CREATE TABLE` statements (`complaints`, `departments`, `feedback`, `import_batches`, `status_history`), and confirmed `Total complaints in MySQL: 0`. Existing SQLite records are **not** automatically migrated to MySQL.
5. **Security note:** Never hardcode or commit MySQL passwords or real connection strings. Use `.env` (git-ignored) or pass credentials interactively only when running locally.

### CIA Triad Summary (Academic Scope — Not Production-Secure)

- **Confidentiality:** Best-effort regex email/phone masking, `.gitignore` protecting `.env` and `*.db`, synthetic-only data. *(No login, RBAC, or encryption.)*
- **Integrity:** SQLite foreign keys (`PRAGMA foreign_keys=ON`), unique constraints, atomic transactions, append-only `status_history`, SHA-256 `file_hash`, strict import validation.
- **Availability:** Offline execution, persistent SQLite storage, exception handling/rollbacks, upload size/row limits, in-memory ZIP reading, confirmation-gated reset script.

---

## 16. Limitations & Future Scope

- **Limitations:** Synthetic demo data, no user authentication, basic English lexicon NLP (limited on sarcasm, regional/mixed languages), best-effort regex PII masking, and single-user local SQLite storage.
- **Future Scope:** Role-based authentication, multilingual transformer sentiment models, geospatial ward heatmaps, automated SLA notifications, and PostgreSQL/MySQL deployment.

---

## 17. Documentation Index

- [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) — College project report template with measured results
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Layered architecture, ER diagram & lifecycle flows
- [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) — Table & CSV column definitions
- [docs/VIVA_QUESTIONS.md](docs/VIVA_QUESTIONS.md) — 62 beginner-friendly viva Q&As
- [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) — 5–7 minute step-by-step demonstration script

---

## 18. Academic Use Disclaimer

This software and its bundled synthetic datasets are created strictly for academic learning and evaluation. All ward identifiers, complaint references, descriptions, and feedback records in `data/sample/` are fictional and do not represent any real citizen or municipal authority.
