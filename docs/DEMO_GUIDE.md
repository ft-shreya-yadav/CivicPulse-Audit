# CivicPulse Audit — 5–7 Minute College Demonstration Guide

Use this step-by-step script during your viva or project evaluation.

---

### A. Opening Introduction (30 seconds)
- **What to open:** Terminal or Overview tab.
- **What to say:**
  "Good morning/afternoon. My project is **CivicPulse Audit — Municipal Complaint Management, Analytics and Accountability System**. It is built in Python using Streamlit, SQLAlchemy, SQLite, Pandas, NumPy, Plotly, TextBlob, Scikit-learn, and Jinja2. It tracks civic complaints live and audits historical performance to spot overdue tickets, department delays, and monthly spikes."

### B. Historical Data Generation (30 seconds)
- **What to open:** `scripts/generate_sample_data.py` and `data/sample/` folder in VS Code/Explorer.
- **What to show:** Point out `civic_complaints_5_years.csv`, `civic_complaints_small.csv`, and `civic_complaints_sample.zip`.
- **What to say:**
  "Because this is an academic project, we did not use real government records. Instead, I wrote a reproducible Python script with a fixed random seed (`42`) that generates over 1,600 synthetic complaints across 5 years, 8 departments, and 25 fictional wards, including seasonal surges and delayed outliers."

### C. Database Storage (20 seconds)
- **What to open:** `database/civicpulse.db` location and `civicpulse/models.py`.
- **What to say:**
  "All data lives permanently in a local SQLite file using five relational tables: `departments`, `complaints`, `status_history`, `feedback`, and `import_batches`, connected through SQLAlchemy with foreign keys enabled."

### D. Dashboard Overview (40 seconds)
- **What to open:** Start with `streamlit run app.py` → **Overview**.
- **What to click:** Show the dataset composition strip (Synthetic vs. Manual Entry vs. CSV Import), apply a Department or Ward filter, then click **Reset**.
- **What to say:**
  "None of these numbers are hardcoded. Every KPI card and Plotly chart — monthly trends, status donut, department bar chart, yearly comparison, and top affected wards — recalculates directly from SQLite."

### E. Live Complaint Registration (45 seconds)
- **What to click:** Sidebar → **Register Complaint**.
- **What to enter:**
  - Department: `Street Lighting`
  - Category: `Streetlight Failure`
  - Ward: `Ward 07`
  - Description: `The streetlights near the main road have not been working for three days.`
  - Location: `Near the public garden, main road.`
  - Click **Submit Complaint**.
- **What to say:**
  "Notice there is no login required because this is a local demo interface. Python validates every field, automatically generates the next unique complaint reference, saves it to SQLite as `Open`, and logs its initial status history entry."

### F. Complaint Management (25 seconds)
- **What to click:** Click **View in Complaint Management** right on the confirmation card.
- **What to show:** The new complaint reference appears at the top of the table and in the Complaint Details panel.
- **What to say:**
  "All six sections share the exact same database, so our new complaint is immediately available for management and auditing."

### G. Status Update: Open → In Progress (25 seconds)
- **What to click:** Under **Update Status**, choose `In Progress`, enter remark `Work assigned to field electrician.`, and click **Update Status**.
- **What to say:**
  "Each update validates allowed transitions and writes both the complaint update and a new history record in a single database transaction."

### H. Resolution: In Progress → Resolved (30 seconds)
- **What to click:** Choose `Resolved`, enter remark `Streetlight repaired and functioning normally.`, and click **Update Status**.
- **What to show:** Point out `Resolved At` is now populated and `Resolution Duration` is calculated.
- **What to say:**
  "The app requires resolution remarks when marking a complaint Resolved and automatically timestamps `resolved_at`. If we later close it, that resolution date is preserved."

### I. Chronological Status History (20 seconds)
- **What to show:** Scroll slightly to the **Chronological Status History** table showing `Open → In Progress → Resolved`.
- **What to say:**
  "Every status change is append-only, giving auditors a complete timeline of who moved the ticket forward and when."

### J. Feedback & Sentiment Analysis (25 seconds)
- **What to click:** In **Feedback & Sentiment Analysis**, enter `The issue was resolved quickly and the repair was satisfactory.` and click **Save Feedback & Analyse Sentiment**.
- **What to show:** Positive sentiment badge and numeric polarity score.
- **What to say:**
  "TextBlob calculates a polarity score from −1 to +1 locally offline. Positive is above 0.1, Negative is below −0.1, and Neutral is in between."

### K. Audit & Analytics (60 seconds)
- **What to click:** Sidebar → **Audit & Analytics**.
- **What to show briefly:**
  1. **Volume & Performance** — sortable department table.
  2. **Outlier Detection** — IQR box plot with threshold line + Z-score table.
  3. **Complaint Spikes** — rolling 3-month baseline excluding the current month.
  4. **Overdue Audit** — active complaints older than 7 days with CSV export.
  5. **Priority Queue** — 0–100 rule-based score breakdown with reasons.
  6. **Sentiment & NLP** — sentiment charts and Scikit-learn TF-IDF keywords.
- **What to say:**
  "This is the core auditing engine. We clearly note that the 7-day target is an academic assumption and the priority score is deterministic decision-support, not a trained AI model."

### L. Data Import & Quality (30 seconds)
- **What to click:** Sidebar → **Data Import & Quality** → briefly show **Data Quality Profile** tab (Quality Score 0–100) and **Import History** tab.
- **What to say:**
  "The same pipeline validates CSV and ZIP uploads in memory, checks SHA-256 hashes for duplicate files, and scores dataset quality using Completeness, Uniqueness, Validity, and Consistency."

### M. Report Generation (30 seconds)
- **What to click:** Sidebar → **Reports & Exports** → click **Generate Report** → show CSV and HTML download buttons.
- **What to say:**
  "Users can export filtered complaints to CSV or download a Jinja2 printable HTML audit report containing every live metric, outlier list, priority queue, and methodology disclaimer — ready to print as PDF from any browser."

### N. Persistence Demonstration (25 seconds)
- **What to do:** Stop Streamlit in the terminal (`Ctrl+C`), restart with `streamlit run app.py`, and re-open **Complaint Management** to find the newly entered complaint and its full history still present.
- **What to say:**
  "Restarting the server does not erase data because everything is stored persistently in SQLite."

### O. Closing Statement (20 seconds)
- **What to say:**
  "In summary, CivicPulse Audit brings together live complaint management, relational SQLite storage, automated data validation, statistical auditing, explainable prioritization, basic offline NLP, automated Pytest verification, and printable reporting inside one beginner-friendly Python application. Thank you!"
