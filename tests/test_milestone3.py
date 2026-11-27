"""Comprehensive Milestone 3 test suite.
Covers:
1. User registration & login
2. JWT authentication
3. Role-based authorization
4. Text analysis
5. Recommendation generation
6. Recommendation persistence
7. Feedback submission & persistence
8. User history retrieval
9. Dashboard analytics
10. Admin analytics
11. Invalid and empty inputs
12. Unauthorized access attempts
13. Database error handling
14. End-to-end (E2E) integration test
15. API performance and pilot acceptance target verification
"""

import time
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from backend.auth.security import create_access_token
from backend.db.database import SessionLocal
from backend.db.models import Analysis, AuditTrail, JournalEntry, Recommendation, User, UserFeedback
from backend.main import app
from backend.services.recommendation import RECOMMENDATIONS, get_recommendations

client = TestClient(app)


@pytest.fixture(autouse=True)
def cleanup_test_data():
    yield
    db = SessionLocal()
    try:
        test_user_ids = list(
            db.scalars(select(User.id).where(User.username.like("m3_test_%")))
        )
        if test_user_ids:
            db.execute(delete(UserFeedback).where(UserFeedback.user_id.in_(test_user_ids)))
            db.execute(delete(Recommendation).where(Recommendation.user_id.in_(test_user_ids)))
            db.execute(delete(JournalEntry).where(JournalEntry.user_id.in_(test_user_ids)))
            db.execute(delete(AuditTrail).where(AuditTrail.user_id.in_(test_user_ids)))
            db.execute(delete(Analysis).where(Analysis.user_id.in_(test_user_ids)))
            db.execute(delete(User).where(User.id.in_(test_user_ids)))
            db.commit()
    finally:
        db.close()


def create_user_helper(role="user", status="active"):
    username = "m3_test_" + uuid.uuid4().hex[:8]
    creds = {
        "username": username,
        "email": f"{username}@example.com",
        "password": "Password123!",
    }
    reg_resp = client.post("/register", json=creds)
    assert reg_resp.status_code == 201

    if role != "user" or status != "active":
        db = SessionLocal()
        try:
            u = db.scalar(select(User).where(User.username == username))
            u.role = role
            u.account_status = status
            db.commit()
        finally:
            db.close()

    login_resp = client.post(
        "/login",
        json={"username": username, "password": creds["password"]},
    )
    if status == "inactive":
        return None, creds

    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    return headers, creds


# 1. User Registration & Login
def test_user_registration_and_login():
    headers, creds = create_user_helper()
    assert headers is not None

    me_resp = client.get("/me", headers=headers)
    assert me_resp.status_code == 200
    user_data = me_resp.json()
    assert user_data["username"] == creds["username"]
    assert user_data["role"] == "user"
    assert user_data["account_status"] == "active"
    assert user_data["last_login_at"] is not None


# 2. JWT Authentication
def test_jwt_authentication_valid_and_invalid():
    headers, _ = create_user_helper()

    # Valid token
    assert client.get("/me", headers=headers).status_code == 200

    # Malformed token
    bad_headers = {"Authorization": "Bearer not-a-real-jwt"}
    assert client.get("/me", headers=bad_headers).status_code == 401

    # Missing header
    assert client.get("/me").status_code == 401


# 3. Role-based Authorization
def test_role_based_authorization():
    user_headers, _ = create_user_helper(role="user")
    admin_headers, _ = create_user_helper(role="admin")

    # Regular user attempting admin endpoint -> 403
    resp_user = client.get("/admin/stats/users", headers=user_headers)
    assert resp_user.status_code == 403
    assert "admin" in resp_user.json()["detail"].lower()

    # Admin accessing admin endpoint -> 200
    resp_admin = client.get("/admin/stats/users", headers=admin_headers)
    assert resp_admin.status_code == 200
    assert "total_registered_users" in resp_admin.json()


# 4. Text Analysis (Public & Authenticated)
def test_text_analysis_returns_sentiment_emotion_recommendations():
    resp = client.post("/analyze", json={"text": "I feel so grateful and joyful today!"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["sentiment"]["label"] == "Positive"
    assert "recommendations" in data
    assert len(data["recommendations"]) <= 3
    assert "disclaimer" in data


# 5. Recommendation Generation
def test_recommendation_generation_all_emotions():
    emotions = ["sadness", "joy", "love", "anger", "fear", "surprise"]
    for emo in emotions:
        recs = get_recommendations(dominant_emotion=emo, count=3)
        assert len(recs) <= 3
        assert len(set(recs)) == len(recs)  # no duplicates
        assert all(isinstance(r, str) for r in recs)

    # Invalid emotion fallback
    fallback_recs = get_recommendations("unknown_alien_emotion", count=3)
    assert len(fallback_recs) == 1
    assert "reflect" in fallback_recs[0].lower()


# 6. Recommendation Persistence
def test_recommendation_persistence():
    headers, _ = create_user_helper()
    resp = client.post(
        "/my/analyze",
        json={"text": "I feel anxious and afraid about the upcoming test."},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "persisted_recommendations" in data
    assert len(data["persisted_recommendations"]) > 0
    rec_id = data["persisted_recommendations"][0]["id"]
    assert isinstance(rec_id, int)

    # Verify retrieval
    rec_list_resp = client.get("/my/recommendations", headers=headers)
    assert rec_list_resp.status_code == 200
    saved_ids = [r["id"] for r in rec_list_resp.json()]
    assert rec_id in saved_ids


# 7. Feedback Submission & Persistence
def test_feedback_submission_and_persistence():
    headers, _ = create_user_helper()
    analysis_resp = client.post(
        "/my/analyze",
        json={"text": "I am so proud of my sister and happy for her."},
        headers=headers,
    )
    rec = analysis_resp.json()["persisted_recommendations"][0]

    # Accept recommendation
    fb_resp = client.post(
        "/my/feedback",
        json={
            "recommendation_id": rec["id"],
            "report_id": analysis_resp.json()["report_id"],
            "feedback": "accepted",
        },
        headers=headers,
    )
    assert fb_resp.status_code == 200
    assert fb_resp.json()["feedback_status"] == "accepted"

    # Verify summary
    summary_resp = client.get("/my/feedback/summary", headers=headers)
    assert summary_resp.status_code == 200
    s_data = summary_resp.json()
    assert s_data["total_feedback"] >= 1
    assert s_data["accepted"] >= 1
    assert s_data["acceptance_percentage"] == 100.0


# 8. User History Retrieval & Privacy
def test_user_history_privacy():
    user1_headers, _ = create_user_helper()
    user2_headers, _ = create_user_helper()

    client.post("/my/analyze", json={"text": "Private journal of user 1."}, headers=user1_headers)
    client.post("/my/analyze", json={"text": "Private journal of user 2."}, headers=user2_headers)

    h1 = client.get("/my/history", headers=user1_headers).json()
    h2 = client.get("/my/history", headers=user2_headers).json()

    assert all("user 2" not in item["text"] for item in h1)
    assert all("user 1" not in item["text"] for item in h2)


# 9. Dashboard Analytics Endpoints
def test_user_dashboard_analytics_endpoints():
    headers, _ = create_user_helper()
    client.post("/my/analyze", json={"text": "I am having such a joyful and happy time."}, headers=headers)

    # Emotion summary
    s_resp = client.get("/my/dashboard/emotion-summary", headers=headers)
    assert s_resp.status_code == 200
    assert s_resp.json()["total_analyzed"] >= 1

    # Emotion distribution
    d_resp = client.get("/my/dashboard/emotion-distribution", headers=headers)
    assert d_resp.status_code == 200
    assert "distribution" in d_resp.json()

    # Trends (weekly and monthly)
    t_weekly = client.get("/my/dashboard/trends?timeframe=weekly", headers=headers)
    assert t_weekly.status_code == 200
    assert isinstance(t_weekly.json(), list)

    t_monthly = client.get("/my/dashboard/trends?timeframe=monthly", headers=headers)
    assert t_monthly.status_code == 200

    # Journal history
    j_resp = client.get("/my/dashboard/journal-history", headers=headers)
    assert j_resp.status_code == 200
    assert len(j_resp.json()) >= 1


# 10. Admin Analytics & User Management
def test_admin_analytics_and_management():
    admin_headers, _ = create_user_helper(role="admin")
    target_headers, target_creds = create_user_helper(role="user")

    # User stats
    u_stats = client.get("/admin/stats/users", headers=admin_headers)
    assert u_stats.status_code == 200
    assert u_stats.json()["total_registered_users"] >= 2

    # Analyses stats
    a_stats = client.get("/admin/stats/analyses", headers=admin_headers)
    assert a_stats.status_code == 200

    # Recommendation stats
    r_stats = client.get("/admin/stats/recommendations", headers=admin_headers)
    assert r_stats.status_code == 200

    # Audit logs
    audit_resp = client.get("/admin/audit-logs", headers=admin_headers)
    assert audit_resp.status_code == 200
    assert isinstance(audit_resp.json(), list)

    # System reports
    sys_rep = client.get("/admin/reports", headers=admin_headers)
    assert sys_rep.status_code == 200

    # User list
    u_list = client.get("/admin/users", headers=admin_headers)
    assert u_list.status_code == 200

    # Status update: deactivate user
    target_id = client.get("/me", headers=target_headers).json()["id"]
    deactivate_resp = client.patch(
        f"/admin/users/{target_id}/status",
        json={"account_status": "inactive"},
        headers=admin_headers,
    )
    assert deactivate_resp.status_code == 200
    assert deactivate_resp.json()["account_status"] == "inactive"

    # Deactivated user trying to call /me -> 403
    blocked_resp = client.get("/me", headers=target_headers)
    assert blocked_resp.status_code == 403


# 11. Invalid & Empty Inputs
def test_invalid_and_empty_inputs():
    headers, _ = create_user_helper()

    # Empty text
    assert client.post("/analyze", json={"text": ""}).status_code == 400
    assert client.post("/my/analyze", json={"text": "   "}, headers=headers).status_code == 400

    # Invalid feedback status
    bad_fb = client.post(
        "/my/feedback",
        json={"feedback": "maybe_later"},
        headers=headers,
    )
    assert bad_fb.status_code == 400


# 12. Unauthorized Access Attempts
def test_unauthorized_access_attempts():
    # Calling protected user endpoints without auth
    assert client.get("/my/overview").status_code == 401
    assert client.get("/my/dashboard/journal-history").status_code == 401
    assert client.post("/my/analyze", json={"text": "test"}).status_code == 401

    # Calling admin endpoints without auth
    assert client.get("/admin/stats/users").status_code == 401
    assert client.get("/admin/performance").status_code == 401


# 13. Database Error Handling
def test_database_error_handling():
    admin_headers, _ = create_user_helper(role="admin")

    # Update non-existent user
    resp = client.patch(
        "/admin/users/99999999/status",
        json={"account_status": "inactive"},
        headers=admin_headers,
    )
    assert resp.status_code == 400
    assert "not found" in resp.json()["detail"].lower()


# 14. End-to-End (E2E) Integration Test
def test_e2e_user_workflow():
    """
    Sign in -> Analyze journal entry -> Generate recommendations ->
    Accept/Reject recommendation -> Retrieve feedback summary -> View personal trends.
    """
    # 1. Register and sign in
    headers, creds = create_user_helper()
    me = client.get("/me", headers=headers).json()
    assert me["username"] == creds["username"]

    # 2. Analyze journal entry
    journal_text = "Today was a challenging day with lots of unexpected surprises and gratitude."
    analysis_resp = client.post("/my/analyze", json={"text": journal_text}, headers=headers)
    assert analysis_resp.status_code == 200
    report = analysis_resp.json()
    assert "saved_id" in report
    assert "persisted_recommendations" in report
    recs = report["persisted_recommendations"]
    assert len(recs) > 0

    # 3. Accept first recommendation, reject second (if exists)
    rec1 = recs[0]
    fb1 = client.post(
        "/my/feedback",
        json={"recommendation_id": rec1["id"], "feedback": "accepted"},
        headers=headers,
    )
    assert fb1.status_code == 200

    if len(recs) > 1:
        rec2 = recs[1]
        fb2 = client.post(
            "/my/feedback",
            json={"recommendation_id": rec2["id"], "feedback": "rejected"},
            headers=headers,
        )
        assert fb2.status_code == 200

    # 4. Retrieve feedback summary
    summary = client.get("/my/feedback/summary", headers=headers).json()
    assert summary["total_feedback"] >= 1
    assert summary["accepted"] >= 1

    # 5. View personal trends
    trends = client.get("/my/dashboard/trends?timeframe=weekly", headers=headers).json()
    assert isinstance(trends, list)
    assert len(trends) >= 1
    assert trends[0]["total_entries"] >= 1


# 15. Performance Target Measurement (p95 < 500 ms) and Pilot Acceptance Rate
def test_api_performance_and_pilot_acceptance():
    """
    Measure p95 response time for typical API workflow and verify pilot suggestion acceptance.
    """
    headers, _ = create_user_helper()
    admin_headers, _ = create_user_helper(role="admin")

    latencies = []
    # Execute batch of requests to measure latency under load
    for _ in range(25):
        t0 = time.perf_counter()
        resp = client.post("/analyze", json={"text": "Everything is going really well and peacefully."})
        dt_ms = (time.perf_counter() - t0) * 1000.0
        assert resp.status_code == 200
        latencies.append(dt_ms)

    sorted_lats = sorted(latencies)
    p95 = sorted_lats[int(len(sorted_lats) * 0.95)]
    print(f"\nMeasured p95 response time: {p95:.2f} ms")
    assert p95 < 500.0, f"p95 was {p95:.2f} ms (expected < 500 ms)"

    # Verify instrumented metrics from /admin/performance
    perf_resp = client.get("/admin/performance", headers=admin_headers)
    assert perf_resp.status_code == 200
    perf = perf_resp.json()
    assert perf["total_requests"] >= 25
    assert 0.0 <= perf["error_rate"] <= 100.0
    assert perf["p95_response_time_ms"] > 0.0

    # Simulate pilot suggestion acceptance (4 accepts, 1 reject = 80.0% >= 75% target)
    for i in range(4):
        client.post(
            "/my/feedback",
            json={"feedback": "accepted", "recommendation": f"Pilot recommendation item {i}"},
            headers=headers,
        )
    client.post(
        "/my/feedback",
        json={"feedback": "rejected", "recommendation": "Pilot recommendation item rejected"},
        headers=headers,
    )

    fb_summary = client.get("/my/feedback/summary", headers=headers).json()
    assert fb_summary["acceptance_percentage"] >= 75.0, f"Acceptance was {fb_summary['acceptance_percentage']}%"


# 16. Specific Admin Account Verification (admin@gmail.com / 11222334455)
def test_specific_admin_account_login_and_access():
    # Login with email
    resp = client.post(
        "/login",
        json={"username": "admin@gmail.com", "password": "11222334455"},
    )
    assert resp.status_code == 200, f"Failed login: {resp.text}"
    data = resp.json()
    assert "access_token" in data
    assert data["user"]["role"] == "admin"
    assert data["user"]["email"] == "admin@gmail.com"
    admin_token = data["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Verify access to admin endpoints
    stats_resp = client.get("/admin/stats/users", headers=admin_headers)
    assert stats_resp.status_code == 200
    assert "total_registered_users" in stats_resp.json()

    # Regular user cannot access
    user_headers, _ = create_user_helper(role="user")
    denied_resp = client.get("/admin/stats/users", headers=user_headers)
    assert denied_resp.status_code == 403


# 17. Rejection Reason & Comment Persistence and Admin Analytics
def test_rejection_reason_persistence_and_admin_aggregation():
    user_headers, _ = create_user_helper(role="user")
    admin_headers, _ = create_user_helper(role="admin")

    # 1. Analyze text to get recommendations
    ana_resp = client.post(
        "/my/analyze",
        json={"text": "I feel stressed out and overwhelmed with too many tasks."},
        headers=user_headers,
    )
    assert ana_resp.status_code == 200
    report = ana_resp.json()
    recs = report["persisted_recommendations"]
    assert len(recs) >= 2

    # 2. Reject rec1 with predefined reason
    rec1 = recs[0]
    rej1_resp = client.post(
        "/my/feedback",
        json={
            "recommendation_id": rec1["id"],
            "report_id": report["report_id"],
            "feedback": "rejected",
            "rejection_reason": "Not relevant to my situation",
            "rejection_comment": "Doesn't apply to my work routine",
        },
        headers=user_headers,
    )
    assert rej1_resp.status_code == 200
    data1 = rej1_resp.json()
    assert data1["feedback_status"] == "rejected"
    assert data1["rejection_reason"] == "Not relevant to my situation"
    assert data1["rejection_comment"] == "Doesn't apply to my work routine"

    # 3. Reject rec2 with 'Other' and custom comment
    rec2 = recs[1]
    rej2_resp = client.post(
        "/my/feedback",
        json={
            "recommendation_id": rec2["id"],
            "report_id": report["report_id"],
            "feedback": "rejected",
            "rejection_reason": "Other",
            "rejection_comment": "Prefer evening breathing sessions instead",
        },
        headers=user_headers,
    )
    assert rej2_resp.status_code == 200
    assert rej2_resp.json()["rejection_reason"] == "Other"

    # 4. Verify admin aggregation of rejection reasons
    admin_stats = client.get("/admin/stats/recommendations", headers=admin_headers).json()
    reasons = admin_stats.get("rejection_reasons", {})
    assert "Not relevant to my situation" in reasons
    assert reasons["Not relevant to my situation"] >= 1
    assert "Other" in reasons
    assert reasons["Other"] >= 1
    # Verify no private comments are exposed in admin stats
    assert "comments" not in admin_stats


# 18. Recommendation History includes Rejection Reasons
def test_user_recommendations_history_includes_reasons():
    user_headers, _ = create_user_helper(role="user")
    ana_resp = client.post(
        "/my/analyze",
        json={"text": "A wonderful cheerful day with great friends."},
        headers=user_headers,
    )
    rec = ana_resp.json()["persisted_recommendations"][0]

    client.post(
        "/my/feedback",
        json={
            "recommendation_id": rec["id"],
            "feedback": "rejected",
            "rejection_reason": "Already tried this",
            "rejection_comment": "Did this yesterday",
        },
        headers=user_headers,
    )

    # Fetch user recommendation history
    rec_history = client.get("/my/recommendations", headers=user_headers).json()
    matching = [r for r in rec_history if r["id"] == rec["id"]]
    assert len(matching) == 1
    assert matching[0]["feedback_status"] == "rejected"
    assert matching[0]["rejection_reason"] == "Already tried this"
    assert matching[0]["rejection_comment"] == "Did this yesterday"

