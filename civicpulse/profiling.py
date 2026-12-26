"""Data profiling and transparent Data Quality Score (0-100) module.

Quality Score Formula (total weight = 100%):
- Completeness (35%): Share of non-empty required field values across rows.
- Uniqueness   (20%): Share of rows with unique complaint references.
- Validity     (25%): Share of rows with valid department, status, and parseable dates.
- Consistency  (20%): Share of rows obeying lifecycle date rules
                      (resolved_at >= submitted_at; Resolved/Closed have resolved_at;
                       Open/In Progress do not have resolved_at).
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from civicpulse.config import (
    ACTIVE_STATUSES,
    DEPARTMENTS,
    QUALITY_WEIGHTS,
    REQUIRED_IMPORT_COLUMNS,
    RESOLVED_STATUSES,
    VALID_STATUSES,
)
from civicpulse.utils import parse_datetime

VALID_DEPARTMENT_NAMES = {d["department_name"].lower() for d in DEPARTMENTS}


def _is_missing_series(series: pd.Series) -> pd.Series:
    """Return boolean mask marking NaN, None, or whitespace-only cells as missing."""
    return series.isna() | series.astype(str).str.strip().isin(["", "nan", "NaT", "None", "null"])


def profile_dataset(
    df: pd.DataFrame,
    *,
    required_columns: tuple[str, ...] = REQUIRED_IMPORT_COLUMNS,
    valid_departments: set[str] | None = None,
) -> dict[str, Any]:
    """Generate a comprehensive data quality profile for a raw or stored DataFrame."""
    dept_lookup = {d.lower() for d in valid_departments} if valid_departments else VALID_DEPARTMENT_NAMES

    if df is None or df.empty:
        return {
            "total_records": 0,
            "total_columns": int(len(df.columns)) if df is not None else 0,
            "missing_by_column": pd.DataFrame(columns=["column", "missing_count", "missing_pct"]),
            "duplicate_count": 0,
            "invalid_date_count": 0,
            "invalid_record_count": 0,
            "unique_departments": 0,
            "unique_categories": 0,
            "unique_wards": 0,
            "status_distribution": pd.DataFrame(columns=["status", "count"]),
            "earliest_submission": None,
            "latest_submission": None,
            "numeric_summary": pd.DataFrame(),
            "quality_score": 0.0,
            "quality_factors": {
                "completeness": 0.0,
                "uniqueness": 0.0,
                "validity": 0.0,
                "consistency": 0.0,
            },
            "explanations": ["Dataset is empty; no records are available for profiling."],
        }

    total_rows = len(df)
    total_cols = len(df.columns)

    # Missing values per column
    missing_rows = []
    for col in df.columns:
        miss = int(_is_missing_series(df[col]).sum())
        missing_rows.append(
            {
                "column": col,
                "missing_count": miss,
                "missing_pct": round(miss / total_rows * 100, 2),
            }
        )
    missing_df = (
        pd.DataFrame(missing_rows)
        .sort_values(["missing_count", "column"], ascending=[False, True])
        .reset_index(drop=True)
    )

    # Completeness (exclude resolved_at for Open / In Progress rows since blank is expected!)
    status_series = df["status"].astype(str).str.strip() if "status" in df.columns else pd.Series([""] * total_rows)
    total_req_cells = 0
    present_req_cells = 0
    for col in required_columns:
        if col not in df.columns:
            # Missing entire required column penalizes completeness directly.
            total_req_cells += total_rows
            continue
        if col == "resolved_at":
            mask_expected = status_series.isin(RESOLVED_STATUSES)
            expected_count = int(mask_expected.sum())
            if expected_count > 0:
                total_req_cells += expected_count
                present_req_cells += int((~_is_missing_series(df.loc[mask_expected, col])).sum())
        else:
            total_req_cells += total_rows
            present_req_cells += int((~_is_missing_series(df[col])).sum())
    completeness_score = (present_req_cells / total_req_cells * 100.0) if total_req_cells else 0.0

    # Uniqueness (duplicate complaint_reference values or exact duplicate rows)
    if "complaint_reference" in df.columns:
        refs = df["complaint_reference"].astype(str).str.strip().str.upper()
        non_empty_refs = refs[refs != ""]
        dup_refs = int(non_empty_refs.duplicated(keep="first").sum())
        duplicate_count = dup_refs
        uniqueness_score = ((total_rows - dup_refs) / total_rows * 100.0) if total_rows else 0.0
    else:
        dup_rows = int(df.duplicated(keep="first").sum())
        duplicate_count = dup_rows
        uniqueness_score = ((total_rows - dup_rows) / total_rows * 100.0) if total_rows else 0.0

    # Validity & consistency checks row by row
    invalid_date_count = 0
    validity_failures = 0
    consistency_failures = 0
    parsed_submitted: list[Any] = []

    dept_col = "department" if "department" in df.columns else None
    has_sub = "submitted_at" in df.columns
    has_res = "resolved_at" in df.columns
    has_status = "status" in df.columns

    for idx in range(total_rows):
        row = df.iloc[idx]
        row_valid = True
        row_consistent = True

        # Department validity
        if dept_col is not None:
            dept_val = str(row[dept_col]).strip().lower()
            if not dept_val or dept_val not in dept_lookup:
                row_valid = False
        else:
            row_valid = False

        # Status validity
        st_val = str(row["status"]).strip() if has_status else ""
        if st_val not in VALID_STATUSES:
            row_valid = False

        # Date parsing
        sub_dt = None
        res_dt = None
        if has_sub:
            try:
                sub_dt = parse_datetime(row["submitted_at"])
                if sub_dt is None:
                    row_valid = False
            except ValueError:
                invalid_date_count += 1
                row_valid = False
        else:
            row_valid = False

        if has_res:
            try:
                res_dt = parse_datetime(row["resolved_at"])
            except ValueError:
                invalid_date_count += 1
                row_valid = False

        parsed_submitted.append(sub_dt)

        # Consistency checks between status and dates
        if st_val in RESOLVED_STATUSES and res_dt is None:
            row_consistent = False
        if st_val in ACTIVE_STATUSES and res_dt is not None:
            row_consistent = False
        if sub_dt is not None and res_dt is not None and res_dt < sub_dt:
            row_consistent = False

        if not row_valid:
            validity_failures += 1
        if not row_consistent:
            consistency_failures += 1

    validity_score = ((total_rows - validity_failures) / total_rows * 100.0) if total_rows else 0.0
    consistency_score = ((total_rows - consistency_failures) / total_rows * 100.0) if total_rows else 0.0

    # Weighted overall score (0-100)
    quality_score = (
        completeness_score * (QUALITY_WEIGHTS["completeness"] / 100.0)
        + uniqueness_score * (QUALITY_WEIGHTS["uniqueness"] / 100.0)
        + validity_score * (QUALITY_WEIGHTS["validity"] / 100.0)
        + consistency_score * (QUALITY_WEIGHTS["consistency"] / 100.0)
    )
    quality_score = max(0.0, min(100.0, round(quality_score, 1)))

    # Descriptive summaries
    valid_sub_dates = [d for d in parsed_submitted if d is not None]
    earliest_sub = min(valid_sub_dates) if valid_sub_dates else None
    latest_sub = max(valid_sub_dates) if valid_sub_dates else None

    unique_depts = int(df["department"].replace("", pd.NA).dropna().nunique()) if "department" in df.columns else 0
    unique_cats = int(df["category"].replace("", pd.NA).dropna().nunique()) if "category" in df.columns else 0
    unique_wards = int(df["ward"].replace("", pd.NA).dropna().nunique()) if "ward" in df.columns else 0

    if has_status:
        st_counts = (
            df["status"]
            .replace("", "Missing")
            .value_counts()
            .rename_axis("status")
            .reset_index(name="count")
        )
    else:
        st_counts = pd.DataFrame(columns=["status", "count"])

    numeric_cols = df.select_dtypes(include="number")
    numeric_summary = (
        numeric_cols.describe().round(2).reset_index().rename(columns={"index": "statistic"})
        if not numeric_cols.empty
        else pd.DataFrame()
    )

    # Human-readable explanations
    explanations: list[str] = []
    missing_req_cols = [c for c in required_columns if c not in df.columns]
    if missing_req_cols:
        explanations.append(f"Missing required column(s): {', '.join(missing_req_cols)}.")
    if duplicate_count > 0:
        explanations.append(f"Found {duplicate_count} duplicate complaint reference(s).")
    if invalid_date_count > 0:
        explanations.append(f"Found {invalid_date_count} unparseable date value(s).")
    if validity_failures > 0:
        explanations.append(
            f"{validity_failures} row(s) have invalid departments, statuses, or dates."
        )
    if consistency_failures > 0:
        explanations.append(
            f"{consistency_failures} row(s) violate date-status consistency rules."
        )
    if not explanations:
        explanations.append("All required fields, references, statuses, and date rules look clean.")

    invalid_record_count = max(validity_failures, consistency_failures)

    return {
        "total_records": int(total_rows),
        "total_columns": int(total_cols),
        "missing_by_column": missing_df,
        "duplicate_count": int(duplicate_count),
        "invalid_date_count": int(invalid_date_count),
        "invalid_record_count": int(invalid_record_count),
        "unique_departments": unique_depts,
        "unique_categories": unique_cats,
        "unique_wards": unique_wards,
        "status_distribution": st_counts,
        "earliest_submission": earliest_sub,
        "latest_submission": latest_sub,
        "numeric_summary": numeric_summary,
        "quality_score": quality_score,
        "quality_factors": {
            "completeness": round(completeness_score, 1),
            "uniqueness": round(uniqueness_score, 1),
            "validity": round(validity_score, 1),
            "consistency": round(consistency_score, 1),
        },
        "explanations": explanations,
    }
