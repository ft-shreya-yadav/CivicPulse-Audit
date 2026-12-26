-- CivicPulse Audit — Optional MySQL 8+ Database Schema
-- NOTE: SQLite (database/civicpulse.db) remains the default database.
-- Run this script ONLY against a dedicated MySQL database when opted in.
-- Do NOT use this script on SQLite.

CREATE TABLE IF NOT EXISTS departments (
    department_id   INT NOT NULL AUTO_INCREMENT,
    department_name VARCHAR(120) NOT NULL,
    description     TEXT NOT NULL,
    PRIMARY KEY (department_id),
    UNIQUE KEY uq_departments_name (department_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS import_batches (
    batch_id          INT NOT NULL AUTO_INCREMENT,
    original_filename VARCHAR(255) NOT NULL,
    imported_at       DATETIME NOT NULL,
    total_rows        INT NOT NULL DEFAULT 0,
    accepted_rows     INT NOT NULL DEFAULT 0,
    rejected_rows     INT NOT NULL DEFAULT 0,
    import_status     VARCHAR(40) NOT NULL DEFAULT 'Completed',
    file_hash         VARCHAR(64) NOT NULL,
    PRIMARY KEY (batch_id),
    KEY ix_import_batches_file_hash (file_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS complaints (
    complaint_id         INT NOT NULL AUTO_INCREMENT,
    complaint_reference  VARCHAR(32) NOT NULL,
    department_id        INT NOT NULL,
    category             VARCHAR(120) NOT NULL,
    ward                 VARCHAR(32) NOT NULL,
    description          TEXT NOT NULL,
    location_description VARCHAR(255) NULL,
    submitted_at         DATETIME NOT NULL,
    resolved_at          DATETIME NULL,
    status               VARCHAR(32) NOT NULL DEFAULT 'Open',
    resolution_remarks   TEXT NULL,
    source_type          VARCHAR(40) NOT NULL DEFAULT 'Manual Entry',
    import_batch_id      INT NULL,
    created_at           DATETIME NOT NULL,
    updated_at           DATETIME NOT NULL,
    PRIMARY KEY (complaint_id),
    UNIQUE KEY uq_complaints_reference (complaint_reference),
    KEY ix_complaints_department_id (department_id),
    KEY ix_complaints_status (status),
    KEY ix_complaints_submitted_at (submitted_at),
    KEY ix_complaints_ward (ward),
    KEY ix_complaints_source_type (source_type),
    CONSTRAINT fk_complaints_department
        FOREIGN KEY (department_id) REFERENCES departments (department_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_complaints_import_batch
        FOREIGN KEY (import_batch_id) REFERENCES import_batches (batch_id)
        ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS status_history (
    history_id      INT NOT NULL AUTO_INCREMENT,
    complaint_id    INT NOT NULL,
    previous_status VARCHAR(32) NULL,
    new_status      VARCHAR(32) NOT NULL,
    change_remarks  TEXT NOT NULL,
    changed_at      DATETIME NOT NULL,
    PRIMARY KEY (history_id),
    KEY ix_status_history_complaint_id (complaint_id),
    CONSTRAINT fk_status_history_complaint
        FOREIGN KEY (complaint_id) REFERENCES complaints (complaint_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS feedback (
    feedback_id        INT NOT NULL AUTO_INCREMENT,
    complaint_id       INT NOT NULL,
    feedback_text      TEXT NOT NULL,
    sentiment_polarity DOUBLE NULL,
    sentiment_label    VARCHAR(20) NULL,
    created_at         DATETIME NOT NULL,
    PRIMARY KEY (feedback_id),
    UNIQUE KEY uq_feedback_complaint_id (complaint_id),
    CONSTRAINT fk_feedback_complaint
        FOREIGN KEY (complaint_id) REFERENCES complaints (complaint_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
