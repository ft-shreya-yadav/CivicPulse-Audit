# CivicPulse Audit — Project Report

**Full Title:** CivicPulse Audit — Municipal Complaint Management, Analytics and Accountability System  
**Tagline:** *Report. Track. Analyse. Improve.*

> **Academic Details (Fill Before Submission)**  
> Student Name: `[Enter Student Name]`  
> Roll Number / USN: `[Enter Roll Number]`  
> Semester & Branch: `3rd Semester, Computer Science and Engineering`  
> College / Institution: `[Enter College Name]`  
> Faculty Guide: `[Enter Guide Name]`  
> Academic Year: `[Enter Academic Year]`

---

## 1. Abstract

CivicPulse Audit is an offline-capable Python web application designed to manage, analyse, and audit municipal civic complaints such as potholes, water leakage, garbage accumulation, broken streetlights, blocked drains, and sewage overflow. Built using Streamlit, SQLAlchemy, SQLite, Pandas, NumPy, SciPy, Plotly, Matplotlib, Seaborn, TextBlob, Scikit-learn, Jinja2, and optional PyMySQL, the application combines live complaint entry and status-lifecycle tracking with a 5-year synthetic historical dataset (`1,650` records). It provides interactive dashboards, CSV/ZIP validation imports, a transparent 0–100 Data Quality Score, IQR and Z-score outlier detection, SciPy distribution & Kruskal–Wallis testing, rolling monthly spike detection, static downloadable PNG EDA charts, an explainable 0–100 priority scoring queue, basic English sentiment analysis, TF-IDF keyword extraction, and printable HTML/CSV audit reports. Automated verification using Pytest (`36` passing tests) confirms correctness and persistent SQLite storage across restarts.

---

## 2. Introduction

Rapid urban growth increases the volume of civic service requests across roads, water supply, sanitation, waste management, street lighting, drainage, parks, and public spaces. Tracking these issues manually or through basic spreadsheets makes it difficult to verify resolution timelines, detect recurring neighborhood problems, or hold departments accountable. CivicPulse Audit demonstrates how modern Python engineering and introductory data analytics can turn raw complaint records into actionable accountability insights.

---

## 3. Problem Statement

Basic complaint-tracking tools merely accept and store complaints without offering analytical visibility into delays, sudden volume surges, data quality errors, or citizen sentiment. Students and small civic audit teams need a unified, transparent, easy-to-understand system that handles both **live complaint management** and **historical statistical auditing** on the same persistent database.

---

## 4. Objectives

1. Accept live civic complaints with validation and automatic unique `CP-XXXXXX` references.
2. Maintain permanent relational storage in SQLite (`departments`, `complaints`, `status_history`, `feedback`, `import_batches`) via SQLAlchemy.
3. Preserve an append-only status history for every complaint update.
4. Generate a reproducible 5-year synthetic historical dataset (`1,650` rows) plus small CSV and ZIP samples.
5. Support validated in-memory CSV and ZIP imports with duplicate detection and row-level rejection summaries.
6. Compute real statistical audits (resolution metrics, overdue counts, IQR outliers, Z-score outliers, rolling monthly spikes).
7. Provide an explainable rule-based priority queue for active unresolved complaints.
8. Extract feedback sentiment polarity (TextBlob) and complaint keywords (TF-IDF).
9. Generate downloadable CSV exports and printable HTML audit reports.

---

## 5. Existing System

In traditional spreadsheet-based or simple CRUD complaint systems:
- Entries lack centralized validation and unique reference generation.
- Status updates overwrite previous states without preserving an audit trail.
- Unresolved complaints are often mixed incorrectly into average resolution times.
- Extreme delays and sudden monthly spikes go unnoticed until residents escalate manually.
- Reports are prepared manually rather than generated dynamically from live data.

---

## 6. Proposed System

CivicPulse Audit introduces a single integrated Streamlit web application backed by SQLite that unifies:
- **Live Operations:** Complaint registration, filtering, lifecycle updates, history logging, and feedback capture.
- **Data Governance:** Standardized CSV/ZIP imports, SHA-256 duplicate-file detection, regex PII masking, and a 0–100 Data Quality Score.
- **Accountability Analytics:** Real Pandas/NumPy KPIs, department scorecards, outlier detection, spike detection, priority scoring, and basic NLP.
- **Reporting:** One-click filtered CSV exports and printable Jinja2 HTML audit reports.

---

## 7. Scope of the Project

**Included:** Six integrated Streamlit modules, local SQLite persistence, Python synthetic dataset generation, CSV/ZIP imports, statistical auditing, offline NLP, automated Pytest verification, and complete documentation.  
**Excluded by design:** User login/registration, OTPs, role-based access control, payment gateways, government API integration, microservices, and cloud deployment.

---

## 8. Functional Requirements

| ID | Requirement | Module |
| --- | --- | --- |
| FR1 | Register new civic complaint with dependent dropdowns and auto-reference | Register Complaint |
| FR2 | Persist records across restarts with relational foreign keys | Database Layer |
| FR3 | Search, filter, inspect, and update complaint status with remarks | Complaint Management |
| FR4 | Maintain append-only status history in one atomic transaction | Complaint Service |
| FR5 | Capture one feedback record per resolved/closed complaint with sentiment | Complaint Management |
| FR6 | Import CSV/ZIP files in memory with duplicate/hash checks & summary CSV | Data Import & Quality |
| FR7 | Profile datasets and compute weighted Data Quality Score (0–100) | Profiling |
| FR8 | Compute KPIs, IQR/Z-score outliers, monthly spikes, overdue list | Audit & Analytics |
| FR9 | Score active complaints on an explainable 0–100 priority scale | Priority Engine |
| FR10 | Generate filtered CSV and printable HTML audit reports | Reports & Exports |

---

## 9. Hardware and Software Requirements

- **Hardware:** Standard laptop/desktop with 4 GB+ RAM (8 GB recommended) and ~500 MB free disk space for Python virtual environment and database.
- **Operating System:** Windows 10/11, macOS, or Linux.
- **Software:** Python 3.11+ (tested on Python 3.12.10), modern web browser (Chrome, Edge, Firefox), Git (optional for version control).

---

## 10. System Architecture

```mermaid
flowchart TD
    UI["Streamlit Web Interface (6 Sections)"] --> SVC["Service Layer (Validation, Imports, Lifecycle)"]
    UI --> AN["Analytics & NLP (Pandas, NumPy, TextBlob, TF-IDF)"]
    UI --> REP["Reporting (CSV & Jinja2 HTML)"]
    GEN["Synthetic Generator (seed=42)"] --> FILES["CSV / ZIP Datasets"]
    FILES --> SVC
    SVC --> REPO["Repository Layer"]
    AN --> REPO
    REP --> REPO
    REPO --> DB[("SQLite: database/civicpulse.db")]
```

---

## 11. Data Flow

1. **Live Complaint Flow:** Form Input → Validation → Unique `CP-XXXXXX` → SQLite `complaints` + initial `status_history` → Management → Status Update (transactional) → Analytics → Reports.
2. **Historical Data Flow:** `generate_sample_data.py` → `data/sample/civic_complaints_5_years.csv` → `preprocessing.py` → `ingestion.py` (validation + SHA-256 hash) → SQLite (`complaints`, `status_history`, `feedback`, `import_batches`) → Dashboard & Audit.

---

## 12. Database Design & Entity Relationships

Five normalized SQLAlchemy tables reside in `database/civicpulse.db` with SQLite foreign-key enforcement (`PRAGMA foreign_keys=ON`):

- `departments` (1) → (N) `complaints`
- `import_batches` (1) → (N) `complaints`
- `complaints` (1) → (N) `status_history`
- `complaints` (1) → (0..1) `feedback` (unique FK constraint)

See `docs/DATA_DICTIONARY.md` for every column, type, validation rule, and index.

---

## 13. Module Descriptions

1. **Dashboard Overview (`civicpulse/dashboard.py`):** Renders KPI cards, source composition strip, interactive filters with reset, and 5 Plotly charts.
2. **Register Complaint (`pages/register_complaint.py`):** Live form with dependent department/category dropdowns, duplicate-submission guard, and confirmation panel.
3. **Complaint Management (`pages/complaint_management.py`):** Searchable table, detail view, validated status transition form, chronological history table, and TextBlob feedback submission.
4. **Data Import & Quality (`pages/data_import.py`):** CSV/ZIP upload, preview, validation summary download, import history log, demo loader, and Data Quality Score profiler.
5. **Audit & Analytics (`pages/audit_analytics.py`):** Performance comparison, IQR & Z-score outliers, rolling monthly spikes, overdue audit, priority queue, sentiment charts, and TF-IDF keywords.
6. **Reports & Exports (`pages/reports.py`):** Filter controls, dataset preview, CSV download, and printable Jinja2 HTML audit report download.

---

## 14. Algorithms and Formulas

- **Resolution Rate:** `(Resolved + Closed) / Total × 100`
- **Resolution Time (days):** `(resolved_at − submitted_at)` for `Resolved`/`Closed` complaints only.
- **Overdue Flag:** Active (`Open`/`In Progress`) and `age_days > target_days` (default `7` days; academic assumption).
- **Data Quality Score:** `0.35×Completeness + 0.20×Uniqueness + 0.25×Validity + 0.20×Consistency`.
- **IQR Outliers:** `IQR = Q3 − Q1`; upper fence `= Q3 + 1.5 × IQR`.
- **Z-Score Outliers:** `Z = (x − mean) / std` (sample `ddof=1`); flagged if `Z > 3.0` (division-by-zero safeguarded).
- **Distribution & Kruskal–Wallis Test (SciPy):** `scipy.stats.skew`, `scipy.stats.kurtosis`, and non-parametric `scipy.stats.kruskal` across departments with `n ≥ 5` resolved observations. A significant `p < 0.05` indicates a difference somewhere among departments, not which specific pair differs.
- **Monthly Spike:** Rolling 3-month baseline excluding the current month (`shift(1).rolling(3).mean()`); flagged if `actual > 1.5 × baseline` AND `actual ≥ 4`.
- **Priority Score (0–100):** `Age (25) + Overdue (25) + Category Urgency (25) + Negative Feedback (10) + Similar Active Ward Complaints in 30d (15)`. Bands: Low (0–29), Medium (30–59), High (60–79), Critical (80–100).
- **Sentiment Polarity (TextBlob):** Positive `> 0.1`, Negative `< -0.1`, Neutral `[-0.1, 0.1]`; missing feedback excluded (`None`).

---

## 15. Implementation Highlights

- Cross-platform paths via `pathlib.Path`.
- Optional `.env` support via `python-dotenv` with zero manual setup required for SQLite.
- Atomic SQLAlchemy transactions for status updates and bulk imports.
- Safe in-memory ZIP reading without extracting untrusted files to disk.
- Pandas `NaT`-safe datetime parsing and formatting helpers (`civicpulse/utils.py`).
- Best-effort regex masking for emails and phone numbers on displayed/exported text.
- Static Matplotlib & Seaborn EDA figures (`civicpulse/eda_plots.py`): Department × Year heatmap and Resolution Time histogram/KDE with mean/median markers and PNG downloads.
- Optional MySQL DDL (`database/mysql_schema.sql`) and standalone read-only verification script (`scripts/mysql_demo.py`) using `PyMySQL` without modifying SQLite.
- Explicit CIA Triad mapping documented in `docs/ARCHITECTURE.md` (Confidentiality safeguards limited to masking/synthetic data — no login, RBAC, or encryption; not production-secure).

---

## 16. Testing

Automated tests reside under `tests/` and use isolated temporary SQLite databases so they never modify `database/civicpulse.db`.

| Test Module | Coverage |
| --- | --- |
| `tests/test_database.py` | Idempotent department seeding, unique ref constraint, ref generator, cross-session persistence |
| `tests/test_complaints.py` | Live entry validation, full lifecycle transitions, remarks enforcement, feedback rules |
| `tests/test_ingestion.py` | Valid CSV/ZIP imports, missing columns, invalid rows, duplicate refs, SHA-256 hash warning |
| `tests/test_profiling.py` | Clean vs. dirty quality scores, duplicates, invalid dates, empty datasets |
| `tests/test_analytics.py` | KPI math, IQR/Z-score outliers, zero variance, rolling spike exclusion, overdue audit |
| `tests/test_sentiment.py` | TextBlob thresholds, blank feedback exclusion, TF-IDF keywords |
| `tests/test_priority.py` | Band mapping, factor caps, resolved exclusion, similar-complaint clustering |
| `tests/test_reporting.py` | Filtered CSV export, PII masking, Jinja2 HTML report rendering |
| `tests/test_streamlit_app.py` | Streamlit `AppTest` startup & navigation across all 6 pages |
| `tests/test_syllabus_additions.py` | SciPy Kruskal–Wallis & shape stats, Matplotlib/Seaborn PNG generation & empty handling, MySQL guardrail checks |

**Measured Pytest Result:** `36 passed` (0 failed, 0 skipped) via `.venv\Scripts\python.exe -m pytest -q`.

---

## 17. Results (Measured from Live SQLite Database)

Running the application on the seeded 5-year synthetic dataset (`database/civicpulse.db`, initial 1,650-record snapshot — note that overdue counts naturally advance as wall-clock time passes, and a separate manual test entry brings the latest live local count to `1,651`):

- **Total Stored Complaints:** `1,650` (8 departments, 25 fictional wards)
- **Active vs. Resolved/Closed:** `233` active / `1,417` resolved or closed (**85.9%** resolution rate)
- **Resolution Time:** Mean `9.46` days | Median `6.42` days | Range `0.25` – `73.88` days
- **Overdue Active (> 7 days):** `208`
- **IQR Outliers:** `93` (Q1 = `3.68d`, Q3 = `10.44d`, IQR = `6.76d`, threshold = `20.59d`)
- **Z-Score Outliers (Z > 3.0):** `50` (mean = `9.46d`, std = `11.47d`, > `43.86d`)
- **Monthly Spikes Flagged:** `92`
- **Priority Queue Bands:** Critical `12`, High `153`, Medium `50`, Low `18`
- **Sentiment (853 feedback records):** Positive `321` (37.6%), Neutral `221` (25.9%), Negative `311` (36.5%)
- **Data Quality Score:** `100.0 / 100` (Completeness 100%, Uniqueness 100%, Validity 100%, Consistency 100%)
- **SciPy Distribution & Kruskal–Wallis Test (`n = 1,417` resolved):** Skewness `3.389`, Excess Kurtosis `12.783`, `H = 463.0098`, `p = 7.13e-96` (indicates difference somewhere among departments, not which specific pair differs).
- **Optional MySQL Verification (separate from SQLite):** Verified against MySQL Server `26.10.0` via `scripts/mysql_demo.py --create-tables` (`5` tables created, `Total complaints in MySQL: 0`; SQLite records are not automatically migrated).
- **End-to-End Lifecycle Check:** Verified live entry (`CP-001651`), transitions (`Open → In Progress → Resolved`), feedback sentiment (`Positive`), CSV/HTML generation, and persistence across engine restart on an isolated DB copy.

| Department | Total | Active | Resolved | Res. Rate | Avg (d) | Median (d) | Overdue | IQR Outliers |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Roads and Infrastructure | 317 | 48 | 269 | 84.9% | 14.11 | 12.07 | 42 | 27 |
| Solid Waste Management | 270 | 34 | 236 | 87.4% | 6.04 | 4.00 | 31 | 10 |
| Water Supply | 228 | 27 | 201 | 88.2% | 8.48 | 5.83 | 25 | 15 |
| Drainage and Sewerage | 225 | 31 | 194 | 86.2% | 12.37 | 10.01 | 28 | 13 |
| Street Lighting | 195 | 27 | 168 | 86.2% | 6.47 | 3.17 | 25 | 13 |
| Public Health | 157 | 24 | 133 | 84.7% | 7.58 | 6.40 | 21 | 5 |
| Parks and Gardens | 133 | 16 | 117 | 88.0% | 8.07 | 6.26 | 13 | 4 |
| Encroachment and Public Spaces | 125 | 26 | 99 | 79.2% | 10.50 | 8.94 | 23 | 6 |

---

## 18. Advantages

- Works offline with zero API keys or paid services.
- Beginner-friendly modular Python codebase that is easy to explain during viva.
- Real database persistence and strict audit history.
- Transparent, explainable math instead of black-box claims.
- Automated test suite protecting all critical logic.

---

## 19. Limitations

- Historical records are synthetic academic demonstration data, not real municipal data.
- No citizen/admin login or multi-user role permissions.
- Basic English lexicon sentiment (TextBlob) struggles with sarcasm, regional languages, and mixed-language text.
- Regex masking of emails and phone numbers is best-effort only.
- SQLite is optimized for single-user local demos rather than high-concurrency production traffic.

---

## 20. Future Scope

- Role-based authentication and citizen notification alerts.
- Multilingual NLP sentiment classification.
- Interactive geospatial ward maps using GeoJSON.
- Migration to PostgreSQL or MySQL for concurrent multi-department access.
- Automated PDF export pipeline and scheduled monthly audit digests.

---

## 21. Conclusion

CivicPulse Audit successfully demonstrates an end-to-end Python software engineering and data analytics solution for civic complaint accountability. By combining relational SQLite storage, automated data validation, transparent statistical methods, basic NLP, interactive Plotly dashboards, printable audit reports, and passing Pytest automation, it fulfills every academic requirement while remaining clean, honest, and easy to explain.

---

## 22. References

1. Streamlit Documentation — https://docs.streamlit.io/
2. SQLAlchemy 2.0 Documentation — https://docs.sqlalchemy.org/
3. Pandas User Guide — https://pandas.pydata.org/docs/
4. NumPy Documentation — https://numpy.org/doc/
5. Plotly Python Graphing Library — https://plotly.com/python/
6. TextBlob Documentation — https://textblob.readthedocs.io/
7. Scikit-learn Feature Extraction (`TfidfVectorizer`) — https://scikit-learn.org/stable/
8. Jinja2 Template Designer Documentation — https://jinja.palletsprojects.com/
9. Pytest Documentation — https://docs.pytest.org/
10. SciPy Statistical Functions (`scipy.stats`) — https://docs.scipy.org/doc/scipy/reference/stats.html
11. Matplotlib Documentation — https://matplotlib.org/stable/
12. Seaborn Documentation — https://seaborn.pydata.org/
13. PyMySQL Documentation — https://pymysql.readthedocs.io/
