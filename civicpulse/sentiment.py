"""Basic Natural Language Processing: TextBlob sentiment & TF-IDF keywords.

Note:
- TextBlob provides a rule/lexicon-based English sentiment polarity score in
  [-1.0, +1.0]. It is NOT a custom-trained AI model and has known limitations
  with sarcasm, regional languages, mixed-language text, and context-dependent
  phrasing.
- TF-IDF (Scikit-learn) highlights statistically distinctive words across the
  available complaint descriptions or negative feedback records.
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from textblob import TextBlob

from civicpulse.config import SENTIMENT_NEG_THRESHOLD, SENTIMENT_POS_THRESHOLD

# Extra civic-domain filler words that add little diagnostic value in TF-IDF charts.
EXTRA_STOP_WORDS = {
    "ward",
    "complaint",
    "please",
    "issue",
    "problem",
    "area",
    "near",
    "days",
    "day",
    "since",
    "reported",
    "request",
    "need",
    "needs",
    "still",
    "causing",
    "residents",
    "local",
    "public",
    "city",
    "main",
    "road",
    "street",
}

COMBINED_STOP_WORDS = sorted(ENGLISH_STOP_WORDS.union(EXTRA_STOP_WORDS))


def analyze_sentiment(
    text: str | None,
    *,
    pos_threshold: float = SENTIMENT_POS_THRESHOLD,
    neg_threshold: float = SENTIMENT_NEG_THRESHOLD,
) -> tuple[float | None, str | None]:
    """Compute TextBlob sentiment polarity and label for a single feedback string.

    Returns ``(None, None)`` for missing or blank feedback so absent feedback is
    never misclassified as ``Neutral``.
    """
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return None, None
    cleaned = str(text).strip()
    if not cleaned:
        return None, None

    polarity = float(TextBlob(cleaned).sentiment.polarity)
    polarity = round(polarity, 4)

    if polarity > pos_threshold:
        label = "Positive"
    elif polarity < neg_threshold:
        label = "Negative"
    else:
        label = "Neutral"
    return polarity, label


def summarize_sentiment(df: pd.DataFrame) -> dict[str, Any]:
    """Calculate sentiment summary metrics using only records with analysed feedback."""
    empty_result: dict[str, Any] = {
        "total_records": int(len(df)),
        "feedback_count": 0,
        "missing_feedback_count": int(len(df)),
        "positive_count": 0,
        "neutral_count": 0,
        "negative_count": 0,
        "positive_pct": 0.0,
        "neutral_pct": 0.0,
        "negative_pct": 0.0,
        "avg_polarity": None,
        "distribution": pd.DataFrame(columns=["sentiment_label", "count", "percentage"]),
        "by_department": pd.DataFrame(
            columns=["department", "Positive", "Neutral", "Negative", "total", "negative_pct"]
        ),
        "by_category": pd.DataFrame(
            columns=["category", "Positive", "Neutral", "Negative", "total", "negative_pct"]
        ),
    }
    if df.empty or "sentiment_label" not in df.columns:
        return empty_result

    valid = df[df["sentiment_label"].isin(["Positive", "Neutral", "Negative"])].copy()
    fb_count = int(len(valid))
    if fb_count == 0:
        return empty_result

    counts = valid["sentiment_label"].value_counts().to_dict()
    pos = int(counts.get("Positive", 0))
    neu = int(counts.get("Neutral", 0))
    neg = int(counts.get("Negative", 0))

    avg_pol = None
    if "sentiment_polarity" in valid.columns:
        pol_series = pd.to_numeric(valid["sentiment_polarity"], errors="coerce").dropna()
        if not pol_series.empty:
            avg_pol = round(float(pol_series.mean()), 4)

    dist_rows = [
        {"sentiment_label": "Positive", "count": pos, "percentage": round(pos / fb_count * 100, 1)},
        {"sentiment_label": "Neutral", "count": neu, "percentage": round(neu / fb_count * 100, 1)},
        {"sentiment_label": "Negative", "count": neg, "percentage": round(neg / fb_count * 100, 1)},
    ]
    dist_df = pd.DataFrame(dist_rows)

    def _pivot_by(col: str) -> pd.DataFrame:
        if col not in valid.columns:
            return pd.DataFrame(
                columns=[col, "Positive", "Neutral", "Negative", "total", "negative_pct"]
            )
        ct = pd.crosstab(valid[col], valid["sentiment_label"])
        for label in ("Positive", "Neutral", "Negative"):
            if label not in ct.columns:
                ct[label] = 0
        ct = ct[["Positive", "Neutral", "Negative"]].copy()
        ct["total"] = ct.sum(axis=1)
        ct["negative_pct"] = (ct["Negative"] / ct["total"].replace(0, pd.NA) * 100).fillna(0).round(1)
        return ct.reset_index().sort_values("total", ascending=False).reset_index(drop=True)

    return {
        "total_records": int(len(df)),
        "feedback_count": fb_count,
        "missing_feedback_count": int(len(df) - fb_count),
        "positive_count": pos,
        "neutral_count": neu,
        "negative_count": neg,
        "positive_pct": round(pos / fb_count * 100, 1),
        "neutral_pct": round(neu / fb_count * 100, 1),
        "negative_pct": round(neg / fb_count * 100, 1),
        "avg_polarity": avg_pol,
        "distribution": dist_df,
        "by_department": _pivot_by("department"),
        "by_category": _pivot_by("category"),
    }


def _clean_for_tfidf(text: str) -> str:
    """Lowercase and strip numbers/punctuation for cleaner TF-IDF tokens."""
    text = re.sub(r"[^a-zA-Z\s]", " ", str(text).lower())
    return re.sub(r"\s+", " ", text).strip()


def extract_top_keywords(
    texts: list[str] | pd.Series,
    *,
    top_n: int = 12,
    ngram_range: tuple[int, int] = (1, 2),
) -> pd.DataFrame:
    """Extract top TF-IDF keywords from a collection of text documents.

    Returns a DataFrame with columns ``["keyword", "score"]`` sorted descending.
    Handles empty or tiny text collections gracefully without raising errors.
    """
    if texts is None:
        return pd.DataFrame(columns=["keyword", "score"])

    series = texts if isinstance(texts, pd.Series) else pd.Series(list(texts))
    cleaned_docs = [_clean_for_tfidf(t) for t in series.dropna().tolist()]
    cleaned_docs = [doc for doc in cleaned_docs if len(doc) >= 3]

    if not cleaned_docs:
        return pd.DataFrame(columns=["keyword", "score"])

    try:
        vectorizer = TfidfVectorizer(
            stop_words=COMBINED_STOP_WORDS,
            ngram_range=ngram_range,
            max_features=300,
            token_pattern=r"(?u)\b[a-zA-Z]{3,}\b",
            sublinear_tf=True,
        )
        matrix = vectorizer.fit_transform(cleaned_docs)
    except ValueError:
        # Raised when all documents contain only stop words or too-short tokens.
        return pd.DataFrame(columns=["keyword", "score"])

    if matrix.shape[1] == 0:
        return pd.DataFrame(columns=["keyword", "score"])

    mean_scores = matrix.mean(axis=0).A1
    vocab = vectorizer.get_feature_names_out()
    result = (
        pd.DataFrame({"keyword": vocab, "score": mean_scores})
        .sort_values("score", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )
    result["score"] = result["score"].round(4)
    return result


def extract_department_keywords(
    df: pd.DataFrame,
    department: str,
    *,
    top_n: int = 10,
) -> pd.DataFrame:
    """Extract top TF-IDF keywords from complaints belonging to one department."""
    if df.empty or "department" not in df.columns or "description" not in df.columns:
        return pd.DataFrame(columns=["keyword", "score"])
    subset = df[df["department"] == department]["description"]
    return extract_top_keywords(subset, top_n=top_n)


def extract_negative_feedback_keywords(
    df: pd.DataFrame,
    *,
    top_n: int = 10,
) -> pd.DataFrame:
    """Extract top TF-IDF keywords from feedback classified as Negative."""
    if df.empty or "sentiment_label" not in df.columns or "feedback_text" not in df.columns:
        return pd.DataFrame(columns=["keyword", "score"])
    subset = df[df["sentiment_label"] == "Negative"]["feedback_text"]
    return extract_top_keywords(subset, top_n=top_n)
