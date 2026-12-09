"""MoodMentor Python Package.

Exposes reusable NLP, sentiment analysis, emotion classification, recommendation,
and reporting functionality independently of the FastAPI server and database.
"""

__version__ = "4.0.0"

from backend.services.preprocessing import clean_text, preprocess
from backend.services.sentiment import analyze_sentiment, classify_sentiment
from backend.services.emotion_model import (
    DEFAULT_THRESHOLD,
    LABEL_NAMES,
    get_last_load_error,
    get_model_dir,
    predict as predict_emotion,
)
from backend.services.emotion import detect_emotion as detect_emotion_keywords
from backend.services.recommendation import (
    RECOMMENDATIONS,
    get_recommendations,
)
from backend.services.report import (
    DISCLAIMER_TEXT,
    build_csv_report,
    build_report,
    get_emotion,
)
from backend.services.validation import ValidationError, validate_text


def analyze_text(text: str, recommendation_count: int = 3) -> dict:
    """Run the full MoodMentor NLP analysis pipeline on a single text string.

    Executes validation, preprocessing, VADER sentiment analysis, DistilBERT
    multi-label emotion classification (with keyword fallback if configured),
    wellness recommendation generation, and structured report assembly.
    """
    report = build_report(text)
    emotion_data = report.get("emotion", {})
    dominant = emotion_data.get("label", "Mixed / unclear")
    detected = emotion_data.get("detected", [dominant])

    report["recommendations"] = get_recommendations(
        dominant_emotion=dominant,
        detected_emotions=detected,
        count=recommendation_count,
    )
    return report


__all__ = [
    "__version__",
    "DEFAULT_THRESHOLD",
    "DISCLAIMER_TEXT",
    "LABEL_NAMES",
    "RECOMMENDATIONS",
    "ValidationError",
    "analyze_sentiment",
    "analyze_text",
    "build_csv_report",
    "build_report",
    "classify_sentiment",
    "clean_text",
    "detect_emotion_keywords",
    "get_emotion",
    "get_last_load_error",
    "get_model_dir",
    "get_recommendations",
    "predict_emotion",
    "preprocess",
    "validate_text",
]
