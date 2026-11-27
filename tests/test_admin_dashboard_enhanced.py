"""Integration and unit tests for the enhanced MoodMentor Admin Dashboard.
Verifies all 10 Admin Space sections, role authorization, privacy safeguards, and performance instrumentation.
"""
from datetime import datetime, timezone
import pytest
from starlette.testclient import TestClient

from backend.auth.security import create_access_token, hash_password
from backend.db.database import get_db
from backend.db.models import Analysis, JournalEntry, Recommendation, User, UserFeedback
from backend.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def db_session():
    db = next(get_db())
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module")
def setup_users_and_data(db_session):
    """Seed test admin and regular users with distinct analysis and feedback records."""
    # 1. Admin user
    admin_user = db_session.query(User).filter_by(email="enhanced_admin@test.com").first()
    if not admin_user:
        admin_user = User(
            username="enh_admin",
            email="enhanced_admin@test.com",
            password_hash=hash_password("admin_pass_123"),
            role="admin",
            account_status="active",
            created_at=datetime.now(timezone.utc),
        )
        db_session.add(admin_user)
        db_session.commit()
        db_session.refresh(admin_user)

    # 2. Regular user
    reg_user = db_session.query(User).filter_by(email="enhanced_user@test.com").first()
    if not reg_user:
        reg_user = User(
            username="enh_user",
            email="enhanced_user@test.com",
            password_hash=hash_password("user_pass_123"),
            role="user",
            account_status="active",
            created_at=datetime.now(timezone.utc),
        )
        db_session.add(reg_user)
        db_session.commit()
        db_session.refresh(reg_user)

    # 3. Seed sample analysis, recommendation and feedback
    analysis = Analysis(
        user_id=reg_user.id,
        source="text",
        input_text="I am feeling overwhelmed with work and anxious about deadlines.",
        compound=-0.65,
        positive=0.05,
        negative=0.70,
        neutral=0.25,
        label="Negative",
        emotion="Fear",
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(analysis)
    db_session.commit()
    db_session.refresh(analysis)

    rec = Recommendation(
        user_id=reg_user.id,
        report_id=analysis.id,
        recommendation_text="Take a 5-minute deep breathing break to ground your thoughts.",
        associated_emotion="Fear",
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(rec)
    db_session.commit()
    db_session.refresh(rec)

    fb = UserFeedback(
        user_id=reg_user.id,
        recommendation_id=rec.id,
        report_id=analysis.id,
        feedback_status="rejected",
        rejection_reason="Difficult to follow",
        rejection_comment="Too busy right now",
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(fb)
    db_session.commit()

    admin_token = create_access_token(admin_user.id)
    user_token = create_access_token(reg_user.id)

    return {
        "admin_user": admin_user,
        "reg_user": reg_user,
        "admin_token": admin_token,
        "user_token": user_token,
        "admin_headers": {"Authorization": f"Bearer {admin_token}"},
        "user_headers": {"Authorization": f"Bearer {user_token}"},
    }


def test_role_authorization_guards_admin_endpoints(client, setup_users_and_data):
    """Verify regular users get 403 Forbidden while admins get 200 OK on all admin endpoints."""
    user_headers = setup_users_and_data["user_headers"]
    admin_headers = setup_users_and_data["admin_headers"]

    endpoints = [
        "/admin/analytics/overview-trends",
        "/admin/analytics/emotions",
        "/admin/analytics/recommendations",
        "/admin/analytics/feedback",
        "/admin/analytics/safety",
        "/admin/system/config",
        "/admin/stats/users",
        "/admin/stats/analyses",
        "/admin/stats/recommendations",
        "/admin/performance",
        "/admin/users",
        "/admin/audit-logs",
        "/admin/reports",
    ]

    for ep in endpoints:
        # Regular user must be rejected
        u_res = client.get(ep, headers=user_headers)
        assert u_res.status_code == 403, f"Expected 403 for user on {ep}, got {u_res.status_code}"

        # Admin must be granted access
        a_res = client.get(ep, headers=admin_headers)
        assert a_res.status_code == 200, f"Expected 200 for admin on {ep}, got {a_res.status_code}"


def test_admin_overview_trends(client, setup_users_and_data):
    """Verify Overview charts data endpoint returns required structures."""
    admin_headers = setup_users_and_data["admin_headers"]
    res = client.get("/admin/analytics/overview-trends", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()

    assert "registration_trends" in data
    assert "daily_analyses" in data
    assert "monthly_analyses" in data
    assert "emotion_distribution" in data
    assert "feedback_comparison" in data
    assert isinstance(data["registration_trends"], list)
    assert isinstance(data["emotion_distribution"], dict)


def test_admin_user_management_search_filter_and_activity(client, setup_users_and_data):
    """Verify user list search, filtering, and safe user activity endpoint."""
    admin_headers = setup_users_and_data["admin_headers"]
    reg_user = setup_users_and_data["reg_user"]
    admin_user = setup_users_and_data["admin_user"]

    # Search by username
    search_res = client.get(f"/admin/users?search={reg_user.username}", headers=admin_headers)
    assert search_res.status_code == 200
    users = search_res.json()
    assert isinstance(users, list)
    assert any(u["username"] == reg_user.username for u in users)

    # Filter by status
    active_res = client.get("/admin/users?status=active", headers=admin_headers)
    assert active_res.status_code == 200
    for u in active_res.json():
        assert u["account_status"] == "active"

    # User activity (safe metrics only)
    act_res = client.get(f"/admin/users/{reg_user.id}/activity", headers=admin_headers)
    assert act_res.status_code == 200
    act_data = act_res.json()
    assert act_data["user_id"] == reg_user.id
    assert "total_journals" in act_data
    assert "total_analyses" in act_data
    assert "total_recommendations" in act_data
    # Assert private text is NOT returned
    assert "journal_text" not in act_data
    assert "password_hash" not in act_data

    # Prevent Admin Self-Deactivation
    self_deact = client.patch(
        f"/admin/users/{admin_user.id}/status",
        json={"account_status": "inactive"},
        headers=admin_headers,
    )
    assert self_deact.status_code == 400
    assert "cannot deactivate their own account" in self_deact.json()["detail"].lower()


def test_admin_emotion_analytics_endpoints(client, setup_users_and_data):
    """Verify emotion distribution, dominant counts, and weekly/monthly trend aggregations."""
    admin_headers = setup_users_and_data["admin_headers"]

    # Weekly
    res_w = client.get("/admin/analytics/emotions?timeframe=weekly", headers=admin_headers)
    assert res_w.status_code == 200
    data_w = res_w.json()
    assert "total_analyzed" in data_w
    assert "emotion_distribution" in data_w
    assert "emotion_percentages" in data_w
    assert "most_frequent_emotion" in data_w
    assert "weekly_trends" in data_w

    # Verify 6 emotions
    six_emotions = ["Sadness", "Joy", "Love", "Anger", "Fear", "Surprise"]
    for emo in six_emotions:
        assert emo in data_w["emotion_distribution"]
        assert emo in data_w["emotion_percentages"]

    # Monthly
    res_m = client.get("/admin/analytics/emotions?timeframe=monthly", headers=admin_headers)
    assert res_m.status_code == 200
    assert "monthly_trends" in res_m.json()


def test_admin_recommendation_analytics(client, setup_users_and_data):
    """Verify recommendation volume, acceptance %, top activities, and category breakdown."""
    admin_headers = setup_users_and_data["admin_headers"]
    res = client.get("/admin/analytics/recommendations", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()

    assert "total_generated" in data
    assert "acceptance_percentage" in data
    assert "rejection_percentage" in data
    assert "top_activities" in data
    assert "accepted_categories" in data
    assert "usage_trends" in data
    assert isinstance(data["top_activities"], list)


def test_admin_feedback_analytics_rejection_reasons(client, setup_users_and_data):
    """Verify detailed feedback analysis, 6 rejection reasons breakdown, and most common reason."""
    admin_headers = setup_users_and_data["admin_headers"]
    res = client.get("/admin/analytics/feedback", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()

    assert "total_feedback" in data
    assert "rejection_reasons" in data
    assert "rejection_percentages" in data
    assert "most_common_rejection_reason" in data
    assert "feedback_trends" in data

    reasons = data["rejection_reasons"]
    expected_reasons = [
        "Not relevant to my situation",
        "Not useful",
        "Already tried this",
        "Difficult to follow",
        "Not comfortable with this suggestion",
        "Other",
    ]
    for r in expected_reasons:
        assert r in reasons


def test_admin_safety_monitoring_privacy_and_stats(client, setup_users_and_data):
    """Verify privacy-conscious safety monitoring, alert rate, and ethical disclaimer."""
    admin_headers = setup_users_and_data["admin_headers"]
    res = client.get("/admin/analytics/safety", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()

    assert "total_analyzed_sessions" in data
    assert "safety_alerts_count" in data
    assert "alert_percentage" in data
    assert "safety_trends" in data
    assert "system_status" in data
    assert "disclaimer" in data

    # Assert ethical disclaimer is present
    assert "clinical" in data["disclaimer"].lower()
    # Ensure no raw personal content is leaked
    assert "input_text" not in data
    assert "journal_text" not in data


def test_admin_audit_logs_search_and_pagination(client, setup_users_and_data):
    """Verify audit trails support search, pagination, and action filtering."""
    admin_headers = setup_users_and_data["admin_headers"]

    # Filter by action
    res_act = client.get("/admin/audit-logs?action=user_registered&limit=20", headers=admin_headers)
    assert res_act.status_code == 200
    logs = res_act.json()
    assert isinstance(logs, list)

    # Search query
    res_search = client.get("/admin/audit-logs?search=admin&limit=20", headers=admin_headers)
    assert res_search.status_code == 200
    assert isinstance(res_search.json(), list)


def test_admin_system_config_and_security(client, setup_users_and_data):
    """Verify system config technical stack overview without exposing secrets."""
    admin_headers = setup_users_and_data["admin_headers"]
    res = client.get("/admin/system/config", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()

    assert "platform" in data
    assert "ai_engine" in data
    assert "database" in data
    assert "security" in data

    ai = data["ai_engine"]
    assert "DistilBERT" in ai["emotion_model"]
    assert "VADER" in ai["sentiment_analyzer"]

    sec = data["security"]
    assert sec["jwt_algorithm"] == "HS256"
    assert "SECRET_KEY" not in str(data)  # Never leak JWT secret


def test_endpoint_level_performance_metrics(client, setup_users_and_data):
    """Verify API performance includes endpoint-wise stats and server start time."""
    admin_headers = setup_users_and_data["admin_headers"]

    # Make a few distinct calls
    client.get("/admin/stats/users", headers=admin_headers)
    client.get("/admin/analytics/emotions", headers=admin_headers)

    res = client.get("/admin/performance", headers=admin_headers)
    assert res.status_code == 200
    perf = res.json()

    assert "server_start_time" in perf
    assert "total_requests" in perf
    assert "successful_requests" in perf
    assert "failed_requests" in perf
    assert "endpoints" in perf
    assert isinstance(perf["endpoints"], dict)
    assert len(perf["endpoints"]) > 0
