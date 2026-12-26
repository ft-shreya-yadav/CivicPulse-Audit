"""TextBlob sentiment analysis and TF-IDF keyword extraction tests."""

from __future__ import annotations

import pandas as pd

from civicpulse.sentiment import (
    analyze_sentiment,
    extract_negative_feedback_keywords,
    extract_top_keywords,
    summarize_sentiment,
)


def test_sentiment_classification_thresholds():
    pol_pos, label_pos = analyze_sentiment("The repair was very fast, excellent and satisfactory.")
    assert pol_pos is not None and pol_pos > 0.1
    assert label_pos == "Positive"

    pol_neg, label_neg = analyze_sentiment("Terrible delay and awful response from the department.")
    assert pol_neg is not None and pol_neg < -0.1
    assert label_neg == "Negative"

    pol_neu, label_neu = analyze_sentiment("The ticket was closed after inspection.")
    assert pol_neu is not None and -0.1 <= pol_neu <= 0.1
    assert label_neu == "Neutral"

    # Empty/missing feedback must NEVER become Neutral
    assert analyze_sentiment("") == (None, None)
    assert analyze_sentiment(None) == (None, None)
    assert analyze_sentiment("   ") == (None, None)


def test_sentiment_summary_and_tfidf_keywords(sample_complaints_df):
    summary = summarize_sentiment(sample_complaints_df)
    assert summary["feedback_count"] == 7
    assert summary["missing_feedback_count"] == 3
    assert summary["positive_count"] == 3
    assert summary["neutral_count"] == 2
    assert summary["negative_count"] == 2

    kw = extract_top_keywords(sample_complaints_df["description"], top_n=8)
    assert not kw.empty
    assert list(kw.columns) == ["keyword", "score"]

    neg_kw = extract_negative_feedback_keywords(sample_complaints_df, top_n=5)
    assert not neg_kw.empty

    # Empty text collection handled safely
    assert extract_top_keywords(pd.Series([], dtype=str)).empty
    assert extract_top_keywords(["   ", ""]).empty
