"""Module 6 — Audit & Analytics, Priority Scoring, Sentiment & TF-IDF NLP."""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from civicpulse.analytics import (
    compute_department_performance,
    compute_kpis,
    compute_statistical_tests,
    compute_volume_breakdowns,
    detect_iqr_outliers,
    detect_monthly_spikes,
    detect_zscore_outliers,
    enrich_complaints_dataframe,
    get_overdue_complaints,
)
from civicpulse.eda_plots import (
    build_department_year_heatmap,
    build_resolution_distribution_plot,
    figure_to_png_bytes,
)
from civicpulse.config import (
    COLORS,
    IQR_MULTIPLIER,
    RESOLUTION_TARGET_DAYS,
    ROLLING_WINDOW_MONTHS,
    SPIKE_MIN_COUNT,
    SPIKE_MULTIPLIER,
    ZSCORE_THRESHOLD,
)
from civicpulse.dashboard import apply_plotly_theme, render_kpi_card
from civicpulse.database import get_session
from civicpulse.priority import score_active_complaints
from civicpulse.repository import list_departments, load_complaints_dataframe
from civicpulse.sentiment import (
    extract_department_keywords,
    extract_negative_feedback_keywords,
    extract_top_keywords,
    summarize_sentiment,
)
from civicpulse.utils import format_datetime


def render() -> None:
    """Render the full statistical audit, priority scoring, and NLP workspace."""
    st.markdown(
        """
        <div class="cp-hero">
            <h1>Audit and Analytics</h1>
            <p>Statistical outlier detection, rolling complaint spikes, department accountability, priority scoring, and basic NLP insights.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with get_session() as session:
        departments = [d.department_name for d in list_departments(session)]
        df = load_complaints_dataframe(session)

    if df.empty:
        st.info("No complaints found in SQLite. Register a complaint or load the demo dataset first.")
        return

    # Configurable analysis parameters
    with st.expander("Audit Parameters (Academic Assumptions)", expanded=False):
        p1, p2, p3, p4 = st.columns(4)
        target_days = p1.number_input(
            "Resolution Target (days)", min_value=1, max_value=90, value=RESOLUTION_TARGET_DAYS, step=1
        )
        iqr_mult = p2.number_input(
            "IQR Multiplier", min_value=1.0, max_value=4.0, value=float(IQR_MULTIPLIER), step=0.1
        )
        z_thresh = p3.number_input(
            "Z-Score Threshold", min_value=1.5, max_value=5.0, value=float(ZSCORE_THRESHOLD), step=0.5
        )
        spike_mult = p4.number_input(
            "Spike Multiplier", min_value=1.1, max_value=4.0, value=float(SPIKE_MULTIPLIER), step=0.1
        )

    tab_perf, tab_outliers, tab_spikes, tab_overdue, tab_priority, tab_nlp = st.tabs(
        [
            "Volume & Performance",
            "Outlier Detection",
            "Complaint Spikes",
            "Overdue Audit",
            "Priority Queue",
            "Sentiment & NLP",
        ]
    )

    # ------------------------------------------------------------------
    # TAB 1: VOLUME & RESOLUTION PERFORMANCE
    # ------------------------------------------------------------------
    with tab_perf:
        kpis = compute_kpis(df, resolution_target_days=int(target_days))
        volumes = compute_volume_breakdowns(df)

        r1, r2, r3, r4 = st.columns(4)
        r1.markdown(
            render_kpi_card(
                "Avg Resolution",
                f"{kpis['avg_resolution_days']:.2f} d" if kpis["avg_resolution_days"] is not None else "—",
                "Mean of resolved tickets",
            ),
            unsafe_allow_html=True,
        )
        r2.markdown(
            render_kpi_card(
                "Median Resolution",
                f"{kpis['median_resolution_days']:.2f} d" if kpis["median_resolution_days"] is not None else "—",
                "50th percentile",
                "navy",
            ),
            unsafe_allow_html=True,
        )
        r3.markdown(
            render_kpi_card(
                "Min / Max Resolution",
                (
                    f"{kpis['min_resolution_days']:.1f} / {kpis['max_resolution_days']:.1f} d"
                    if kpis["min_resolution_days"] is not None
                    else "—"
                ),
                "Fastest vs slowest",
                "amber",
            ),
            unsafe_allow_html=True,
        )
        r4.markdown(
            render_kpi_card(
                "Avg Unresolved Age",
                f"{kpis['avg_unresolved_age_days']:.1f} d" if kpis["avg_unresolved_age_days"] is not None else "—",
                f"{kpis['active_complaints']} active tickets",
                "warn",
            ),
            unsafe_allow_html=True,
        )

        st.markdown('<div class="cp-section-title">Department Accountability Comparison</div>', unsafe_allow_html=True)
        dept_perf = compute_department_performance(
            df, resolution_target_days=int(target_days), iqr_multiplier=float(iqr_mult)
        )
        sort_col = st.selectbox(
            "Sort Department Table By",
            options=[
                "total_complaints",
                "resolution_rate",
                "avg_resolution_days",
                "overdue_complaints",
                "iqr_outlier_count",
            ],
            index=0,
        )
        dept_sorted = dept_perf.sort_values(sort_col, ascending=False, na_position="last")
        st.dataframe(dept_sorted, use_container_width=True, hide_index=True)

        v1, v2 = st.columns(2)
        with v1:
            fig_cat = px.bar(
                volumes["by_category"].head(12).sort_values("count"),
                x="count",
                y="category",
                orientation="h",
                color_discrete_sequence=[COLORS["teal"]],
                labels={"count": "Complaints", "category": ""},
            )
            st.plotly_chart(apply_plotly_theme(fig_cat, "Top 12 Complaint Categories", height=360), use_container_width=True)
        with v2:
            fig_avg = px.bar(
                dept_perf.dropna(subset=["avg_resolution_days"]).sort_values("avg_resolution_days"),
                x="avg_resolution_days",
                y="department",
                orientation="h",
                text="avg_resolution_days",
                color_discrete_sequence=[COLORS["navy"]],
                labels={"avg_resolution_days": "Days", "department": ""},
            )
            fig_avg.update_traces(textposition="outside", cliponaxis=False)
            avg_valid = dept_perf.dropna(subset=["avg_resolution_days"])
            if not avg_valid.empty:
                fig_avg.update_xaxes(range=[0, float(avg_valid["avg_resolution_days"].max()) * 1.2])
            st.plotly_chart(apply_plotly_theme(fig_avg, "Avg Resolution Time by Department (Days)", height=360), use_container_width=True)

        st.caption(
            f"Note: Unresolved complaints are excluded from resolution-time averages (never treated as zero). "
            f"The {int(target_days)}-day target is an academic project assumption."
        )

        # Static publication-style EDA charts (Matplotlib & Seaborn) — keeps all Plotly charts above
        st.markdown(
            '<div class="cp-section-title">Exploratory Data Analysis — Static Charts (Matplotlib & Seaborn)</div>',
            unsafe_allow_html=True,
        )
        with st.expander("View & Download Static EDA Figures (PNG)", expanded=True):
            eda_f1, eda_f2 = st.columns([1.4, 1.0])
            with eda_f1:
                eda_depts = st.multiselect(
                    "Filter EDA Departments (optional)",
                    options=departments,
                    key="eda_dept_filter",
                    placeholder="All departments",
                )
            years_avail = sorted(
                pd.to_datetime(df["submitted_at"], errors="coerce").dropna().dt.year.unique().tolist()
            )
            with eda_f2:
                eda_years = st.multiselect(
                    "Filter EDA Years (optional)",
                    options=years_avail,
                    key="eda_year_filter",
                    placeholder="All years",
                )

            eda_df = df.copy()
            eda_df["_year"] = pd.to_datetime(eda_df["submitted_at"], errors="coerce").dt.year
            if eda_depts:
                eda_df = eda_df[eda_df["department"].isin(eda_depts)]
            if eda_years:
                eda_df = eda_df[eda_df["_year"].isin(eda_years)]
            eda_df = eda_df.drop(columns=["_year"])

            ec1, ec2 = st.columns(2)
            with ec1:
                hm_fig, hm_err = build_department_year_heatmap(eda_df)
                if hm_fig is not None:
                    st.pyplot(hm_fig, use_container_width=True)
                    st.download_button(
                        "Download Heatmap PNG",
                        data=figure_to_png_bytes(hm_fig),
                        file_name="civicpulse_department_year_heatmap.png",
                        mime="image/png",
                        use_container_width=True,
                    )
                    plt.close(hm_fig)
                else:
                    st.info(hm_err or "Heatmap unavailable for current filter.")
            with ec2:
                dist_fig, dist_err = build_resolution_distribution_plot(eda_df)
                if dist_fig is not None:
                    st.pyplot(dist_fig, use_container_width=True)
                    st.download_button(
                        "Download Distribution PNG",
                        data=figure_to_png_bytes(dist_fig),
                        file_name="civicpulse_resolution_distribution.png",
                        mime="image/png",
                        use_container_width=True,
                    )
                    plt.close(dist_fig)
                else:
                    st.info(dist_err or "Distribution plot unavailable for current filter.")

    # ------------------------------------------------------------------
    # TAB 2: IQR & Z-SCORE OUTLIER DETECTION
    # ------------------------------------------------------------------
    with tab_outliers:
        iqr_info = detect_iqr_outliers(df, multiplier=float(iqr_mult))
        z_info = detect_zscore_outliers(df, threshold=float(z_thresh))
        enriched = enrich_complaints_dataframe(df, resolution_target_days=int(target_days))
        resolved_plot = enriched.dropna(subset=["resolution_time_days"]).copy()

        st.markdown('<div class="cp-section-title">IQR Outlier Detection (Non-Parametric)</div>', unsafe_allow_html=True)
        ic1, ic2, ic3, ic4, ic5 = st.columns(5)
        ic1.metric("Q1 (25%)", f"{iqr_info['q1']} d" if iqr_info["q1"] is not None else "—")
        ic2.metric("Q3 (75%)", f"{iqr_info['q3']} d" if iqr_info["q3"] is not None else "—")
        ic3.metric("IQR (Q3−Q1)", f"{iqr_info['iqr']} d" if iqr_info["iqr"] is not None else "—")
        ic4.metric("Upper Threshold", f"{iqr_info['upper_threshold']} d" if iqr_info["upper_threshold"] is not None else "—")
        ic5.metric("IQR Outliers", f"{iqr_info['outlier_count']:,}")
        st.caption(iqr_info["note"])

        if not resolved_plot.empty:
            fig_box = px.box(
                resolved_plot,
                x="department",
                y="resolution_time_days",
                color="department",
                points="outliers",
                labels={"department": "", "resolution_time_days": "Resolution Time (days)"},
            )
            if iqr_info["upper_threshold"] is not None:
                fig_box.add_hline(
                    y=iqr_info["upper_threshold"],
                    line_dash="dash",
                    line_color=COLORS["red"],
                    annotation_text=f"IQR Upper Threshold ({iqr_info['upper_threshold']}d)",
                )
            fig_box.update_layout(showlegend=False)
            fig_box.update_xaxes(tickangle=-25)
            st.plotly_chart(
                apply_plotly_theme(fig_box, "Resolution Time Distribution & IQR Outliers by Department", height=390),
                use_container_width=True,
            )

        if not iqr_info["outliers"].empty:
            st.dataframe(iqr_info["outliers"], use_container_width=True, hide_index=True, height=240)
        else:
            st.info("No IQR resolution-time outliers found.")

        st.markdown('<div class="cp-section-title">Z-Score Outlier Detection (Mean & Std Dev)</div>', unsafe_allow_html=True)
        zc1, zc2, zc3 = st.columns(3)
        zc1.metric("Mean", f"{z_info['mean']} d" if z_info["mean"] is not None else "—")
        zc2.metric("Standard Deviation", f"{z_info['std']} d" if z_info["std"] is not None else "—")
        zc3.metric(f"Outliers (Z > {z_thresh:.1f})", f"{z_info['outlier_count']:,}")
        st.caption(z_info["note"])
        if not z_info["outliers"].empty:
            st.dataframe(z_info["outliers"], use_container_width=True, hide_index=True, height=240)

        st.info(
            "**IQR vs. Z-Score in simple terms:** **IQR** uses quartiles (middle 50% of tickets), so it is "
            "less affected by extreme delays and works well for skewed complaint data. **Z-score** measures how "
            "many standard deviations a complaint is from the average (`Z = (x - mean) / std`), which is best for "
            "identifying extreme values relative to the overall mean."
        )

        # SciPy Distribution Shape & Kruskal–Wallis Hypothesis Test
        st.markdown(
            '<div class="cp-section-title">Distribution Analysis &amp; Kruskal–Wallis Test (SciPy)</div>',
            unsafe_allow_html=True,
        )
        stat_info = compute_statistical_tests(df, min_group_size=5)
        sc1, sc2, sc3, sc4, sc5 = st.columns(5)
        sc1.metric("Sample Size (n)", f"{stat_info['sample_size']:,}")
        sc2.metric("Skewness", f"{stat_info['skewness']:.3f}" if stat_info["skewness"] is not None else "—")
        sc3.metric("Excess Kurtosis", f"{stat_info['kurtosis']:.3f}" if stat_info["kurtosis"] is not None else "—")
        sc4.metric("H-Statistic", f"{stat_info['h_statistic']:.4f}" if stat_info["h_statistic"] is not None else "—")
        p_str = (
            f"{stat_info['p_value']:.2e}"
            if stat_info["p_value"] is not None and stat_info["p_value"] < 0.001
            else (f"{stat_info['p_value']:.4f}" if stat_info["p_value"] is not None else "—")
        )
        sc5.metric("p-Value", p_str)

        st.write(stat_info["note"])
        if stat_info["included_departments"]:
            st.caption(
                f"Included departments (n ≥ {stat_info['min_group_size']}): "
                f"{', '.join(stat_info['included_departments'])}."
                + (
                    f" Excluded due to insufficient observations: {', '.join(stat_info['excluded_departments'])}."
                    if stat_info["excluded_departments"]
                    else ""
                )
            )

    # ------------------------------------------------------------------
    # TAB 3: MONTHLY COMPLAINT SPIKE DETECTION
    # ------------------------------------------------------------------
    with tab_spikes:
        spikes_all = detect_monthly_spikes(
            df,
            window_months=ROLLING_WINDOW_MONTHS,
            spike_multiplier=float(spike_mult),
            min_count=SPIKE_MIN_COUNT,
        )
        flagged = spikes_all[spikes_all["spike_flag"] == True].copy()  # noqa: E712

        st.markdown(
            f'<div class="cp-section-title">Monthly Complaint Spike Detection ({len(flagged):,} Flagged Events)</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            f"Baseline = rolling average of the previous **{ROLLING_WINDOW_MONTHS} months** (excluding the current month). "
            f"Flagged when `actual > {spike_mult:.1f} × baseline` AND `actual ≥ {SPIKE_MIN_COUNT}`."
        )

        sel_spike_dept = st.selectbox("Select Department to Visualise Trend vs. Baseline", options=departments)
        dept_series = spikes_all[spikes_all["department"] == sel_spike_dept].sort_values("month").copy()

        if not dept_series.empty:
            fig_sp = go.Figure()
            fig_sp.add_trace(
                go.Scatter(
                    x=dept_series["month"],
                    y=dept_series["actual_count"],
                    mode="lines+markers",
                    name="Actual Complaints",
                    line=dict(color=COLORS["navy"], width=2.2),
                )
            )
            fig_sp.add_trace(
                go.Scatter(
                    x=dept_series["month"],
                    y=dept_series["historical_baseline"],
                    mode="lines",
                    name=f"{ROLLING_WINDOW_MONTHS}-Month Rolling Baseline",
                    line=dict(color=COLORS["teal"], width=2, dash="dash"),
                )
            )
            dept_spikes = dept_series[dept_series["spike_flag"] == True]  # noqa: E712
            if not dept_spikes.empty:
                fig_sp.add_trace(
                    go.Scatter(
                        x=dept_spikes["month"],
                        y=dept_spikes["actual_count"],
                        mode="markers",
                        name="Spike Flagged",
                        marker=dict(color=COLORS["red"], size=10, symbol="diamond"),
                    )
                )
            fig_sp.update_xaxes(nticks=12, tickangle=-25)
            st.plotly_chart(
                apply_plotly_theme(fig_sp, f"{sel_spike_dept}: Actual Volume vs. Rolling Baseline", height=360),
                use_container_width=True,
            )

        if flagged.empty:
            st.info("No monthly complaint spikes detected under the current parameters.")
        else:
            st.markdown("**All Flagged Department-Month Spikes**")
            st.dataframe(flagged, use_container_width=True, hide_index=True, height=260)

    # ------------------------------------------------------------------
    # TAB 4: OVERDUE COMPLAINT AUDIT
    # ------------------------------------------------------------------
    with tab_overdue:
        overdue_df = get_overdue_complaints(df, resolution_target_days=int(target_days))
        st.markdown(
            f'<div class="cp-section-title">Overdue Active Complaints ({len(overdue_df):,})</div>',
            unsafe_allow_html=True,
        )
        if overdue_df.empty:
            st.success(f"No active complaints exceed the {int(target_days)}-day resolution target.")
        else:
            od_dept = st.multiselect("Filter Overdue by Department", options=departments, key="od_dept")
            view_od = overdue_df[overdue_df["department"].isin(od_dept)] if od_dept else overdue_df
            view_od_fmt = view_od.copy()
            view_od_fmt["submitted_at"] = view_od_fmt["submitted_at"].map(lambda d: format_datetime(d))
            st.dataframe(view_od_fmt, use_container_width=True, hide_index=True, height=340)
            st.download_button(
                "Export Overdue Audit CSV",
                data=view_od.to_csv(index=False).encode("utf-8"),
                file_name="overdue_complaints_audit.csv",
                mime="text/csv",
            )

    # ------------------------------------------------------------------
    # TAB 5: PRIORITY SCORING QUEUE
    # ------------------------------------------------------------------
    with tab_priority:
        priority_df = score_active_complaints(df, resolution_target_days=int(target_days))
        st.markdown(
            '<div class="cp-section-title">Active Complaint Priority Queue (0–100 Rule-Based Score)</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            "Academic decision-support score (NOT an official government decision or trained AI model). "
            "Weights: Age (25) + Overdue (25) + Category Urgency (25) + Negative Feedback (10) + Similar Ward Complaints (15). "
            "If feedback is absent, 0 points are awarded for the feedback factor. Resolved and Closed complaints are excluded."
        )

        if priority_df.empty:
            st.success("All complaints are Resolved or Closed — no active priority queue items.")
        else:
            b_counts = priority_df["priority_band"].value_counts().to_dict()
            pc1, pc2, pc3, pc4 = st.columns(4)
            pc1.markdown(render_kpi_card("Critical (80–100)", str(b_counts.get("Critical", 0)), "Immediate review", "warn"), unsafe_allow_html=True)
            pc2.markdown(render_kpi_card("High (60–79)", str(b_counts.get("High", 0)), "Elevated urgency", "amber"), unsafe_allow_html=True)
            pc3.markdown(render_kpi_card("Medium (30–59)", str(b_counts.get("Medium", 0)), "Standard follow-up", "default"), unsafe_allow_html=True)
            pc4.markdown(render_kpi_card("Low (0–29)", str(b_counts.get("Low", 0)), "Monitor", "navy"), unsafe_allow_html=True)

            band_filter = st.multiselect(
                "Filter Priority Bands",
                options=["Critical", "High", "Medium", "Low"],
                key="prio_band_filter",
                placeholder="All bands",
            )
            p_view = (
                priority_df[priority_df["priority_band"].isin(band_filter)]
                if band_filter
                else priority_df
            )
            st.dataframe(
                p_view[
                    [
                        "complaint_reference",
                        "department",
                        "ward",
                        "category",
                        "age_days",
                        "priority_score",
                        "priority_band",
                        "age_score",
                        "overdue_score",
                        "urgency_score",
                        "feedback_score",
                        "similar_score",
                        "reasons",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
                height=340,
            )

    # ------------------------------------------------------------------
    # TAB 6: SENTIMENT ANALYSIS (TEXTBLOB) & TF-IDF KEYWORD EXTRACTION
    # ------------------------------------------------------------------
    with tab_nlp:
        st.markdown('<div class="cp-section-title">Feedback Sentiment Analysis (TextBlob)</div>', unsafe_allow_html=True)
        sent = summarize_sentiment(df)

        sc1, sc2, sc3, sc4 = st.columns(4)
        sc1.markdown(render_kpi_card("Analysed Feedback", f"{sent['feedback_count']:,}", f"{sent['missing_feedback_count']:,} without feedback", "navy"), unsafe_allow_html=True)
        sc2.markdown(render_kpi_card("Positive", f"{sent['positive_pct']:.1f}%", f"{sent['positive_count']:,} records (> +0.1)"), unsafe_allow_html=True)
        sc3.markdown(render_kpi_card("Neutral", f"{sent['neutral_pct']:.1f}%", f"{sent['neutral_count']:,} records (−0.1 to +0.1)", "amber"), unsafe_allow_html=True)
        sc4.markdown(render_kpi_card("Negative", f"{sent['negative_pct']:.1f}%", f"{sent['negative_count']:,} records (< −0.1)", "warn"), unsafe_allow_html=True)

        if sent["feedback_count"] > 0:
            nc1, nc2 = st.columns([1, 1.4])
            with nc1:
                fig_sent = px.pie(
                    sent["distribution"],
                    names="sentiment_label",
                    values="count",
                    hole=0.5,
                    color="sentiment_label",
                    color_discrete_map={
                        "Positive": COLORS["green"],
                        "Neutral": COLORS["grey"],
                        "Negative": COLORS["red"],
                    },
                )
                fig_sent.update_traces(textinfo="percent+label")
                st.plotly_chart(apply_plotly_theme(fig_sent, "Sentiment Distribution", height=320), use_container_width=True)
            with nc2:
                dept_s = sent["by_department"]
                fig_ds = px.bar(
                    dept_s,
                    x="department",
                    y=["Positive", "Neutral", "Negative"],
                    barmode="stack",
                    color_discrete_map={
                        "Positive": COLORS["green"],
                        "Neutral": COLORS["grey"],
                        "Negative": COLORS["red"],
                    },
                    labels={"value": "Feedback Count", "department": "", "variable": "Sentiment"},
                )
                fig_ds.update_xaxes(tickangle=-28)
                fig_ds = apply_plotly_theme(fig_ds, "Sentiment by Department", height=360)
                fig_ds.update_layout(
                    legend=dict(
                        orientation="h",
                        yanchor="bottom",
                        y=1.02,
                        xanchor="right",
                        x=1.0,
                        title_text="",
                    ),
                    margin=dict(l=20, r=24, t=68, b=40),
                )
                st.plotly_chart(fig_ds, use_container_width=True)

            with st.expander("Sentiment Breakdown by Category"):
                st.dataframe(sent["by_category"], use_container_width=True, hide_index=True)
        else:
            st.info("No feedback records are available yet for sentiment analysis.")

        st.markdown('<div class="cp-section-title">TF-IDF Keyword Extraction (Scikit-learn)</div>', unsafe_allow_html=True)
        kw_col1, kw_col2 = st.columns(2)
        with kw_col1:
            overall_kw = extract_top_keywords(df["description"], top_n=12)
            if not overall_kw.empty:
                fig_okw = px.bar(
                    overall_kw.sort_values("score"),
                    x="score",
                    y="keyword",
                    orientation="h",
                    color_discrete_sequence=[COLORS["teal"]],
                    labels={"score": "Mean TF-IDF Score", "keyword": ""},
                )
                st.plotly_chart(apply_plotly_theme(fig_okw, "Common Complaint Keywords", height=340), use_container_width=True)
            else:
                st.info("Insufficient complaint text for keyword extraction.")

        with kw_col2:
            neg_kw = extract_negative_feedback_keywords(df, top_n=10)
            if not neg_kw.empty:
                fig_nkw = px.bar(
                    neg_kw.sort_values("score"),
                    x="score",
                    y="keyword",
                    orientation="h",
                    color_discrete_sequence=[COLORS["red"]],
                    labels={"score": "Mean TF-IDF Score", "keyword": ""},
                )
                st.plotly_chart(apply_plotly_theme(fig_nkw, "Negative Feedback Keywords", height=340), use_container_width=True)
            else:
                st.info("Insufficient negative feedback text for keyword extraction.")

        kw_dept = st.selectbox("Inspect Department-Specific Keywords", options=departments, key="kw_dept_sel")
        dept_kw = extract_department_keywords(df, kw_dept, top_n=10)
        if not dept_kw.empty:
            fig_dkw = px.bar(
                dept_kw.sort_values("score"),
                x="score",
                y="keyword",
                orientation="h",
                color_discrete_sequence=[COLORS["navy"]],
                labels={"score": "Mean TF-IDF Score", "keyword": ""},
            )
            st.plotly_chart(apply_plotly_theme(fig_dkw, f"Top Keywords — {kw_dept}", height=300), use_container_width=True)

        st.caption(
            "NLP Limitations: TextBlob and TF-IDF are lexicon/statistical methods — NOT custom-trained AI models. "
            "Accuracy is limited for sarcasm, regional languages, mixed-language phrasing, and context-dependent expressions."
        )
