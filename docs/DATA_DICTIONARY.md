# CivicPulse Audit — Data Dictionary

All tables reside in the default SQLite database at `database/civicpulse.db` and are managed through SQLAlchemy ORM models in `civicpulse/models.py`.

---

## 1. Table: `departments`

Stores the 8 seeded municipal departments.

| Field Name | Data Type | Required | Purpose | Example Value | Validation Rule | Relationship |
| --- | --- | --- | --- | --- | --- | --- |
| `department_id` | Integer | Yes | Primary key | `4` | Auto-increment | PK; referenced by `complaints.department_id` |
| `department_name` | String(120) | Yes | Unique department title | `"Street Lighting"` | Unique, non-empty | — |
| `description` | Text | Yes | Scope summary of department | `"Operation, repair, and replacement..."` | Defaults to `""` | — |

---

## 2. Table: `complaints`

Stores every civic complaint from live entry, synthetic seeding, or CSV/ZIP import.

| Field Name | Data Type | Required | Purpose | Example Value | Validation Rule | Relationship |
| --- | --- | --- | --- | --- | --- | --- |
| `complaint_id` | Integer | Yes | Primary key | `1501` | Auto-increment | PK; referenced by `status_history`, `feedback` |
| `complaint_reference` | String(32) | Yes | Human-readable unique ticket ID | `"CP-001501"` | Unique, uppercase, indexed | — |
| `department_id` | Integer | Yes | Assigned department | `4` | Valid FK, indexed | FK → `departments.department_id` |
| `category` | String(120) | Yes | Specific civic issue type | `"Streetlight Failure"` | Non-empty; belongs to selected department on manual entry | — |
| `ward` | String(32) | Yes | Fictional ward identifier | `"Ward 07"` | `Ward 01`–`Ward 25` on manual entry; normalized on import; indexed | — |
| `description` | Text | Yes | Detailed issue narrative | `"Three consecutive streetlights dark..."` | Min 10 chars on manual entry; non-empty on import | — |
| `location_description` | String(255) | No | Optional landmark/address hint | `"Near public garden"` | Trimmed string or `NULL` | — |
| `submitted_at` | DateTime | Yes | Submission timestamp | `2026-04-12 09:30:00` | Required; cannot be future on import; indexed | — |
| `resolved_at` | DateTime | No | Resolution timestamp | `2026-04-15 16:00:00` | Required for `Resolved`/`Closed`; `NULL` for `Open`/`In Progress`; `>= submitted_at` | — |
| `status` | String(32) | Yes | Current lifecycle state | `"Open"` | One of `Open`, `In Progress`, `Resolved`, `Closed`; indexed | — |
| `resolution_remarks` | Text | No | Closing/repair note | `"Streetlight repaired and tested."` | Min 5 chars when marking `Resolved` via UI | — |
| `source_type` | String(40) | Yes | Record origin tag | `"Manual Entry"` | `Manual Entry`, `Synthetic Dataset`, or `CSV Import`; indexed | — |
| `import_batch_id` | Integer | No | Import batch reference | `1` | `NULL` for manual entries | FK → `import_batches.batch_id` |
| `created_at` | DateTime | Yes | Record creation timestamp | `2026-04-12 09:30:00` | Auto-set | — |
| `updated_at` | DateTime | Yes | Last modification timestamp | `2026-04-15 16:00:00` | Updated on every status change | — |

---

## 3. Table: `status_history`

Append-only audit trail logging every lifecycle state transition.

| Field Name | Data Type | Required | Purpose | Example Value | Validation Rule | Relationship |
| --- | --- | --- | --- | --- | --- | --- |
| `history_id` | Integer | Yes | Primary key | `42` | Auto-increment | PK |
| `complaint_id` | Integer | Yes | Linked complaint | `1501` | Valid FK, indexed, CASCADE delete | FK → `complaints.complaint_id` |
| `previous_status` | String(32) | No | Status before transition | `"Open"` (`NULL` for initial) | `NULL` only on creation entry | — |
| `new_status` | String(32) | Yes | Status after transition | `"In Progress"` | Valid complaint status | — |
| `change_remarks` | Text | Yes | Explanation of update | `"Work assigned to field crew."` | Auto-filled if optional blank | — |
| `changed_at` | DateTime | Yes | Event timestamp | `2026-04-13 11:00:00` | `>= complaint.submitted_at` | — |

---

## 4. Table: `feedback`

Optional post-resolution feedback (maximum one record per complaint).

| Field Name | Data Type | Required | Purpose | Example Value | Validation Rule | Relationship |
| --- | --- | --- | --- | --- | --- | --- |
| `feedback_id` | Integer | Yes | Primary key | `19` | Auto-increment | PK |
| `complaint_id` | Integer | Yes | Linked complaint | `1501` | Unique FK (1:1 limit) | FK → `complaints.complaint_id` |
| `feedback_text` | Text | Yes | Feedback message | `"Resolved quickly and cleanly."` | Min 5 chars via UI | — |
| `sentiment_polarity` | Float | No | TextBlob polarity score | `0.4333` | Range `-1.0` to `+1.0`; `NULL` if blank | — |
| `sentiment_label` | String(20) | No | Polarity classification | `"Positive"` | `Positive` (> 0.1), `Negative` (< -0.1), `Neutral` ([-0.1, 0.1]) | — |
| `created_at` | DateTime | Yes | Feedback timestamp | `2026-04-16 10:15:00` | Auto-set | — |

---

## 5. Table: `import_batches`

Provenance log for CSV and ZIP dataset imports.

| Field Name | Data Type | Required | Purpose | Example Value | Validation Rule | Relationship |
| --- | --- | --- | --- | --- | --- | --- |
| `batch_id` | Integer | Yes | Primary key | `1` | Auto-increment | PK; referenced by `complaints.import_batch_id` |
| `original_filename` | String(255) | Yes | Source file name | `"civic_complaints_5_years.csv"` | Non-empty | — |
| `imported_at` | DateTime | Yes | Import timestamp | `2026-12-26 04:00:00` | Auto-set | — |
| `total_rows` | Integer | Yes | Total rows inspected | `1650` | `>= 0` | — |
| `accepted_rows` | Integer | Yes | Rows inserted into DB | `1650` | `>= 0` | — |
| `rejected_rows` | Integer | Yes | Rows rejected by validation | `0` | `total_rows - accepted_rows` | — |
| `import_status` | String(40) | Yes | Outcome summary | `"Completed"` | `Completed`, `Partial`, or `Rejected` | — |
| `file_hash` | String(64) | Yes | SHA-256 digest of file bytes | `"a3f8...91c2"` | Indexed; detects re-imported files | — |

---

## 6. CSV / ZIP Import Dataset Columns

| Column Name | Required | Accepted Format / Values | Notes |
| --- | --- | --- | --- |
| `complaint_reference` | Yes | String (e.g., `CP-000001`) | Case-insensitive normalized to uppercase; duplicates rejected. |
| `department` | Yes | One of the 8 seeded department names | Aliases: `dept`, `department_name`. |
| `category` | Yes | Non-empty text | Aliases: `issue_category`, `complaint_category`. |
| `ward` | Yes | `Ward 01`–`Ward 25` (auto-normalized from `ward 7` or `7`) | Aliases: `ward_no`, `ward_number`, `ward_id`. |
| `description` | Yes | Non-empty text | Aliases: `complaint_description`, `details`. |
| `submitted_at` | Yes | Parseable date/datetime (`YYYY-MM-DD` or `YYYY-MM-DD HH:MM:SS`) | Cannot be in the future. |
| `resolved_at` | Conditional | Parseable date/datetime or blank | Required if `Resolved`/`Closed`; must be blank if `Open`/`In Progress`; `>= submitted_at`. |
| `status` | Yes | `Open`, `In Progress`, `Resolved`, `Closed` | Case-insensitive canonicalized. |
| `location_description` | Optional | Free text | Alias: `location`. |
| `resolution_remarks` | Optional | Free text | Alias: `remarks`. |
| `feedback_text` | Optional | Free text | Automatically analysed via TextBlob on import. |
