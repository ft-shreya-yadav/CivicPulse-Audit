# CivicPulse Audit — Viva Questions & Answers

Over 55 beginner-friendly, truthful viva questions covering architecture, database design, data processing, analytics, NLP, testing, and strict examiner questions.

---

### A. Project Overview & Strict Examiner Questions

1. **What is CivicPulse Audit?**
   It is a Python-based municipal complaint management, analytics, and auditing web application built with Streamlit and SQLite. It tracks civic complaints from submission to resolution and analyses service performance.

2. **What problem does your project solve?**
   Normal complaint portals only record tickets without helping auditors spot delayed departments, recurring issues, or sudden spikes. CivicPulse Audit combines live complaint tracking with statistical auditing and explainable prioritization.

3. **Where did you get the data from?**
   Historical data is programmatically generated as a synthetic dataset using Python (`scripts/generate_sample_data.py`). Live complaints entered through the web form are stored directly in SQLite alongside imported CSV/ZIP datasets.

4. **Did you use real government data?**
   No. This is an academic demonstration project using fictional wards (`Ward 01`–`Ward 25`), fictional complaint references, and synthetic records generated with a fixed random seed.

5. **How do you generate synthetic data?**
   A Python script uses the `random` module with a fixed seed (`42`) to combine department weights, category-specific text templates, monsoon seasonality, scripted complaint surges, department resolution speed profiles, long-delay outliers, and mixed feedback messages.

6. **How do you save a new complaint?**
   The user submits the form on **Register Complaint**. Python validates required fields, generates the next unique `CP-XXXXXX` reference, timestamps it, inserts the complaint into SQLite with status `Open`, and logs the initial `Open` row in `status_history` in one transaction.

7. **Where is the database stored?**
   Locally on disk at `database/civicpulse.db` inside the project folder.

8. **What happens when you restart the application?**
   Because SQLite writes directly to disk, every complaint, status update, feedback entry, and import batch remains intact after closing and restarting Streamlit.

9. **How does the dashboard know that a complaint has been resolved?**
   The dashboard queries SQLite via SQLAlchemy and loads the current records into Pandas on every run. When a complaint's status changes to `Resolved` or `Closed`, KPIs like Resolution Rate, Active Complaints, and Average Resolution Time recalculate automatically.

10. **How is this different from a normal complaint management website?**
    A standard portal mainly does CRUD (create/read/update). CivicPulse Audit adds an append-only status audit trail, data quality scoring, statistical outlier detection (IQR & Z-score), rolling monthly spike detection, priority scoring, sentiment analysis, TF-IDF keywords, and printable audit reports.

11. **Why have you used Python instead of only HTML and CSS?**
    HTML and CSS can only display static pages. Python handles database persistence, input validation, CSV/ZIP processing, Pandas/NumPy statistics, TextBlob sentiment, Scikit-learn TF-IDF, interactive Plotly charts, and Jinja2 report generation.

12. **Why is this called an auditing system?**
    Because it maintains an immutable chronological status history, checks data quality, measures SLA overdue complaints, flags statistical delays and monthly volume spikes, and outputs formal audit reports.

13. **Is this an AI model?**
    No. It does not train any custom deep-learning or machine-learning model. It uses rule-based deterministic scoring for priority, statistical formulas (IQR, Z-score, rolling mean) for auditing, TextBlob's built-in lexicon for sentiment polarity, and TF-IDF for keyword weights.

14. **Why is there no citizen login or admin login?**
    By project scope, CivicPulse Audit focuses on complaint lifecycle tracking, database engineering, and data analytics in an academic local demo without adding unnecessary authentication overhead.

---

### B. Technology Stack & Architecture

15. **Why did you choose Streamlit?**
    Streamlit allows building clean interactive dashboards, forms, tables, and Plotly visualizations purely in Python without maintaining a separate React/Node.js backend.

16. **Why did you choose SQLite?**
    SQLite is serverless, built into Python, requires zero installation, stores the entire database in a single portable file (`civicpulse.db`), and supports foreign keys and transactions.

17. **What is SQLAlchemy and why did you use it?**
    SQLAlchemy is a Python ORM (Object Relational Mapper) that maps database tables to Python classes. It makes queries safer (parameterized against SQL injection), cleaner, and portable if someone switches the URL to MySQL.

18. **Can your project work offline?**
    Yes. After installing dependencies once, all analytics, SQLite storage, TextBlob polarity scoring, TF-IDF, Plotly charts, and HTML report generation run completely locally without internet or paid APIs.

19. **Why is the project split into multiple folders instead of one big `app.py`?**
    Modular separation keeps UI code (`pages/`), business rules (`civicpulse/`), templates (`templates/`), scripts (`scripts/`), and tests (`tests/`) clean, readable, and easy to maintain and test.

20. **What is the role of `pathlib`?**
    `pathlib.Path` builds file paths cleanly across Windows, macOS, and Linux without hardcoding backslashes or forward slashes.

21. **What is `.env.example` used for?**
    It shows optional configuration variables (such as `DATABASE_URL` or `RESOLUTION_TARGET_DAYS`). The app works out of the box using sensible defaults without requiring users to create a `.env` file.

---

### C. Database Design

22. **List the five database tables in CivicPulse Audit.**
    `departments`, `complaints`, `status_history`, `feedback`, and `import_batches`.

23. **What is a primary key?**
    A unique identifier for each row in a table — e.g., `complaint_id` in `complaints` or `department_id` in `departments`.

24. **What is a foreign key?**
    A column referencing the primary key of another table to maintain relational integrity — e.g., `complaints.department_id` references `departments.department_id`.

25. **Give examples of relationships in your database.**
    - **One-to-Many:** One `Department` has many `Complaints`. One `Complaint` has many `StatusHistory` rows. One `ImportBatch` has many `Complaints`.
    - **One-to-One:** One `Complaint` can have at most one `Feedback` record (enforced by a unique constraint on `feedback.complaint_id`).

26. **How do you enable foreign key enforcement in SQLite?**
    An SQLAlchemy `connect` event listener executes `PRAGMA foreign_keys=ON` on every new SQLite connection.

27. **How is a unique complaint reference generated?**
    `generate_next_reference()` inspects existing `CP-XXXXXX` numbers in the database, picks `max + 1`, verifies no collision exists, and formats it with zero-padding (e.g., `CP-001651`).

28. **Why do you use database indexes?**
    Indexes on `complaint_reference`, `department_id`, `status`, `submitted_at`, `ward`, and `source_type` speed up filtering, searching, and sorting as the database grows.

29. **What is a database transaction?**
    Grouping related writes into one atomic unit. When a complaint status is updated, both the `complaints` row update and the new `status_history` insert commit together — or roll back together if an error occurs.

30. **Why don't you overwrite `status_history` when updating a complaint?**
    Overwriting history would destroy accountability. Keeping every transition append-only proves exactly when a complaint moved from `Open` → `In Progress` → `Resolved` → `Closed`.

31. **What happens to `resolved_at` when a `Resolved` complaint is marked `Closed`?**
    The original `resolved_at` timestamp is preserved so resolution duration reflects when the issue was actually fixed, not when the ticket was later confirmed closed.

---

### D. Data Import, Cleaning & Profiling

32. **How does CSV import work?**
    Uploaded CSV bytes are decoded in memory, column headers are standardized and trimmed, every row is validated against schema and business rules, and only valid rows are inserted inside a transaction.

33. **How does ZIP import work safely?**
    Instead of extracting untrusted archive files to disk, Python's `zipfile` module inspects the archive in memory and reads only the selected `.csv` entry.

34. **How do you handle duplicate complaints during import?**
    Two checks run: (1) duplicate `complaint_reference` values (either already in SQLite or repeated inside the same file) are rejected with clear explanations, and (2) the file's SHA-256 hash is checked against `import_batches` to warn when an identical file was imported earlier.

35. **What is a SHA-256 file hash?**
    A fixed-length 64-character hexadecimal fingerprint computed from the exact bytes of a file using Python's `hashlib` module.

36. **What is data cleaning / preprocessing?**
    Standardizing column header casing, mapping aliases (e.g. `ward_no` → `ward`), stripping extra whitespace, normalizing ward labels (`ward 7` → `Ward 07`), and parsing mixed date formats consistently.

37. **How is the Data Quality Score calculated?**
    It is a transparent weighted score from 0 to 100: **Completeness (35%) + Uniqueness (20%) + Validity (25%) + Consistency (20%)**.

38. **Why doesn't a blank `resolved_at` penalize an `Open` complaint's completeness?**
    Because unresolved complaints are supposed to have an empty `resolved_at` date. The profiler expects `resolved_at` only on `Resolved` and `Closed` rows.

39. **Why do you mask emails and phone numbers in displayed/exported text?**
    Regex masking replaces obvious email addresses and phone numbers with `[EMAIL MASKED]` / `[PHONE MASKED]` as a basic privacy safeguard. However, we document that automatic masking has limits and synthetic data should be used.

---

### E. Analytics, Statistics & Outliers

40. **Why do we use Pandas and NumPy?**
    Pandas provides fast DataFrames for filtering, grouping, time-series aggregation, and CSV export. NumPy handles vectorized numerical calculations like percentiles (`Q1`, `Q3`), means, and standard deviations.

41. **How is Resolution Rate calculated?**
    `(Resolved + Closed complaints) / Total complaints × 100`.

42. **How is Average Resolution Time calculated? What about unresolved complaints?**
    Average of `(resolved_at - submitted_at)` in days for `Resolved` and `Closed` complaints **only**. Unresolved complaints are never treated as zero days; their age is tracked separately.

43. **What is an overdue complaint?**
    An active (`Open` or `In Progress`) complaint whose age exceeds the configured resolution target (default 7 days, clearly documented as an academic assumption).

44. **What is the difference between Mean and Median?**
    Mean is the arithmetic average, which can be pulled upward by a few extreme delays. Median is the middle (50th percentile) value, which better represents a "typical" resolution time when data is skewed.

45. **What are Quartiles and IQR?**
    `Q1` is the 25th percentile, `Q3` is the 75th percentile, and **IQR = Q3 − Q1** captures the spread of the middle 50% of resolution times. Upper outlier threshold is `Q3 + 1.5 × IQR`.

46. **What is Z-score and how does it differ from IQR?**
    `Z = (x - mean) / std` measures how many standard deviations a value is from the mean. IQR uses quartiles and resists extreme skew; Z-score depends on the mean and standard deviation and flags points beyond `Z > 3` (configurable).

47. **How do you prevent division by zero in Z-score?**
    Before dividing, the code checks whether `std == 0` (all resolution times identical) or fewer than 3 observations exist, and returns a clear message with zero outliers instead of crashing.

48. **What is a rolling average and how do you detect complaint spikes?**
    For each department and month, we average the previous 3 calendar months using `shift(1).rolling(3).mean()` so the current month is **excluded** from its own baseline. A spike is flagged when `actual > 1.5 × baseline` AND `actual ≥ 4`.

49. **Why do you fill missing calendar months with zero before computing the rolling average?**
    So a department that received zero complaints in a quiet month still counts toward the 3-month window instead of skipping backwards to older busy months.

---

### F. Priority Scoring, NLP, Reporting & Testing

50. **How is the Priority Score calculated?**
    Active complaints receive a capped 0–100 score from five factors: Complaint Age (25), Overdue Duration (25), Category Urgency (25), Negative Feedback (10 — 0 if missing), and Similar Active Complaints in the same ward/category within 30 days (15). Bands: Low (0–29), Medium (30–59), High (60–79), Critical (80–100).

51. **Why are Resolved and Closed complaints excluded from the priority queue?**
    Because the priority queue helps teams decide which **active** unresolved issues need urgent attention first.

52. **What is TextBlob and what are its sentiment polarity thresholds?**
    TextBlob is a lightweight Python NLP library that outputs English sentiment polarity from `-1.0` (very negative) to `+1.0` (very positive). Thresholds: `Positive > 0.1`, `Negative < -0.1`, `Neutral` between `-0.1` and `0.1` inclusive. Blank feedback is stored as `None`, never `Neutral`.

53. **What is TF-IDF?**
    Term Frequency–Inverse Document Frequency (via Scikit-learn) scores words higher when they appear frequently in a document/complaint subset but are less common everywhere else, after removing stop words.

54. **What are the limitations of TextBlob and TF-IDF?**
    They work best on simple English text and can struggle with sarcasm, regional languages, code-mixed phrasing (like Hinglish), typos, and subtle context.

55. **How are interactive charts and printable reports built?**
    Charts use **Plotly** (hover tooltips, zoom, dynamic filtering). Reports use **Pandas** for CSV exports and **Jinja2** with `templates/report.html` for styled printable HTML reports that can be saved as PDF via the browser.

56. **How did you test your project?**
    Automated tests written with **Pytest** run against isolated temporary SQLite databases (never touching `civicpulse.db`) covering database persistence, live entry, imports, profiling, analytics, IQR/Z-score, spikes, NLP, priority scoring, reports, and Streamlit `AppTest` navigation.

57. **What are the main limitations and future improvements?**
    Limitations include synthetic demo data, no user authentication, basic English NLP, and single-user local SQLite concurrency. Future scope includes role-based authentication, multilingual NLP, geospatial ward maps, PostgreSQL/MySQL deployment, and automated SLA alert emails.

---

### G. SciPy, Matplotlib/Seaborn, MySQL & CIA Triad

58. **Where is SciPy used in CivicPulse Audit?**
    In `civicpulse/analytics.py` (`compute_statistical_tests()`), `scipy.stats.skew` and `scipy.stats.kurtosis` describe the shape of valid resolution times, and `scipy.stats.kruskal` runs a non-parametric Kruskal–Wallis H-test across departments with at least 5 resolved complaints each.

59. **What does a significant Kruskal–Wallis p-value (< 0.05) mean — and what does it NOT mean?**
    It means resolution-time distributions differ **somewhere** among the included departments beyond random chance. It does **not** tell you which specific pair of departments differs (a post-hoc pairwise test would be needed for that).

60. **Why did you use both Plotly and Matplotlib/Seaborn?**
    Plotly powers the interactive web dashboard (hover tooltips, zoom, dynamic clicks), while Matplotlib and Seaborn (`civicpulse/eda_plots.py`) produce crisp static publication-style figures — a Department × Year heatmap and a Resolution Time histogram with KDE, mean, and median — downloadable as PNG for academic reports.

61. **How is MySQL supported without breaking SQLite?**
    SQLite (`database/civicpulse.db`) remains the default working database storing all live complaints. `PyMySQL`, `database/mysql_schema.sql`, and the standalone script `scripts/mysql_demo.py` provide optional MySQL connectivity and opt-in empty table creation (`--create-tables`) with parameterized read-only SQL queries. MySQL Server `26.10.0` was verified separately (`5` tables created, `Total complaints in MySQL: 0`) — creating the schema does **not** automatically migrate SQLite records.

62. **How does CivicPulse Audit reflect the CIA triad (Confidentiality, Integrity, Availability)?**
    - **Confidentiality (basic academic scope):** Best-effort regex PII masking for emails/phones, `.gitignore` excluding `.env` and `*.db`, and synthetic-only data. *Limitation:* No login, RBAC, or encryption — not production-secure.
    - **Integrity:** Foreign keys (`PRAGMA foreign_keys=ON`), unique reference constraints, atomic transactions, append-only `status_history`, SHA-256 `file_hash`, row validation, and Data Quality Score.
    - **Availability:** Offline execution, persistent SQLite storage, exception handling/rollbacks, upload size/row caps, in-memory ZIP reading, and confirmation-gated `reset_demo_data.py`.
