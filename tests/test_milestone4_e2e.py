"""Milestone 4 End-to-End Test Suite.

Covers:
1. Installable package imports (`moodmentor`) & reusable analysis API
2. CLI execution (`moodmentor analyze ...`) and error handling (empty, invalid, missing model)
3. Input & preprocessing (valid, empty, whitespace, invalid, too long)
4. Sentiment (VADER) & Emotion (DistilBERT 6 emotions + missing model fallback)
5. Recommendation engine (all 6 emotions, secondary emotions, deduplication, invalid fallback)
6. Authentication, DB persistence, filtered/searched/paginated history
7. Feedback acceptance, rejection + reasons, dashboard reflection
8. Personal CSV & PDF exports + Privacy-preserving Admin PDF/CSV exports
9. Complete isolated E2E workflow (cleaned up after each test)
"""

import os
import subprocess
import sys
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import moodmentor
from moodmentor.cli import main as cli_main
from backend.db.database import SessionLocal
from backend.db.models import Analysis, AuditTrail, JournalEntry, Recommendation, User, UserFeedback
from backend.main import app
from backend.services import emotion_model
from backend.services.pdf_export import (
    generate_admin_summary_pdf,
    generate_analysis_pdf,
    generate_user_history_pdf,
)
from backend.services.preprocessing import clean_text, preprocess
from backend.services.recommendation import RECOMMENDATIONS, get_recommendations
from backend.services.sentiment import analyze_sentiment
from backend.services.validation import ValidationError, validate_text

client = TestClient(app)

SIX_EMOTIONS = ["Sadness", "Joy", "Love", "Anger", "Fear", "Surprise"]


@pytest.fixture(autouse=True)
def cleanup_m4_test_users():
    """Clean up only isolated m4_test_* users created during tests; never touch real data."""
    yield
    db = SessionLocal()
    try:
        test_ids = list(db.scalars(select(User.id).where(User.username.like("m4_test_%"))))
        if test_ids:
            db.execute(delete(UserFeedback).where(UserFeedback.user_id.in_(test_ids)))
            db.execute(delete(Recommendation).where(Recommendation.user_id.in_(test_ids)))
            db.execute(delete(JournalEntry).where(JournalEntry.user_id.in_(test_ids)))
            db.execute(delete(AuditTrail).where(AuditTrail.user_id.in_(test_ids)))
            db.execute(delete(Analysis).where(Analysis.user_id.in_(test_ids)))
            db.execute(delete(User).where(User.id.in_(test_ids)))
            db.commit()
    finally:
        db.close()


def _create_isolated_user(role: str = "user"):
    uname = f"m4_test_{uuid.uuid4().hex[:8]}"
    creds = {"username": uname, "email": f"{uname}@example.com", "password": "Password123!"}
    reg = client.post("/register", json=creds)
    assert reg.status_code == 201

    if role == "admin":
        db = SessionLocal()
        try:
            u = db.scalar(select(User).where(User.username == uname))
            u.role = "admin"
            db.commit()
        finally:
            db.close()

    login = client.post("/login", json={"username": uname, "password": creds["password"]})
    assert login.status_code == 200
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, creds


# ---------- 1. Package & CLI Tests ----------

def test_package_exposes_reusable_api():
    assert moodmentor.__version__ == "4.0.0"
    res = moodmentor.analyze_text("I feel wonderfully excited about learning Python!")
    assert res["sentiment"]["label"] == "Positive"
    assert res["emotion"]["label"] in SIX_EMOTIONS + ["Mixed / unclear"]
    assert 1 <= len(res["recommendations"]) <= 3


def test_cli_analyze_and_error_handling(monkeypatch, capsys):
    # Valid execution (JSON output)
    code = cli_main(["analyze", "--text", "I am feeling happy today!", "--json"])
    assert code == 0
    captured = capsys.readouterr()
    assert '"label": "Positive"' in captured.out
    assert '"recommendations"' in captured.out

    # Empty text -> validation error (exit 2)
    code_empty = cli_main(["analyze", "--text", "   "])
    assert code_empty == 2

    # Invalid count -> exit 2
    code_bad_count = cli_main(["analyze", "--text", "Happy day", "--count", "99"])
    assert code_bad_count == 2

    # Missing model directory with strict --engine transformer -> exit 3
    monkeypatch.setenv("MOODMENTOR_MODEL_DIR", "C:/nonexistent_model_dir_xyz")
    emotion_model._load.cache_clear()
    code_missing_model = cli_main(["analyze", "--text", "Happy day", "--engine", "transformer"])
    assert code_missing_model == 3
    # Reset env and cache
    monkeypatch.delenv("MOODMENTOR_MODEL_DIR", raising=False)
    emotion_model._load.cache_clear()


# ---------- 2. Input & Preprocessing ----------

def test_input_validation_and_preprocessing():
    assert validate_text("  Hello world!  ") == "Hello world!"

    for bad_val in ["", "   \n\t ", None, 123, "123456!", "bad\x00text", "a" * 50_001]:
        with pytest.raises(ValidationError):
            validate_text(bad_val)

    pre = preprocess("Check https://example.com I am LOVING happy walks today!!")
    assert "http" not in pre["cleaned_text"]
    assert len(pre["tokens"]) > 0
    assert len(pre["lemmas"]) > 0


# ---------- 3. Sentiment & Emotion Analysis ----------

def test_vader_and_distilbert_with_missing_model_fallback(monkeypatch):
    # VADER check
    pos = analyze_sentiment("I am super thrilled and grateful!")
    assert pos["label"] == "Positive"
    assert pos["compound"] > 0.3

    neg = analyze_sentiment("I am heartbroken and furious.")
    assert neg["label"] == "Negative"
    assert neg["compound"] < -0.3

    # Real DistilBERT check (temporarily enable auto engine)
    monkeypatch.setenv("MOODMENTOR_EMOTION_ENGINE", "auto")
    emotion_model._load.cache_clear()
    pred = emotion_model.predict("I am feeling deeply joyful and appreciative today!")
    assert pred is not None
    assert pred["engine"] == "transformer"
    assert set(pred["scores"].keys()) == set(SIX_EMOTIONS)
    assert pred["label"] in SIX_EMOTIONS

    # Missing model graceful fallback returns None without crashing
    monkeypatch.setenv("MOODMENTOR_MODEL_DIR", "C:/definitely_missing_model_path")
    emotion_model._load.cache_clear()
    assert emotion_model.predict("I am happy") is None
    assert "not found" in (emotion_model.get_last_load_error() or "").lower()

    # Restore keyword mode for fast suite
    monkeypatch.delenv("MOODMENTOR_MODEL_DIR", raising=False)
    monkeypatch.setenv("MOODMENTOR_EMOTION_ENGINE", "keyword")
    emotion_model._load.cache_clear()


# ---------- 4. Recommendation Engine ----------

def test_recommendation_engine_all_categories_and_fallbacks():
    for emo in SIX_EMOTIONS:
        recs = get_recommendations(emo, count=3)
        assert 1 <= len(recs) <= 3
        assert len(set(recs)) == len(recs)  # No duplicates

    # Multiple detected emotions blending
    multi = get_recommendations("Sadness", detected_emotions=["Sadness", "Fear", "Anger"], count=3)
    assert len(multi) == 3
    assert len(set(multi)) == 3

    # Invalid & empty inputs fallback safely
    assert len(get_recommendations("", count=3)) == 1
    assert len(get_recommendations(None, count=3)) == 1
    assert len(get_recommendations("UnknownEmotion", count=3)) == 1
    assert get_recommendations("Joy", count=0) == []


# ---------- 5. E2E API + DB + Search/Filter/Pagination + Exports ----------

def test_e2e_user_workflow_filters_search_feedback_and_exports(monkeypatch):
    # Enable real transformer for the E2E analysis
    monkeypatch.setenv("MOODMENTOR_EMOTION_ENGINE", "auto")
    emotion_model._load.cache_clear()

    user_headers, creds = _create_isolated_user("user")
    admin_headers, _ = _create_isolated_user("admin")

    # 1. Analyze two distinct entries
    secret_journal_text = "Confidential personal entry: felt anxious about tomorrow's exam deadline."
    r1 = client.post("/my/analyze", json={"text": secret_journal_text}, headers=user_headers)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["emotion"]["engine"] == "transformer"
    assert len(d1["recommendations"]) == 3
    report_id_1 = d1["report_id"]
    rec_id_1 = d1["persisted_recommendations"][0]["id"]

    r2 = client.post(
        "/my/analyze",
        json={"text": "Wonderful celebration! I am so happy and thankful for my friends."},
        headers=user_headers,
    )
    assert r2.status_code == 200
    d2 = r2.json()
    rec_id_2 = d2["persisted_recommendations"][0]["id"]

    # 2. Search & Filter History API (/my/history & /my/dashboard/journal-history)
    search_resp = client.get("/my/history?search=exam", headers=user_headers)
    assert search_resp.status_code == 200
    assert len(search_resp.json()) == 1
    assert "exam" in search_resp.json()[0]["text"].lower()

    sent_resp = client.get("/my/history?sentiment=Positive", headers=user_headers)
    assert sent_resp.status_code == 200
    assert all(row["label"] == "Positive" for row in sent_resp.json())

    # Pagination
    page1 = client.get("/my/history?limit=1&offset=0", headers=user_headers).json()
    page2 = client.get("/my/history?limit=1&offset=1", headers=user_headers).json()
    assert len(page1) == 1 and len(page2) == 1
    assert page1[0]["id"] != page2[0]["id"]

    # 3. Submit Feedback (1 accepted, 1 rejected with reason)
    fb_acc = client.post(
        "/my/feedback",
        json={"feedback": "accepted", "recommendation_id": rec_id_2, "report_id": d2["report_id"]},
        headers=user_headers,
    )
    assert fb_acc.status_code == 200

    fb_rej = client.post(
        "/my/feedback",
        json={
            "feedback": "rejected",
            "recommendation_id": rec_id_1,
            "report_id": report_id_1,
            "rejection_reason": "Not relevant to my situation",
            "rejection_comment": "Private user note",
        },
        headers=user_headers,
    )
    assert fb_rej.status_code == 200

    # Filter recommendations by status
    acc_recs = client.get("/my/recommendations?status=accepted", headers=user_headers).json()
    assert len(acc_recs) == 1 and acc_recs[0]["id"] == rec_id_2

    rej_recs = client.get("/my/recommendations?status=rejected", headers=user_headers).json()
    assert len(rej_recs) == 1 and rej_recs[0]["rejection_reason"] == "Not relevant to my situation"

    # Dashboard reflection
    fb_summary = client.get("/my/dashboard/feedback-summary", headers=user_headers).json()
    assert fb_summary["accepted"] == 1
    assert fb_summary["rejected"] == 1
    assert fb_summary["acceptance_percentage"] == 50.0

    # 4. Personal PDF & CSV Exports
    pdf_single = client.post("/my/export/report-pdf", json=d1, headers=user_headers)
    assert pdf_single.status_code == 200
    assert pdf_single.headers["content-type"] == "application/pdf"
    assert pdf_single.content[:5] == b"%PDF-"

    pdf_hist = client.get("/my/export/history-pdf?search=exam", headers=user_headers)
    assert pdf_hist.status_code == 200
    assert pdf_hist.content[:5] == b"%PDF-"

    csv_hist = client.get("/my/export/history-csv?search=exam", headers=user_headers)
    assert csv_hist.status_code == 200
    assert "text/csv" in csv_hist.headers["content-type"]
    assert "Confidential personal entry" in csv_hist.text

    # 5. Admin Exports & Privacy Check
    # Regular user blocked from admin PDF export
    assert client.get("/admin/export/report-pdf", headers=user_headers).status_code == 403

    admin_pdf = client.get("/admin/export/report-pdf", headers=admin_headers)
    assert admin_pdf.status_code == 200
    assert admin_pdf.content[:5] == b"%PDF-"
    assert b"Confidential personal entry" not in admin_pdf.content
    assert b"Private user note" not in admin_pdf.content

    # Generate PDF helpers directly too (sanitization of emojis)
    emoji_pdf = generate_analysis_pdf(
        {
            "generated_at": "2026-12-06T12:00:00Z",
            "word_count": 3,
            "char_count": 15,
            "summary": "Happy mood 😊💙 — feeling great!",
            "sentiment": {"label": "Positive", "compound": 0.8, "positive": 0.8, "neutral": 0.2, "negative": 0.0},
            "emotion": {"label": "Joy", "engine": "transformer", "detected": ["Joy"], "scores": {"Joy": 0.99}},
            "recommendations": ["Take a walk ✨"],
        },
        username=creds["username"],
    )
    assert emoji_pdf[:5] == b"%PDF-"

    monkeypatch.setenv("MOODMENTOR_EMOTION_ENGINE", "keyword")
    emotion_model._load.cache_clear()
