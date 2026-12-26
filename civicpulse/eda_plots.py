"""Static publication-quality EDA plots built with Matplotlib and Seaborn.

Complements the interactive Plotly dashboard charts with downloadable PNG
figures suitable for academic project reports and viva presentations.
"""

from __future__ import annotations

import io
from datetime import datetime

import matplotlib

# Always use non-interactive Agg backend so rendering works cleanly in servers & tests.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from civicpulse.analytics import enrich_complaints_dataframe
from civicpulse.config import COLORS


def figure_to_png_bytes(fig: plt.Figure, dpi: int = 150) -> bytes:
    """Serialize a Matplotlib Figure to PNG bytes for Streamlit download buttons."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    buf.seek(0)
    return buf.getvalue()


def build_department_year_heatmap(
    df: pd.DataFrame,
) -> tuple[plt.Figure | None, str | None]:
    """Create a Seaborn heatmap of complaint counts by Department x Year."""
    if df is None or df.empty:
        return None, "No complaint records match the current filter to draw the heatmap."

    work = df.copy()
    work["submitted_at"] = pd.to_datetime(work["submitted_at"], errors="coerce")
    work = work.dropna(subset=["submitted_at", "department"])
    if work.empty:
        return None, "No valid submission dates are available to draw the heatmap."

    work["year"] = work["submitted_at"].dt.year.astype(int)
    pivot = pd.crosstab(work["department"], work["year"]).sort_index()
    if pivot.empty:
        return None, "Insufficient data to build the department-by-year matrix."

    sns.set_theme(style="white")
    fig_height = max(4.2, 0.48 * len(pivot) + 1.6)
    fig, ax = plt.subplots(figsize=(8.6, fig_height))
    cmap = sns.light_palette(COLORS["teal"], as_cmap=True)

    sns.heatmap(
        pivot,
        annot=True,
        fmt="d",
        cmap=cmap,
        linewidths=0.6,
        linecolor="#E2E8F0",
        cbar_kws={"label": "Complaints"},
        ax=ax,
    )
    ax.set_title(
        "Complaint Volume Heatmap (Department × Year)",
        fontsize=12.5,
        fontweight="bold",
        color=COLORS["navy"],
        pad=12,
    )
    ax.set_xlabel("Year", fontsize=10, color=COLORS["navy"])
    ax.set_ylabel("")
    ax.tick_params(axis="x", labelsize=9.5, rotation=0)
    ax.tick_params(axis="y", labelsize=9)
    fig.tight_layout()
    return fig, None


def build_resolution_distribution_plot(
    df: pd.DataFrame,
    *,
    reference_date: datetime | None = None,
) -> tuple[plt.Figure | None, str | None]:
    """Create a Seaborn histogram + optional KDE of valid resolution times with mean/median."""
    if df is None or df.empty:
        return None, "No complaint records match the current filter to plot resolution times."

    enriched = enrich_complaints_dataframe(df, reference_date=reference_date)
    resolved = pd.to_numeric(enriched["resolution_time_days"], errors="coerce").dropna()
    resolved = resolved[resolved >= 0]

    if resolved.empty:
        return None, "No resolved complaints with valid resolution times match the current filter."

    values = resolved.to_numpy(dtype=float)
    mean_val = float(np.mean(values))
    median_val = float(np.median(values))
    std_val = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
    use_kde = bool(len(values) >= 3 and std_val > 0.0)

    sns.set_theme(style="whitegrid")
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    bins = min(30, max(5, int(np.sqrt(len(values))))) if std_val > 0 else 5

    sns.histplot(
        values,
        bins=bins,
        kde=use_kde,
        color=COLORS["teal"],
        edgecolor="white",
        alpha=0.72,
        ax=ax,
    )
    ax.axvline(
        mean_val,
        color=COLORS["red"],
        linestyle="--",
        linewidth=1.8,
        label=f"Mean: {mean_val:.2f} d",
    )
    ax.axvline(
        median_val,
        color=COLORS["navy"],
        linestyle="-",
        linewidth=1.8,
        label=f"Median: {median_val:.2f} d",
    )
    ax.set_title(
        f"Resolution Time Distribution (n = {len(values):,} resolved complaints)",
        fontsize=12.5,
        fontweight="bold",
        color=COLORS["navy"],
        pad=12,
    )
    ax.set_xlabel("Resolution Time (Days)", fontsize=10, color=COLORS["navy"])
    ax.set_ylabel("Number of Complaints", fontsize=10, color=COLORS["navy"])
    ax.legend(frameon=True, facecolor="white", edgecolor="#CBD5E1")
    sns.despine(ax=ax)
    fig.tight_layout()
    return fig, None
