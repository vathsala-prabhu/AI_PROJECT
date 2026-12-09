"""MoodMentor Streamlit UI. Talks to the FastAPI backend. Supports User and Admin Dashboards."""

from datetime import datetime
import io
import json
import os
import time
from urllib.parse import quote

import pandas as pd
import requests
import streamlit as st

from styles import (
    auth_panel,
    celebration_popup,
    eyebrow,
    inject_css,
    landing_grids,
    logo_html,
    page_header,
    score_bar,
)


API_URL = os.getenv("MOODMENTOR_API_URL", "http://127.0.0.1:8000")
TIMEOUT = 120


MIX_COLORS = {
    "Positive": "#2E9E5B",
    "Neutral": "#9AA7C7",
    "Negative": "#E5675B",
}


EMOTION_COLORS = {
    "Joy": "#F5B93A",
    "Sadness": "#5B8CFF",
    "Love": "#E88BAA",
    "Anger": "#E5675B",
    "Fear": "#9B7BE0",
    "Surprise": "#F08BC0",
    # Retain legacy categories for older saved journal entries.
    "Disgust": "#7FA650",
    "Neutral": "#9AA7C7",
    "Calm": "#2E9E5B",
    "Mixed / unclear": "#C3CBE0",
}


EMOTION_ICONS = {
    "Joy": "😊",
    "Sadness": "😢",
    "Love": "❤️",
    "Anger": "😠",
    "Fear": "😨",
    "Surprise": "😲",
    # Retain legacy categories for older saved journal entries.
    "Disgust": "🤢",
    "Neutral": "😐",
    "Calm": "😌",
    "Mixed / unclear": "🤔",
}


FREQUENCY_OPTIONS = [
    "Not set",
    "Daily",
    "A few times a week",
    "Weekly",
    "Occasionally",
]


TIME_OPTIONS = [
    "Not set",
    "Morning",
    "Afternoon",
    "Evening",
    "Night",
    "No preference",
]


st.set_page_config(
    page_title="MoodMentor",
    page_icon="💙",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------- Login & Role state ----------
def is_logged_in():
    return bool(st.session_state.get("token"))


def is_admin():
    return is_logged_in() and st.session_state.get("user", {}).get("role") == "admin"


def log_out():
    st.session_state.pop("token", None)
    st.session_state.pop("user", None)
    st.session_state.pop("admin_view_mode", None)


def go_to(page):
    """Ask the app to switch page on the next run."""
    st.session_state["goto"] = page


def logout_click():
    log_out()
    go_to("Home")


inject_css(hide_sidebar=not is_logged_in())

# Display celebratory popup if recommendation was accepted (active for ~3.6s)
toast_time = st.session_state.get("show_acceptance_toast")
if toast_time:
    if time.time() - toast_time <= 4.0:
        celebration_popup()
    else:
        st.session_state.pop("show_acceptance_toast", None)


# ---------- API helpers ----------
def auth_headers():
    token = st.session_state.get("token", "")
    return {"Authorization": f"Bearer {token}"}


def api_register(username, email, password):
    return requests.post(
        f"{API_URL}/register",
        json={
            "username": username,
            "email": email,
            "password": password,
        },
        timeout=TIMEOUT,
    )


def api_login(username, password):
    return requests.post(
        f"{API_URL}/login",
        json={
            "username": username,
            "password": password,
        },
        timeout=TIMEOUT,
    )


def api_analyze_text(text):
    return requests.post(
        f"{API_URL}/my/analyze",
        json={"text": text},
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_analyze_file(uploaded, column):
    files = {
        "file": (
            uploaded.name,
            uploaded.getvalue(),
            "application/octet-stream",
        )
    }
    data = {"column": column} if column else {}
    return requests.post(
        f"{API_URL}/my/analyze-file",
        files=files,
        data=data,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_history(limit=50, offset=0, search=None, emotion=None, sentiment=None, start_date=None, end_date=None):
    params = {"limit": limit, "offset": offset}
    if search:
        params["search"] = search
    if emotion and emotion != "All":
        params["emotion"] = emotion
    if sentiment and sentiment != "All":
        params["sentiment"] = sentiment
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    return requests.get(
        f"{API_URL}/my/history",
        params=params,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_overview():
    return requests.get(
        f"{API_URL}/my/overview",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_me():
    return requests.get(
        f"{API_URL}/me",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_update_profile(payload):
    return requests.put(
        f"{API_URL}/me/profile",
        json=payload,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_submit_feedback(
    emotion,
    recommendation,
    feedback,
    recommendation_id=None,
    report_id=None,
    rejection_reason=None,
    rejection_comment=None,
):
    payload = {
        "emotion": emotion,
        "recommendation": recommendation,
        "feedback": feedback,
    }
    if recommendation_id is not None:
        payload["recommendation_id"] = recommendation_id
    if report_id is not None:
        payload["report_id"] = report_id
    if rejection_reason is not None:
        payload["rejection_reason"] = rejection_reason
    if rejection_comment is not None:
        payload["rejection_comment"] = rejection_comment

    return requests.post(
        f"{API_URL}/my/feedback",
        json=payload,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


# --- User Dashboard Endpoints ---
def api_user_emotion_summary():
    return requests.get(
        f"{API_URL}/my/dashboard/emotion-summary",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_user_emotion_distribution():
    return requests.get(
        f"{API_URL}/my/dashboard/emotion-distribution",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_user_trends(timeframe="weekly"):
    return requests.get(
        f"{API_URL}/my/dashboard/trends?timeframe={timeframe}",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_user_journal_history(limit=50, offset=0, search=None, emotion=None, sentiment=None, start_date=None, end_date=None):
    params = {"limit": limit, "offset": offset}
    if search:
        params["search"] = search
    if emotion and emotion != "All":
        params["emotion"] = emotion
    if sentiment and sentiment != "All":
        params["sentiment"] = sentiment
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    return requests.get(
        f"{API_URL}/my/dashboard/journal-history",
        params=params,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_user_recommendations(limit=50, offset=0, search=None, emotion=None, status=None, start_date=None, end_date=None):
    params = {"limit": limit, "offset": offset}
    if search:
        params["search"] = search
    if emotion and emotion != "All":
        params["emotion"] = emotion
    if status and status != "All":
        params["status"] = status.lower()
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    return requests.get(
        f"{API_URL}/my/dashboard/recommendations",
        params=params,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_export_report_pdf(report):
    return requests.post(
        f"{API_URL}/my/export/report-pdf",
        json=report,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_export_history_pdf(search=None, emotion=None, sentiment=None, start_date=None, end_date=None):
    params = {}
    if search:
        params["search"] = search
    if emotion and emotion != "All":
        params["emotion"] = emotion
    if sentiment and sentiment != "All":
        params["sentiment"] = sentiment
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    return requests.get(
        f"{API_URL}/my/export/history-pdf",
        params=params,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_user_feedback_summary():
    return requests.get(
        f"{API_URL}/my/dashboard/feedback-summary",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


# --- Admin Dashboard Endpoints ---
def api_admin_user_stats(active_days=30):
    return requests.get(
        f"{API_URL}/admin/stats/users?active_days={active_days}",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_analysis_stats():
    return requests.get(
        f"{API_URL}/admin/stats/analyses",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_recommendation_analytics():
    return requests.get(
        f"{API_URL}/admin/stats/recommendations",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_performance():
    return requests.get(
        f"{API_URL}/admin/performance",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_users(search=None, status=None, start_date=None, end_date=None, limit=100, offset=0):
    url = f"{API_URL}/admin/users?limit={limit}&offset={offset}"
    if search:
        url += f"&search={requests.utils.quote(search)}"
    if status and status != "All":
        url += f"&status={status.lower()}"
    if start_date:
        url += f"&start_date={start_date}"
    if end_date:
        url += f"&end_date={end_date}"
    return requests.get(
        url,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_user_activity(user_id):
    return requests.get(
        f"{API_URL}/admin/users/{user_id}/activity",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_update_user_status(user_id, status_val):
    return requests.patch(
        f"{API_URL}/admin/users/{user_id}/status",
        json={"account_status": status_val},
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_audit_logs(search=None, action=None, user_id=None, limit=50, offset=0):
    url = f"{API_URL}/admin/audit-logs?limit={limit}&offset={offset}"
    if search:
        url += f"&search={requests.utils.quote(search)}"
    if action and action != "All":
        url += f"&action={action}"
    if user_id:
        url += f"&user_id={user_id}"
    return requests.get(
        url,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_overview_trends():
    return requests.get(
        f"{API_URL}/admin/analytics/overview-trends",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_emotion_analytics(start_date=None, end_date=None, timeframe="weekly"):
    url = f"{API_URL}/admin/analytics/emotions?timeframe={timeframe}"
    if start_date:
        url += f"&start_date={start_date}"
    if end_date:
        url += f"&end_date={end_date}"
    return requests.get(
        url,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_recommendation_analytics_data(start_date=None, end_date=None, status=None, search=None):
    params = {}
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    if status and status != "All":
        params["status"] = status.lower()
    if search:
        params["search"] = search
    return requests.get(
        f"{API_URL}/admin/analytics/recommendations",
        params=params,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_feedback_analytics_data(start_date=None, end_date=None, rejection_reason=None):
    params = {}
    if start_date:
        params["start_date"] = start_date
    if end_date:
        params["end_date"] = end_date
    if rejection_reason and rejection_reason != "All":
        params["rejection_reason"] = rejection_reason
    return requests.get(
        f"{API_URL}/admin/analytics/feedback",
        params=params,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_export_report_pdf():
    return requests.get(
        f"{API_URL}/admin/export/report-pdf",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_safety_analytics_data(start_date=None, end_date=None):
    url = f"{API_URL}/admin/analytics/safety"
    params = []
    if start_date:
        params.append(f"start_date={start_date}")
    if end_date:
        params.append(f"end_date={end_date}")
    if params:
        url += "?" + "&".join(params)
    return requests.get(
        url,
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_system_config():
    return requests.get(
        f"{API_URL}/admin/system/config",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def api_admin_system_reports():
    return requests.get(
        f"{API_URL}/admin/reports",
        headers=auth_headers(),
        timeout=TIMEOUT,
    )


def call_api(func, *args, **kwargs):
    """Call the backend; show a friendly error and return None on failure."""
    try:
        response = func(*args, **kwargs)
    except requests.exceptions.ConnectionError:
        st.error(
            "Cannot reach the MoodMentor API. Start the backend with: "
            "python -m uvicorn backend.main:app --reload"
        )
        return None
    except requests.exceptions.Timeout:
        st.error("The request timed out. Please try again.")
        return None

    if response.status_code in (200, 201):
        return response.json()

    try:
        detail = response.json().get(
            "detail",
            "Something went wrong.",
        )
    except ValueError:
        detail = "Something went wrong."

    if not isinstance(detail, str):
        detail = "Invalid request. Please check your input."

    # A 401 on a logged-in call means the token expired.
    if response.status_code == 401 and is_logged_in():
        log_out()
        go_to("Login")
        st.session_state["flash"] = "Your session expired. Please log in again."
        st.rerun()

    st.error(detail)
    return None


def call_api_bytes(func, *args, **kwargs) -> bytes | None:
    """Call backend endpoint returning binary data (e.g., PDF export)."""
    try:
        response = func(*args, **kwargs)
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        return None
    if response.status_code in (200, 201):
        return response.content
    return None


# ---------- Display helpers ----------
def show_scores(sentiment):
    with st.container(border=True):
        eyebrow("Your sentiment snapshot")
        st.markdown(
            f'<div class="big-label {sentiment["label"]}">'
            f'{sentiment["label"]}</div>',
            unsafe_allow_html=True,
        )
        st.caption(f"Compound score {sentiment['compound']:+.3f}")
        score_bar(sentiment["compound"])
        st.write("")
        c1, c2, c3 = st.columns(3)
        c1.metric(
            "Positive",
            f"{sentiment['positive']:.3f}",
        )
        c2.metric(
            "Neutral",
            f"{sentiment['neutral']:.3f}",
        )
        c3.metric(
            "Negative",
            f"{sentiment['negative']:.3f}",
        )


def show_emotion(emotion):
    with st.container(border=True):
        eyebrow("Detected emotion")
        icon = EMOTION_ICONS.get(
            emotion["label"],
            "🤔",
        )
        st.markdown(
            f'<div class="big-label Neutral">' f'{icon} {emotion["label"]}</div>',
            unsafe_allow_html=True,
        )

        if emotion.get("engine") == "transformer":
            st.markdown("**Emotion confidence levels**")
            for name, probability in emotion.get("top", [])[:5]:
                percentage = max(
                    0.0,
                    min(float(probability), 1.0),
                )
                col1, col2 = st.columns([5, 1])
                with col1:
                    st.markdown(f"**{name.capitalize()}**")
                    st.progress(percentage)
                with col2:
                    st.markdown(f"**{percentage:.1%}**")

            st.caption(f"Keyword baseline said: {emotion.get('baseline', '-')}")
            st.caption(
                "DistilBERT fine-tuned on the DAIR-AI Emotion dataset. "
                "Scores represent model confidence estimates and uncertain inferences, not certainty."
            )
        else:
            words = [
                word
                for word_list in emotion.get("matched", {}).values()
                for word in word_list
            ]
            if words:
                st.caption("Based on: " + ", ".join(words))
            else:
                st.caption("No clear emotion words found.")
            st.caption("A keyword estimate checked against VADER. Not a diagnosis.")


REJECTION_REASONS = [
    "Not relevant to my situation",
    "Not useful",
    "Already tried this",
    "Difficult to follow",
    "Not comfortable with this suggestion",
    "Other",
]


def render_recommendation_card(
    rec_key: str,
    recommendation_text: str,
    emotion: str,
    rec_id: int | None = None,
    report_id: int | None = None,
    initial_status: str | None = None,
    initial_reason: str | None = None,
    display_index: int | None = None,
    created_date: str | None = None,
):
    """Renders a single wellness recommendation card with interactive feedback."""
    status_key = f"status_{rec_key}"
    reason_key = f"reason_{rec_key}"
    form_key = f"show_form_{rec_key}"

    if status_key not in st.session_state and initial_status:
        st.session_state[status_key] = initial_status
    if reason_key not in st.session_state and initial_reason:
        st.session_state[reason_key] = initial_reason

    current_status = st.session_state.get(status_key)
    current_reason = st.session_state.get(reason_key)

    with st.container(border=True):
        header = f"**{display_index}. {recommendation_text}**" if display_index else f"**{recommendation_text}**"
        st.markdown(header)
        if created_date:
            st.caption(f"Emotion: {emotion.capitalize()} · Date: {created_date[:10]}")

        # Status badge if already responded
        if current_status == "accepted":
            st.success("✅ Accepted — Feedback recorded in database.")
        elif current_status == "rejected":
            reason_info = f": {current_reason}" if current_reason else ""
            st.info(f"❌ Rejected{reason_info} — Feedback recorded in database.")

        # Rejection feedback form
        if st.session_state.get(form_key):
            with st.container(border=True):
                st.markdown("##### Why didn't this recommendation work for you?")
                selected_reason = st.selectbox(
                    "Select a reason:",
                    REJECTION_REASONS,
                    key=f"sel_{rec_key}",
                )

                comment_label = (
                    "Additional comments (optional):"
                    if selected_reason != "Other"
                    else "Please explain your reason (optional):"
                )
                comment_holder = (
                    "Tell us what could work better for you..."
                    if selected_reason != "Other"
                    else "Explain why this recommendation didn't work..."
                )
                user_comment = st.text_area(
                    comment_label,
                    placeholder=comment_holder,
                    key=f"comm_{rec_key}",
                    height=75,
                )

                sub_col, can_col = st.columns([1, 1])
                with sub_col:
                    if st.button("Submit Feedback", type="primary", key=f"sub_btn_{rec_key}", use_container_width=True):
                        res = call_api(
                            api_submit_feedback,
                            emotion,
                            recommendation_text,
                            "rejected",
                            recommendation_id=rec_id,
                            report_id=report_id,
                            rejection_reason=selected_reason,
                            rejection_comment=user_comment,
                        )
                        if res:
                            st.session_state[form_key] = False
                            st.session_state[status_key] = "rejected"
                            st.session_state[reason_key] = selected_reason
                            st.session_state["show_acceptance_toast"] = None
                            st.rerun()

                with can_col:
                    if st.button("Cancel", key=f"can_btn_{rec_key}", use_container_width=True):
                        st.session_state[form_key] = False
                        st.rerun()
        else:
            # Action buttons
            col1, col2 = st.columns(2)
            with col1:
                if st.button(
                    "👍 Accept",
                    key=f"acc_btn_{rec_key}",
                    use_container_width=True,
                ):
                    res = call_api(
                        api_submit_feedback,
                        emotion,
                        recommendation_text,
                        "accepted",
                        recommendation_id=rec_id,
                        report_id=report_id,
                    )
                    if res:
                        st.session_state[status_key] = "accepted"
                        st.session_state[form_key] = False
                        # Trigger celebratory popup for 3-4 seconds
                        st.session_state["show_acceptance_toast"] = time.time()
                        st.rerun()

            with col2:
                if st.button(
                    "👎 Reject",
                    key=f"rej_btn_{rec_key}",
                    use_container_width=True,
                ):
                    st.session_state[form_key] = True
                    st.rerun()


def show_recommendations(report):
    recommendations = report.get("recommendations", [])
    persisted_recs = report.get("persisted_recommendations", [])
    report_id = report.get("saved_id") or report.get("report_id")

    if not recommendations:
        return

    emotion = report.get("emotion", {}).get(
        "label", "Mixed / unclear"
    )

    st.markdown("### 💡 Wellness Recommendations")
    st.caption(
        "Curated, non-clinical activities you can try based on your emotional profile."
    )

    for i, recommendation in enumerate(recommendations):
        rec_id = None
        if i < len(persisted_recs):
            rec_id = persisted_recs[i].get("id")

        rec_key = f"rec_{report_id}_{rec_id or i}"
        render_recommendation_card(
            rec_key=rec_key,
            recommendation_text=recommendation,
            emotion=emotion,
            rec_id=rec_id,
            report_id=report_id,
            display_index=i + 1,
        )


def donut(counts, colors):
    df = pd.DataFrame(
        [{"label": key, "count": value} for key, value in counts.items() if value > 0]
    )
    if df.empty:
        st.caption("No data to display in chart.")
        return

    st.vega_lite_chart(
        df,
        {
            "mark": {
                "type": "arc",
                "innerRadius": 60,
            },
            "encoding": {
                "theta": {
                    "field": "count",
                    "type": "quantitative",
                },
                "color": {
                    "field": "label",
                    "type": "nominal",
                    "scale": {
                        "domain": list(colors),
                        "range": list(colors.values()),
                    },
                    "legend": {
                        "title": None,
                        "orient": "bottom",
                    },
                },
            },
            "height": 260,
        },
        use_container_width=True,
    )


def show_text_report(report):
    # Responsible AI crisis escalation notice
    if report.get("crisis_escalation"):
        st.error(f"🚨 **Support Helpline Notice:** {report['crisis_escalation']}")

    st.success(report["summary"])

    st.caption(
        f"{report['word_count']} words · "
        f"{report['char_count']} characters · "
        f"generated {report['generated_at']}"
    )

    if report.get("disclaimer"):
        st.caption(f"ℹ️ {report['disclaimer']}")

    if report.get("emotion"):
        show_emotion(report["emotion"])

    show_scores(report["sentiment"])

    show_recommendations(report)

    with st.expander("Preprocessing steps (demonstration)"):
        st.caption(
            "VADER analyzed the ORIGINAL text, so negation like 'not happy' "
            "is kept. These steps are shown separately."
        )
        pre = report["preprocessing"]
        st.markdown("**Cleaned text**")
        st.code(pre["cleaned_text"] or "(empty)")
        st.markdown("**Tokens**")
        st.write(pre["tokens"])
        st.markdown("**Tokens without stop-words**")
        st.write(pre["tokens_no_stopwords"])
        st.markdown("**Lemmas**")
        st.write(pre["lemmas"])

    dl_c1, dl_c2 = st.columns(2)
    with dl_c1:
        st.download_button(
            "📥 Download Report (JSON)",
            data=json.dumps(report, indent=2),
            file_name="moodmentor_report.json",
            mime="application/json",
            use_container_width=True,
        )
    with dl_c2:
        pdf_bytes = call_api_bytes(api_export_report_pdf, report) if is_logged_in() else None
        if pdf_bytes:
            st.download_button(
                "📄 Download Report (PDF)",
                data=pdf_bytes,
                file_name="moodmentor_analysis_report.pdf",
                mime="application/pdf",
                use_container_width=True,
            )


def show_csv_report(data):
    overall = data["overall"]

    st.success(
        f"Analyzed {data['rows_analyzed']} rows from column "
        f"'{data['column_used']}'. Overall: {overall['label']} "
        f"(average compound {overall['average_compound']:+.3f})."
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Positive rows",
        overall["counts"]["Positive"],
    )
    c2.metric(
        "Neutral rows",
        overall["counts"]["Neutral"],
    )
    c3.metric(
        "Negative rows",
        overall["counts"]["Negative"],
    )
    c4.metric(
        "Skipped rows",
        data["rows_skipped"],
    )

    st.markdown("**Score for every row**")

    table = pd.DataFrame(data["results"])[
        [
            "row",
            "text",
            "emotion",
            "label",
            "compound",
            "positive",
            "negative",
            "neutral",
        ]
    ]

    st.dataframe(
        table,
        hide_index=True,
        use_container_width=True,
    )

    if data["skipped"]:
        with st.expander(f"Skipped rows ({len(data['skipped'])})"):
            st.dataframe(
                pd.DataFrame(data["skipped"]),
                hide_index=True,
            )

    st.download_button(
        "Download report (JSON)",
        data=json.dumps(data, indent=2),
        file_name="moodmentor_csv_report.json",
        mime="application/json",
    )


# ---------- Public pages ----------
def topbar():
    c1, c2, c3 = st.columns([6, 1.2, 1.4])
    c1.markdown(
        logo_html(),
        unsafe_allow_html=True,
    )
    c2.button(
        "Log in",
        key="top_login",
        on_click=go_to,
        args=("Login",),
        use_container_width=True,
    )
    c3.button(
        "Register",
        key="top_register",
        type="primary",
        on_click=go_to,
        args=("Register",),
        use_container_width=True,
    )


def page_home():
    st.markdown(
        '<div class="headline"><h1>How are you really feeling?</h1>'
        "<p>Write it down. MoodMentor shows you the tone of your words.</p></div>",
        unsafe_allow_html=True,
    )
    landing_grids()
    st.markdown(
        '<div class="footnote">For reflection and general wellness only. '
        "Not a clinical or diagnostic tool.</div>",
        unsafe_allow_html=True,
    )


def page_login():
    left, right = st.columns(2, gap="large")

    with left:
        st.write("")
        eyebrow("Welcome back")
        st.markdown(
            '<div class="page-title">Sign in to your space</div>',
            unsafe_allow_html=True,
        )
        st.caption("Your entries and insights are waiting.")

        flash = st.session_state.pop("flash", None)
        if flash:
            st.info(flash)

        with st.form("login_form"):
            username = st.text_input("Username or email")
            password = st.text_input(
                "Password",
                type="password",
            )
            submitted = st.form_submit_button(
                "Sign in →",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            data = call_api(
                api_login,
                username,
                password,
            )
            if data:
                st.session_state["token"] = data["access_token"]
                st.session_state["user"] = data["user"]
                # Route based on role
                if data["user"].get("role") == "admin":
                    go_to("Admin Overview")
                else:
                    go_to("User Dashboard")
                st.rerun()

        st.button(
            "New to MoodMentor? Create account",
            key="login_to_register",
            on_click=go_to,
            args=("Register",),
        )

    with right:
        auth_panel()


def page_register():
    left, right = st.columns(2, gap="large")

    with left:
        st.write("")
        eyebrow("Join MoodMentor")
        st.markdown(
            '<div class="page-title">Create your account</div>',
            unsafe_allow_html=True,
        )
        st.caption("It takes less than a minute.")

        with st.form("register_form"):
            username = st.text_input(
                "Username",
                help="3-30 letters, numbers or underscore",
            )
            email = st.text_input("Email address")
            password = st.text_input(
                "Password",
                type="password",
                help="At least 8 characters",
            )
            confirm = st.text_input(
                "Confirm password",
                type="password",
            )
            submitted = st.form_submit_button(
                "Create account →",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            if password != confirm:
                st.error("Passwords do not match.")
            elif call_api(
                api_register,
                username,
                email,
                password,
            ):
                st.session_state["flash"] = "Account created. Please sign in."
                go_to("Login")
                st.rerun()

        st.button(
            "Already have an account? Sign in",
            key="register_to_login",
            on_click=go_to,
            args=("Login",),
        )

    with right:
        auth_panel()


# ====================================================================
# ------------------------- USER DASHBOARD ---------------------------
# ====================================================================

def page_user_dashboard():
    user = st.session_state["user"]
    username = user["username"]

    page_header(
        "User Dashboard",
        f"Welcome back, {username} 👋",
        "Your personal wellness space: emotional patterns, journal history, and recommendations.",
    )

    # 1. Fetch live PostgreSQL data via backend APIs
    overview_data = call_api(api_overview)
    summary_data = call_api(api_user_emotion_summary)
    distribution_data = call_api(api_user_emotion_distribution)
    feedback_data = call_api(api_user_feedback_summary)

    if overview_data is None:
        return

    total_entries = overview_data.get("total", 0)

    # Empty state handling
    if total_entries == 0:
        st.info("👋 You don't have any journal entries yet. Complete your first check-in to unlock your dashboard!")
        st.button(
            "✍️ Write your first check-in",
            type="primary",
            on_click=go_to,
            args=("Analyze text",),
        )
        return

    # Top KPI row
    top_emotion = summary_data.get("top_emotion") if summary_data else None
    top_icon = EMOTION_ICONS.get(top_emotion, "✨") if top_emotion else "—"
    avg_compound = overview_data.get("average_compound")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Journal Entries", total_entries)
    c2.metric("Primary Emotion", f"{top_icon} {top_emotion or '—'}")
    c3.metric("Average Sentiment", "—" if avg_compound is None else f"{avg_compound:+.2f}")
    acc_pct = feedback_data.get("acceptance_percentage", 0.0) if feedback_data else 0.0
    c4.metric("Recommendation Acceptance", f"{acc_pct:.1f}%")

    st.write("")

    # --- Emotion Overview & Emotion Distribution ---
    st.subheader("Emotional Profile & Distribution")
    col_a, col_b = st.columns([1, 1], gap="large")

    with col_a:
        with st.container(border=True):
            eyebrow("Emotion Overview")
            st.markdown("#### Most Frequently Predicted Emotions")
            st.caption("Based on all analyzed journal entries in your space.")

            if summary_data and summary_data.get("emotion_frequencies"):
                freqs = summary_data["emotion_frequencies"]
                for emo, count in freqs.items():
                    icon = EMOTION_ICONS.get(emo, "✨")
                    pct = (count / total_entries) * 100.0 if total_entries > 0 else 0
                    c_emo1, c_emo2 = st.columns([4, 1])
                    with c_emo1:
                        st.markdown(f"**{icon} {emo}** ({count} times)")
                        st.progress(min(pct / 100.0, 1.0))
                    with c_emo2:
                        st.markdown(f"**{pct:.1f}%**")
            else:
                st.info("No emotion frequencies recorded yet.")

    with col_b:
        with st.container(border=True):
            eyebrow("Emotion Distribution")
            st.markdown("#### Percentage Distribution")
            st.caption("Visual representation of your emotional mix.")

            tab_dist_emo, tab_dist_sent = st.tabs(["Emotions Mix", "Sentiment Mix"])
            with tab_dist_emo:
                if distribution_data and distribution_data.get("distribution"):
                    dist_map = {k: v["count"] for k, v in distribution_data["distribution"].items()}
                    donut(dist_map, EMOTION_COLORS)
                else:
                    st.caption("No emotion distribution data.")

            with tab_dist_sent:
                counts = overview_data.get("counts", {})
                donut(counts, MIX_COLORS)

    st.divider()

    # --- Emotional Trends ---
    st.subheader("Emotional Trends")
    st.caption("Track how your emotional state evolves across weeks or months.")

    trend_filter_col, _ = st.columns([2, 4])
    with trend_filter_col:
        timeframe = st.radio(
            "Select trend timeframe:",
            ["Weekly", "Monthly"],
            horizontal=True,
            key="user_trend_tf",
        ).lower()

    trends_data = call_api(api_user_trends, timeframe)
    if trends_data:
        trend_df = pd.DataFrame(trends_data)
        if not trend_df.empty:
            chart_col, data_col = st.columns([3, 2], gap="large")
            with chart_col:
                with st.container(border=True):
                    st.markdown(f"**Average Sentiment Score ({timeframe.capitalize()})**")
                    st.caption("Compound score progression (-1.0 to +1.0)")
                    line_df = trend_df.set_index("period")[["average_compound"]]
                    st.line_chart(line_df, height=280)

            with data_col:
                with st.container(border=True):
                    st.markdown("**Period Breakdown**")
                    for t in trends_data[-5:]:  # show latest 5
                        dom_icon = EMOTION_ICONS.get(t["dominant_emotion"], "✨")
                        st.markdown(f"**{t['period']}** — {t['total_entries']} entries")
                        st.caption(f"Dominant: {dom_icon} {t['dominant_emotion']} | Sentiment: {t['average_compound']:+.2f}")
        else:
            st.info("Not enough data to construct trend series yet.")
    else:
        st.info("Trend data unavailable.")

    st.divider()

    # --- Journal History ---
    st.subheader("Journal History")
    st.caption("Search, filter, inspect, and export your recent journal entries and emotional assessments.")

    jf1, jf2, jf3, jf4, jf5 = st.columns([2, 1, 1, 1, 1])
    dash_j_search = jf1.text_input("🔍 Search journal text", "", placeholder="Search keywords...", key="dash_j_search")
    dash_j_emo = jf2.selectbox("Emotion", ["All", "Joy", "Sadness", "Love", "Anger", "Fear", "Surprise"], key="dash_j_emo")
    dash_j_sent = jf3.selectbox("Sentiment", ["All", "Positive", "Neutral", "Negative"], key="dash_j_sent")
    dash_j_start = jf4.date_input("From", value=None, key="dash_j_start")
    dash_j_end = jf5.date_input("To", value=None, key="dash_j_end")

    dash_j_page_key = "dash_j_page"
    if dash_j_page_key not in st.session_state:
        st.session_state[dash_j_page_key] = 0
    j_page_size = 10
    j_offset = st.session_state[dash_j_page_key] * j_page_size

    journal_entries = call_api(
        api_user_journal_history,
        limit=j_page_size,
        offset=j_offset,
        search=dash_j_search.strip() or None,
        emotion=dash_j_emo,
        sentiment=dash_j_sent,
        start_date=dash_j_start.isoformat() if dash_j_start else None,
        end_date=dash_j_end.isoformat() if dash_j_end else None,
    )
    if journal_entries:
        j_df = pd.DataFrame(journal_entries)
        display_df = j_df[["created_at", "source", "text", "emotion", "label", "compound"]].copy()
        display_df.rename(columns={
            "created_at": "Date",
            "source": "Source",
            "text": "Journal Text",
            "emotion": "Emotion",
            "label": "Sentiment",
            "compound": "Compound",
        }, inplace=True)
        st.dataframe(display_df, hide_index=True, use_container_width=True)

        # Pagination controls
        jp1, jp2, jp3 = st.columns([1, 2, 1])
        if jp1.button("⬅️ Previous", key="dash_j_prev", disabled=st.session_state[dash_j_page_key] == 0):
            st.session_state[dash_j_page_key] -= 1
            st.rerun()
        jp2.caption(f"Page {st.session_state[dash_j_page_key] + 1} · Showing {len(journal_entries)} entries")
        if jp3.button("Next ➡️", key="dash_j_next", disabled=len(journal_entries) < j_page_size):
            st.session_state[dash_j_page_key] += 1
            st.rerun()
    else:
        st.info("No journal history entries found for the selected filters.")
        if st.session_state[dash_j_page_key] > 0:
            if st.button("Back to Page 1", key="dash_j_reset"):
                st.session_state[dash_j_page_key] = 0
                st.rerun()

    st.divider()

    # --- Recommendations & Feedback ---
    st.subheader("Recommendations & Feedback")
    rec_col, fb_col = st.columns([3, 2], gap="large")

    with rec_col:
        st.markdown("#### 💡 Recommendation History")
        st.caption("Previously generated wellness recommendations with filters and interactive feedback.")
        rf1, rf2, rf3 = st.columns([2, 1, 1])
        dash_r_search = rf1.text_input("🔍 Search activity", "", placeholder="Keyword...", key="dash_r_search")
        dash_r_emo = rf2.selectbox("Emotion", ["All", "Joy", "Sadness", "Love", "Anger", "Fear", "Surprise"], key="dash_r_emo")
        dash_r_status = rf3.selectbox("Status", ["All", "Accepted", "Rejected", "Pending"], key="dash_r_status")

        recs = call_api(
            api_user_recommendations,
            limit=10,
            search=dash_r_search.strip() or None,
            emotion=dash_r_emo,
            status=dash_r_status,
        )

        if recs:
            for rec in recs:
                rec_id = rec["id"]
                emo_tag = rec.get("associated_emotion", "general")
                render_recommendation_card(
                    rec_key=f"dash_rec_{rec_id}",
                    recommendation_text=rec["recommendation_text"],
                    emotion=emo_tag,
                    rec_id=rec_id,
                    report_id=rec.get("report_id"),
                    initial_status=rec.get("feedback_status"),
                    initial_reason=rec.get("rejection_reason"),
                    created_date=rec.get("created_at"),
                )
        else:
            st.info("No recommendations found matching these filters. Analyze a journal entry to get tailored recommendations!")

    with fb_col:
        st.markdown("#### 📊 Feedback Summary")
        st.caption("Summary of your accepted and rejected recommendations.")
        with st.container(border=True):
            if feedback_data:
                total_fb = feedback_data.get("total_feedback", 0)
                accepted_fb = feedback_data.get("accepted", 0)
                rejected_fb = feedback_data.get("rejected", 0)
                acceptance_pct = feedback_data.get("acceptance_percentage", 0.0)

                st.metric("Total Feedback Given", total_fb)
                fbc1, fbc2 = st.columns(2)
                fbc1.metric("Accepted", accepted_fb)
                fbc2.metric("Rejected", rejected_fb)

                st.write("")
                st.markdown(f"**Acceptance Rate: {acceptance_pct:.1f}%**")
                st.progress(min(acceptance_pct / 100.0, 1.0))

                if total_fb > 0:
                    fb_chart_df = pd.DataFrame([
                        {"label": "Accepted", "count": accepted_fb},
                        {"label": "Rejected", "count": rejected_fb},
                    ])
                    st.vega_lite_chart(
                        fb_chart_df,
                        {
                            "mark": {"type": "arc", "innerRadius": 45},
                            "encoding": {
                                "theta": {"field": "count", "type": "quantitative"},
                                "color": {
                                    "field": "label",
                                    "type": "nominal",
                                    "scale": {"domain": ["Accepted", "Rejected"], "range": ["#2E9E5B", "#E5675B"]},
                                },
                            },
                            "height": 200,
                        },
                        use_container_width=True,
                    )
            else:
                st.info("No feedback recorded yet.")

    st.divider()

    # --- Export Personal Reports (CSV & PDF) ---
    st.subheader("Export Your Personal Reports")
    st.caption("Download only your own personal mood records in CSV or formatted PDF.")
    exp_c1, exp_c2, exp_c3, exp_c4 = st.columns(4)

    all_my_history = call_api(
        api_user_journal_history,
        limit=200,
        search=dash_j_search.strip() or None,
        emotion=dash_j_emo,
        sentiment=dash_j_sent,
        start_date=dash_j_start.isoformat() if dash_j_start else None,
        end_date=dash_j_end.isoformat() if dash_j_end else None,
    ) or []
    all_my_recs = call_api(api_user_recommendations, limit=200) or []

    with exp_c1:
        if all_my_history:
            csv_hist = pd.DataFrame(all_my_history).to_csv(index=False).encode("utf-8")
            st.download_button(
                "📥 Analysis History (CSV)",
                data=csv_hist,
                file_name="moodmentor_analysis_history.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.caption("No history to export.")

    with exp_c2:
        if distribution_data and distribution_data.get("distribution"):
            emo_rows = [
                {"emotion": k, "count": v["count"], "percentage": v["percentage"]}
                for k, v in distribution_data["distribution"].items()
            ]
            csv_emo = pd.DataFrame(emo_rows).to_csv(index=False).encode("utf-8")
            st.download_button(
                "📥 Emotion Results (CSV)",
                data=csv_emo,
                file_name="moodmentor_emotion_results.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.caption("No emotion stats.")

    with exp_c3:
        if all_my_recs:
            csv_recs = pd.DataFrame(all_my_recs).to_csv(index=False).encode("utf-8")
            st.download_button(
                "📥 Recommendations & Feedback (CSV)",
                data=csv_recs,
                file_name="moodmentor_recommendations_feedback.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.caption("No recommendations.")

    with exp_c4:
        personal_pdf = call_api_bytes(
            api_export_history_pdf,
            search=dash_j_search.strip() or None,
            emotion=dash_j_emo,
            sentiment=dash_j_sent,
            start_date=dash_j_start.isoformat() if dash_j_start else None,
            end_date=dash_j_end.isoformat() if dash_j_end else None,
        )
        if personal_pdf:
            st.download_button(
                "📄 Personal Report (PDF)",
                data=personal_pdf,
                file_name="moodmentor_personal_report.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        else:
            st.caption("PDF export unavailable.")


# ====================================================================
# -------------------- ADMIN DASHBOARD (10 PAGES) --------------------
# ====================================================================

def page_admin_overview():
    """Admin Dashboard Page 1: Overview with key KPI metrics and visual charts."""
    user = st.session_state["user"]
    username = user["username"]

    page_header(
        "Admin Overview",
        f"Platform Health & Metric Overview — {username}",
        "Real-time key performance indicators, user activity, and emotion distributions.",
    )

    _, win_col = st.columns([3, 1])
    active_window = win_col.selectbox(
        "Active user window (days)",
        [7, 30, 90, 365],
        index=1,
        key="admin_active_days",
    )

    # Fetch live data
    user_stats = call_api(api_admin_user_stats, active_days=active_window)
    analysis_stats = call_api(api_admin_analysis_stats)
    rec_analytics = call_api(api_admin_recommendation_analytics)
    trends = call_api(api_admin_overview_trends)

    # Top Metric Cards (8 key metrics from database)
    st.subheader("Key Platform Metrics")
    c1, c2, c3, c4 = st.columns(4)
    tot_users = user_stats.get("total_registered_users", 0) if user_stats else 0
    act_users = user_stats.get("active_users", 0) if user_stats else 0
    inact_users = user_stats.get("inactive_users", 0) if user_stats else 0
    tot_analyses = analysis_stats.get("total_analyses", 0) if analysis_stats else 0

    c1.metric("Total Registered Users", tot_users)
    c2.metric(f"Active Users ({active_window}d)", act_users, help=f"Logged in or active within last {active_window} days")
    c3.metric("Inactive Users", inact_users)
    c4.metric("Total Text Analyses", tot_analyses)

    st.write("")
    c5, c6, c7, c8 = st.columns(4)
    tot_recs = analysis_stats.get("total_recommendations", 0) if analysis_stats else 0
    recs_accepted = rec_analytics.get("accepted", 0) if rec_analytics else 0
    recs_rejected = rec_analytics.get("rejected", 0) if rec_analytics else 0
    tot_fb = rec_analytics.get("total_feedback", 0) if rec_analytics else 0
    acc_rate = (recs_accepted / tot_fb * 100.0) if tot_fb > 0 else 0.0

    c5.metric("Total Recommendations", tot_recs)
    c6.metric("Recommendations Accepted", recs_accepted)
    c7.metric("Recommendations Rejected", recs_rejected)
    c8.metric("Recommendation Acceptance Rate", f"{acc_rate:.1f}%", help="Calculated as (Accepted / Total Feedback) × 100")

    st.divider()

    # Visual Charts
    st.subheader("Platform Trends & Visual Distributions")
    chart_col1, chart_col2 = st.columns(2, gap="large")

    with chart_col1:
        with st.container(border=True):
            eyebrow("Growth Dynamics")
            st.markdown("#### User Registration Trends")
            if trends and trends.get("registration_trends"):
                reg_df = pd.DataFrame(trends["registration_trends"])
                reg_df.set_index("date", inplace=True)
                st.line_chart(reg_df["cumulative_users"], use_container_width=True)
            else:
                st.caption("No registration trend data recorded yet.")

    with chart_col2:
        with st.container(border=True):
            eyebrow("Analysis Activity")
            activity_view = st.radio("Group activity by:", ["Daily", "Monthly"], horizontal=True, key="overview_act_toggle")
            if trends:
                key_name = "daily_analyses" if activity_view == "Daily" else "monthly_analyses"
                act_data = trends.get(key_name, [])
                if act_data:
                    act_df = pd.DataFrame(act_data)
                    date_col = "date" if "date" in act_df.columns else "month"
                    act_df.set_index(date_col, inplace=True)
                    st.bar_chart(act_df["count"], use_container_width=True)
                else:
                    st.caption("No activity recorded yet.")
            else:
                st.caption("Activity data unavailable.")

    st.write("")
    chart_col3, chart_col4 = st.columns(2, gap="large")

    with chart_col3:
        with st.container(border=True):
            eyebrow("Emotional Breakdown")
            st.markdown("#### Overall Emotion Distribution")
            if trends and trends.get("emotion_distribution"):
                donut(trends["emotion_distribution"], EMOTION_COLORS)
            else:
                st.caption("No emotions recorded yet.")

    with chart_col4:
        with st.container(border=True):
            eyebrow("Feedback Ratio")
            st.markdown("#### Recommendation Acceptance vs Rejection")
            if trends and trends.get("feedback_comparison"):
                fb_comp = trends["feedback_comparison"]
                donut(
                    {"Accepted": fb_comp.get("accepted", 0), "Rejected": fb_comp.get("rejected", 0)},
                    {"Accepted": "#2E9E5B", "Rejected": "#E5675B"},
                )
            else:
                st.caption("No feedback recorded yet.")


def page_admin_users():
    """Admin Dashboard Page 2: User Management with filters, status toggle, and safe metrics."""
    page_header(
        "User Management",
        "Registered User Directory & Access Control",
        "Search, filter, and inspect user accounts safely. Activate or deactivate accounts with confirmed safeguard.",
    )

    # Filter Controls
    filter_c1, filter_c2, filter_c3 = st.columns([2, 1, 1])
    search_query = filter_c1.text_input("🔍 Search by username or email", "", placeholder="Enter username or email...")
    status_filter = filter_c2.selectbox("Account Status", ["All", "Active", "Inactive"])
    reg_date = filter_c3.date_input("Registered On/After", value=None)

    date_str = reg_date.isoformat() if reg_date else None
    search_arg = search_query.strip() if search_query.strip() else None

    if "admin_users_page" not in st.session_state:
        st.session_state["admin_users_page"] = 0
    u_page_size = 25
    u_offset = st.session_state["admin_users_page"] * u_page_size

    users_list = call_api(
        api_admin_users,
        search=search_arg,
        status=status_filter,
        start_date=date_str,
        limit=u_page_size,
        offset=u_offset,
    )

    if users_list:
        u_df = pd.DataFrame(users_list)
        st.markdown(f"**Showing {len(users_list)} registered user account(s) (Page {st.session_state['admin_users_page'] + 1}):**")
        display_df = u_df[["id", "username", "email", "role", "account_status", "created_at", "last_login_at"]].copy()
        display_df.rename(columns={
            "id": "User ID",
            "username": "Username",
            "email": "Email",
            "role": "Role",
            "account_status": "Account Status",
            "created_at": "Registration Date",
            "last_login_at": "Last Login",
        }, inplace=True)
        st.dataframe(display_df, hide_index=True, use_container_width=True)

        up1, up2, up3 = st.columns([1, 2, 1])
        if up1.button("⬅️ Previous", key="adm_u_prev", disabled=st.session_state["admin_users_page"] == 0):
            st.session_state["admin_users_page"] -= 1
            st.rerun()
        if up3.button("Next ➡️", key="adm_u_next", disabled=len(users_list) < u_page_size):
            st.session_state["admin_users_page"] += 1
            st.rerun()

        st.divider()

        # Detailed User Inspection & Action Center
        st.subheader("User Account Inspection & Action Center")
        current_admin_id = st.session_state["user"]["id"]

        user_options = {f"{u['username']} (ID: {u['id']}, Status: {u['account_status']}, Role: {u['role']})": u for u in users_list}
        selected_label = st.selectbox("Select user to inspect or manage:", list(user_options.keys()))
        target_user = user_options[selected_label]

        # Activity stats
        with st.container(border=True):
            eyebrow("Safe User Activity Metrics")
            st.markdown(f"#### Activity Statistics for **{target_user['username']}**")
            activity = call_api(api_admin_user_activity, target_user["id"])
            if activity:
                m1, m2, m3, m4, m5 = st.columns(5)
                m1.metric("Journal Entries", activity.get("total_journals", 0))
                m2.metric("Text Analyses", activity.get("total_analyses", 0))
                m3.metric("Recommendations", activity.get("total_recommendations", 0))
                m4.metric("Accepted", activity.get("recommendations_accepted", 0))
                m5.metric("Rejected", activity.get("recommendations_rejected", 0))
            else:
                st.caption("Activity data unavailable.")

            st.caption("🔒 Privacy Protection: Private journal text and entry contents are never displayed to administrators.")

        st.write("")
        # Status toggle safeguard
        is_self = target_user["id"] == current_admin_id
        current_status = target_user["account_status"]
        new_status = "inactive" if current_status == "active" else "active"
        action_verb = "Deactivate" if current_status == "active" else "Activate"

        if is_self:
            st.warning("⚠️ You cannot deactivate your own active administrator account.")
        else:
            with st.container(border=True):
                st.markdown(f"#### {action_verb} Account: **{target_user['username']}**")
                st.write(f"Current Status: **{current_status}** → New Status: **{new_status}**")
                confirm = st.checkbox(
                    f"I confirm {action_verb.lower()}ing account for user '{target_user['username']}' (ID: {target_user['id']})",
                    key=f"confirm_status_{target_user['id']}",
                )
                if st.button(
                    f"{action_verb} User Account",
                    type="primary" if new_status == "active" else "secondary",
                    disabled=not confirm,
                ):
                    res = call_api(api_admin_update_user_status, target_user["id"], new_status)
                    if res:
                        st.success(res.get("message", f"User status updated to {new_status}."))
                        st.rerun()
    else:
        st.info("No users found matching the selected search criteria.")


def page_admin_emotion_analytics():
    """Admin Dashboard Page 3: Emotion Analytics from DistilBERT model outputs and records."""
    page_header(
        "Emotion Analytics",
        "Aggregate DistilBERT Emotion Classification",
        "Population-level emotional profile distributions, most frequent categories, and longitudinal trends.",
    )

    st.caption("ℹ️ Clinical Notice: Inferred emotions represent AI text sentiment patterns and statistical distributions, not psychiatric diagnoses.")

    # Filter Bar
    fc1, fc2, fc3 = st.columns([1, 1, 1])
    start_d = fc1.date_input("Start Date", value=None, key="emo_start")
    end_d = fc2.date_input("End Date", value=None, key="emo_end")
    timeframe = fc3.selectbox("Trend Aggregation", ["weekly", "monthly"], key="emo_tf")

    start_iso = start_d.isoformat() if start_d else None
    end_iso = end_d.isoformat() if end_d else None

    data = call_api(
        api_admin_emotion_analytics,
        start_date=start_iso,
        end_date=end_iso,
        timeframe=timeframe,
    )

    if data:
        # Key Metrics Row
        m1, m2, m3 = st.columns(3)
        m1.metric("Total Analyzed Records", data.get("total_analyzed", 0))
        top_emo = data.get("most_frequent_emotion", "None")
        top_icon = EMOTION_ICONS.get(top_emo, "📊")
        m2.metric("Most Detected Emotion", f"{top_icon} {top_emo}")
        m3.metric("Dominant Count", data.get("most_frequent_count", 0))

        st.divider()

        # Distribution row
        col_donut, col_table = st.columns([1, 1], gap="large")

        with col_donut:
            with st.container(border=True):
                eyebrow("Six Emotion Categories")
                st.markdown("#### Overall Emotion Distribution")
                donut(data.get("emotion_distribution", {}), EMOTION_COLORS)

        with col_table:
            with st.container(border=True):
                eyebrow("Category Percentages")
                st.markdown("#### Detailed Breakdown")
                breakdown = []
                counts = data.get("emotion_distribution", {})
                pcts = data.get("emotion_percentages", {})
                for emo in ["Sadness", "Joy", "Love", "Anger", "Fear", "Surprise"]:
                    breakdown.append({
                        "Emotion": f"{EMOTION_ICONS.get(emo, '')} {emo}",
                        "Frequency": counts.get(emo, 0),
                        "Percentage": f"{pcts.get(emo, 0.0):.2f}%",
                    })
                st.dataframe(pd.DataFrame(breakdown), hide_index=True, use_container_width=True)

        st.divider()

        # Longitudinal Trends
        st.subheader(f"Longitudinal Emotion Trends ({timeframe.capitalize()})")
        trend_key = "weekly_trends" if timeframe == "weekly" else "monthly_trends"
        trends_list = data.get(trend_key, [])

        if trends_list:
            t_df = pd.DataFrame(trends_list)
            date_col = "date" if "date" in t_df.columns else "month"
            t_df.set_index(date_col, inplace=True)
            emo_cols = [c for c in ["Sadness", "Joy", "Love", "Anger", "Fear", "Surprise"] if c in t_df.columns]
            st.line_chart(t_df[emo_cols], use_container_width=True)

            with st.expander(f"View {timeframe.capitalize()} Trends Data Table"):
                st.dataframe(t_df, use_container_width=True)
        else:
            st.info("No trend data available for the chosen date range.")
    else:
        st.warning("Could not load emotion analytics.")


def page_admin_recommendation_analytics():
    """Admin Dashboard Page 4: Recommendation Analytics, top activities, and category usage."""
    page_header(
        "Recommendation Analytics",
        "Wellness Recommendation Performance",
        "Track generation volume, user adoption, popular activities, and category effectiveness.",
    )

    fc1, fc2, fc3, fc4 = st.columns([2, 1, 1, 1])
    rec_search = fc1.text_input("🔍 Search activity", "", placeholder="Keyword...", key="adm_rec_search")
    rec_status = fc2.selectbox("Feedback Status", ["All", "Accepted", "Rejected"], key="adm_rec_status")
    start_d = fc3.date_input("From Date", value=None, key="rec_start")
    end_d = fc4.date_input("To Date", value=None, key="rec_end")

    start_iso = start_d.isoformat() if start_d else None
    end_iso = end_d.isoformat() if end_d else None

    data = call_api(
        api_admin_recommendation_analytics_data,
        start_date=start_iso,
        end_date=end_iso,
        status=rec_status,
        search=rec_search.strip() or None,
    )

    if data:
        # Metric Cards
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Generated", data.get("total_generated", 0))
        m2.metric("Accepted", data.get("accepted", 0))
        m3.metric("Rejected", data.get("rejected", 0))
        m4.metric("Acceptance %", f"{data.get('acceptance_percentage', 0.0):.1f}%")
        m5.metric("Rejection %", f"{data.get('rejection_percentage', 0.0):.1f}%")

        st.divider()

        # Popular Activities & Category Effectiveness
        st.subheader("Activity Effectiveness & Categories")
        c_act, c_cat = st.columns(2, gap="large")

        with c_act:
            with st.container(border=True):
                eyebrow("Top Suggestions")
                st.markdown("#### Most Frequently Recommended Activities")
                top_acts = data.get("top_activities", [])
                if top_acts:
                    df_acts = pd.DataFrame(top_acts)
                    df_acts.rename(columns={"activity": "Activity Suggestion", "count": "Times Generated"}, inplace=True)
                    st.dataframe(df_acts, hide_index=True, use_container_width=True)
                else:
                    st.caption("No recommendations generated yet.")

        with c_cat:
            with st.container(border=True):
                eyebrow("Adoption by Emotion")
                st.markdown("#### Most Accepted Categories")
                top_cats = data.get("accepted_categories", [])
                if top_cats:
                    df_cats = pd.DataFrame(top_cats)
                    df_cats.rename(columns={"category": "Emotion Category", "accepted_count": "Accepted Feedback Count"}, inplace=True)
                    st.dataframe(df_cats, hide_index=True, use_container_width=True)
                else:
                    st.caption("No accepted feedback recorded yet.")

        st.divider()

        # Recommendation Generation Trends
        st.subheader("Recommendation Generation Trends")
        usage_trends = data.get("usage_trends", [])
        if usage_trends:
            ut_df = pd.DataFrame(usage_trends)
            ut_df.set_index("date", inplace=True)
            st.line_chart(ut_df["generated"], use_container_width=True)
        else:
            st.caption("No usage trend data recorded.")
    else:
        st.warning("Recommendation analytics unavailable.")


def page_admin_feedback_analysis():
    """Admin Dashboard Page 5: Dedicated Feedback Analysis and Rejection Reasons Breakdown."""
    page_header(
        "Feedback Analysis",
        "Recommendation Rejection & User Sentiment Feedback",
        "Detailed breakdown of why wellness recommendations were rejected and feedback trends.",
    )

    fc1, fc2, fc3 = st.columns([1, 1, 1])
    start_d = fc1.date_input("Start Date", value=None, key="fb_start")
    end_d = fc2.date_input("End Date", value=None, key="fb_end")
    reason_filter = fc3.selectbox("Rejection Reason Filter", ["All"] + REJECTION_REASONS, key="adm_fb_reason")

    start_iso = start_d.isoformat() if start_d else None
    end_iso = end_d.isoformat() if end_d else None

    data = call_api(
        api_admin_feedback_analytics_data,
        start_date=start_iso,
        end_date=end_iso,
        rejection_reason=reason_filter,
    )

    if data:
        # Top KPI Metrics
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Feedback", data.get("total_feedback", 0))
        m2.metric("Accepted", data.get("accepted", 0))
        m3.metric("Rejected", data.get("rejected", 0))
        m4.metric("Acceptance Rate", f"{data.get('acceptance_rate', 0.0):.1f}%")

        st.write("")
        most_common = data.get("most_common_rejection_reason", "None")
        st.info(f"💡 **Most Common Reason for Rejection:** {most_common}")

        st.divider()

        # Reasons Breakdown Charts
        st.subheader("Rejection Reasons Distribution")
        r_col1, r_col2 = st.columns(2, gap="large")

        reasons_counts = data.get("rejection_reasons", {})
        reasons_pcts = data.get("rejection_percentages", {})

        with r_col1:
            with st.container(border=True):
                eyebrow("Distribution Chart")
                st.markdown("#### Rejections by Category")
                active_reasons = {k: v for k, v in reasons_counts.items() if v > 0}
                if active_reasons:
                    chart_df = pd.DataFrame([{"Reason": k, "Count": v} for k, v in active_reasons.items()])
                    chart_df.set_index("Reason", inplace=True)
                    st.bar_chart(chart_df["Count"], use_container_width=True)
                else:
                    st.caption("No rejections recorded yet.")

        with r_col2:
            with st.container(border=True):
                eyebrow("Tabular Analysis")
                st.markdown("#### Rejection Reasons Table")
                table_rows = [
                    {"Rejection Reason": k, "Responses": reasons_counts.get(k, 0), "Percentage": f"{reasons_pcts.get(k, 0.0):.1f}%"}
                    for k in REJECTION_REASONS
                ]
                st.dataframe(pd.DataFrame(table_rows), hide_index=True, use_container_width=True)

        st.divider()

        # Feedback Trends Over Time
        st.subheader("Acceptance & Rejection Trends Over Time")
        fb_trends = data.get("feedback_trends", [])
        if fb_trends:
            fbt_df = pd.DataFrame(fb_trends)
            fbt_df.set_index("date", inplace=True)
            st.line_chart(fbt_df[["accepted", "rejected"]], use_container_width=True)
        else:
            st.caption("No temporal feedback trend recorded.")
    else:
        st.warning("Feedback analytics unavailable.")


def page_admin_api_performance():
    """Admin Dashboard Page 6: Real-time API Performance and Latency Monitoring."""
    page_header(
        "API Performance",
        "Live System Instrumentation & Latency",
        "Real-time response time metrics, p95 latencies, error rates, and endpoint statistics.",
    )

    perf = call_api(api_admin_performance)

    if perf:
        start_time = perf.get("server_start_time", "Unknown")
        st.info(f"📊 **Notice:** Metrics are collected live via FastAPI ASGI middleware since server boot: **{start_time}**.")

        # Key Latency Metrics
        m1, m2, m3, m4 = st.columns(4)
        avg_ms = perf.get("average_response_time_ms", 0.0)
        p95_ms = perf.get("p95_response_time_ms", 0.0)
        tot_req = perf.get("total_requests", 0)
        err_rate = perf.get("error_rate", 0.0)

        m1.metric("Average Response Time", f"{avg_ms:.1f} ms")
        m2.metric("P95 Latency", f"{p95_ms:.1f} ms", help="Target: < 500 ms")
        m3.metric("Total Requests", tot_req)
        m4.metric("Error Rate", f"{err_rate:.2f}%")

        st.write("")
        m5, m6, m7, m8 = st.columns(4)
        m5.metric("Successful Requests", perf.get("successful_requests", 0))
        m6.metric("Failed Requests", perf.get("failed_requests", 0))
        m7.metric("Min Latency", f"{perf.get('min_response_time_ms', 0.0):.1f} ms")
        m8.metric("Max Latency", f"{perf.get('max_response_time_ms', 0.0):.1f} ms")

        st.divider()

        # Endpoint-Wise Performance Table
        st.subheader("Endpoint-Wise Activity & Response Times")
        endpoints = perf.get("endpoints", {})
        if endpoints:
            ep_rows = []
            for ep_path, ep_data in sorted(endpoints.items(), key=lambda x: x[1]["count"], reverse=True):
                ep_rows.append({
                    "Endpoint": ep_path,
                    "Total Calls": ep_data["count"],
                    "Success": ep_data["success"],
                    "Errors": ep_data["errors"],
                    "Error Rate": f"{ep_data['error_rate']:.1f}%",
                    "Avg Latency": f"{ep_data['avg_ms']:.1f} ms",
                    "P95 Latency": f"{ep_data['p95_ms']:.1f} ms",
                })
            st.dataframe(pd.DataFrame(ep_rows), hide_index=True, use_container_width=True)
        else:
            st.caption("No endpoint-level records yet.")

        st.divider()

        # HTTP Status Code Distribution
        st.subheader("HTTP Status Code Distribution")
        codes = perf.get("status_codes", {})
        if codes:
            codes_df = pd.DataFrame([{"Status Code": str(k), "Count": v} for k, v in sorted(codes.items())])
            codes_df.set_index("Status Code", inplace=True)
            st.bar_chart(codes_df["Count"], use_container_width=True)
        else:
            st.caption("No HTTP requests logged yet.")
    else:
        st.warning("Performance instrumentation unavailable.")


def page_admin_safety_monitoring():
    """Admin Dashboard Page 7: Privacy-Conscious Safety Monitoring."""
    page_header(
        "Safety Monitoring",
        "Privacy-Preserving Wellness Safety Insights",
        "High-distress emotion cluster monitoring and system supportive intervention trends.",
    )

    fc1, fc2 = st.columns(2)
    start_d = fc1.date_input("From Date", value=None, key="safe_start")
    end_d = fc2.date_input("To Date", value=None, key="safe_end")

    start_iso = start_d.isoformat() if start_d else None
    end_iso = end_d.isoformat() if end_d else None

    data = call_api(api_admin_safety_analytics_data, start_date=start_iso, end_date=end_iso)

    if data:
        # System status banner
        status_val = data.get("system_status", "NORMAL")
        if status_val == "NORMAL":
            st.success("🟢 **System Safety Status: NORMAL** — Population wellness scores within expected bounds.")
        else:
            st.warning("🟡 **System Safety Status: ELEVATED ATTENTION** — Elevated ratio of high-distress sessions.")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Analyzed Sessions", data.get("total_analyzed_sessions", 0))
        m2.metric("Safety Alerts", data.get("safety_alerts_count", 0), help="High distress: compound score ≤ -0.6")
        m3.metric("Mild Distress", data.get("mild_distress_count", 0))
        m4.metric("Calm / Positive Ratio", data.get("calm_positive_count", 0))

        st.write("")
        st.metric("Safety Alert Rate", f"{data.get('alert_percentage', 0.0):.2f}%")

        st.divider()

        # Safety Trends Over Time
        st.subheader("High-Distress Alert Trends Over Time")
        safety_trends = data.get("safety_trends", [])
        if safety_trends:
            st_df = pd.DataFrame(safety_trends)
            st_df.set_index("date", inplace=True)
            st.bar_chart(st_df["alert_count"], use_container_width=True)
        else:
            st.info("No safety alerts recorded for the selected window.")

        st.divider()

        # Clinical & Privacy Mandate
        with st.container(border=True):
            eyebrow("Ethical & Clinical Boundaries")
            st.markdown("#### Clinical & Privacy Disclaimer")
            st.write(data.get("disclaimer", ""))
            st.caption(
                "🔒 MoodMentor strictly isolates individual privacy. Administrators can view aggregate "
                "statistical distributions and support metrics only. Raw journal text is never accessible."
            )
    else:
        st.warning("Safety monitoring data unavailable.")


def page_admin_audit_logs():
    """Admin Dashboard Page 8: Tamper-Evident Audit Logs with Search and Filters."""
    page_header(
        "Audit Logs",
        "System Event History & Security Log",
        "Tamper-evident log of administrative events, account modifications, and system interactions.",
    )

    st.caption("🔒 Audit records are immutable and append-only. They cannot be modified or deleted.")

    # Filter Bar
    fc1, fc2 = st.columns([2, 1])
    search_text = fc1.text_input("🔍 Search username or action:", "", placeholder="e.g. admin or login...")
    action_filter = fc2.selectbox(
        "Filter by action type:",
        [
            "All",
            "admin_logged_in",
            "user_logged_in",
            "user_status_updated",
            "user_registered",
            "analysis_created",
            "recommendations_generated",
            "feedback_submitted",
        ],
    )

    if "adm_audit_page" not in st.session_state:
        st.session_state["adm_audit_page"] = 0
    a_page_size = 25
    a_offset = st.session_state["adm_audit_page"] * a_page_size

    search_arg = search_text.strip() if search_text.strip() else None
    audit_logs = call_api(
        api_admin_audit_logs,
        search=search_arg,
        action=action_filter,
        limit=a_page_size,
        offset=a_offset,
    )

    if audit_logs:
        rows = []
        for a in audit_logs:
            rows.append({
                "Audit ID": a["id"],
                "Timestamp": a["timestamp"],
                "Username": a.get("username") or "—",
                "Action": a["action"],
                "Report ID": a.get("report_id") or "—",
                "Metadata Summary": json.dumps(a.get("metadata", {})) if a.get("metadata") else "—",
            })
        st.markdown(f"**Showing {len(rows)} audit event(s) (Page {st.session_state['adm_audit_page'] + 1}):**")
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

        ap1, ap2, ap3 = st.columns([1, 2, 1])
        if ap1.button("⬅️ Previous", key="adm_a_prev", disabled=st.session_state["adm_audit_page"] == 0):
            st.session_state["adm_audit_page"] -= 1
            st.rerun()
        if ap3.button("Next ➡️", key="adm_a_next", disabled=len(audit_logs) < a_page_size):
            st.session_state["adm_audit_page"] += 1
            st.rerun()
    else:
        st.info("No audit logs found matching the filter criteria.")
        if st.session_state["adm_audit_page"] > 0:
            if st.button("Back to Page 1", key="adm_a_reset"):
                st.session_state["adm_audit_page"] = 0
                st.rerun()


def page_admin_reports():
    """Admin Dashboard Page 9: Aggregated Reports and Export Center."""
    page_header(
        "Reports",
        "Aggregated Data Export & Executive Summaries",
        "Download anonymized system reports, metric aggregates, and compliance audits.",
    )

    report_data = call_api(api_admin_system_reports)

    if report_data:
        st.caption(f"Generated at: {report_data.get('generated_at')}")

        r_users = report_data.get("users", {})
        r_analyses = report_data.get("analyses", {})
        r_feedback = report_data.get("feedback", {})

        c1, c2, c3 = st.columns(3)
        c1.metric("Total Users", r_users.get("total_registered_users", 0))
        c2.metric("Total Analyses", r_analyses.get("total_analyses", 0))
        c3.metric("Platform Acceptance Rate", f"{r_feedback.get('acceptance_rate', 0.0):.1f}%")

        st.divider()

        # CSV Export Options
        st.subheader("Data Export Center (CSV & JSON)")
        st.write("Generate and download standardized, privacy-preserving reports directly:")

        d_col1, d_col2 = st.columns(2, gap="large")

        with d_col1:
            with st.container(border=True):
                st.markdown("#### 1. User Directory Export")
                st.caption("Aggregated list of registered users with safe metadata (no passwords or personal journals).")
                users_list = call_api(api_admin_users, limit=500)
                if users_list:
                    u_export_df = pd.DataFrame(users_list)
                    csv_users = u_export_df.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        "📥 Download User Directory (CSV)",
                        data=csv_users,
                        file_name="moodmentor_users.csv",
                        mime="text/csv",
                    )
                else:
                    st.caption("No users to export.")

            st.write("")
            with st.container(border=True):
                st.markdown("#### 2. Emotion Distribution Export")
                st.caption("Summary of platform-wide predicted emotions and counts.")
                e_dist = report_data.get("emotion_distribution", {})
                if e_dist:
                    e_export_df = pd.DataFrame([{"emotion": k, "count": v} for k, v in e_dist.items()])
                    csv_emotions = e_export_df.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        "📥 Download Emotion Distribution (CSV)",
                        data=csv_emotions,
                        file_name="moodmentor_emotion_distribution.csv",
                        mime="text/csv",
                    )
                else:
                    st.caption("No emotion data.")

            st.write("")
            with st.container(border=True):
                st.markdown("#### 5. Feedback & Rejection Reasons Export")
                st.caption("Aggregated feedback statistics and rejection reason counts (no private comments).")
                reasons_map = r_feedback.get("rejection_reasons", {})
                fb_export_rows = [
                    {"Metric / Rejection Reason": k, "Count": v}
                    for k, v in reasons_map.items()
                ]
                fb_export_rows.extend([
                    {"Metric / Rejection Reason": "Total Accepted", "Count": r_feedback.get("accepted", 0)},
                    {"Metric / Rejection Reason": "Total Rejected", "Count": r_feedback.get("rejected", 0)},
                ])
                csv_fb = pd.DataFrame(fb_export_rows).to_csv(index=False).encode("utf-8")
                st.download_button(
                    "📥 Download Feedback Summary (CSV)",
                    data=csv_fb,
                    file_name="moodmentor_feedback_analytics.csv",
                    mime="text/csv",
                )

        with d_col2:
            with st.container(border=True):
                st.markdown("#### 3. Audit Trails Export")
                st.caption("Compliance audit log of administrative and platform events.")
                audit_logs = call_api(api_admin_audit_logs, limit=200)
                if audit_logs:
                    a_export_df = pd.DataFrame(audit_logs)
                    csv_audits = a_export_df.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        "📥 Download Audit Trails (CSV)",
                        data=csv_audits,
                        file_name="moodmentor_audit_trails.csv",
                        mime="text/csv",
                    )
                else:
                    st.caption("No audit events to export.")

            st.write("")
            with st.container(border=True):
                st.markdown("#### 4. Full System Report (JSON & PDF)")
                st.caption("Aggregated system metadata, analytics, and performance (zero private journal text).")
                jr1, jr2 = st.columns(2)
                with jr1:
                    st.download_button(
                        "📥 Download JSON",
                        data=json.dumps(report_data, indent=2),
                        file_name="moodmentor_system_report.json",
                        mime="application/json",
                        use_container_width=True,
                    )
                with jr2:
                    adm_pdf = call_api_bytes(api_admin_export_report_pdf)
                    if adm_pdf:
                        st.download_button(
                            "📄 Download PDF",
                            data=adm_pdf,
                            file_name="moodmentor_platform_report.pdf",
                            mime="application/pdf",
                            use_container_width=True,
                        )
    else:
        st.warning("Could not generate system report.")


def page_admin_settings():
    """Admin Dashboard Page 10: Technical Stack, AI Engine, and System Settings."""
    page_header(
        "Settings",
        "System Configuration & Technical Stack Overview",
        "Review system architecture, AI model weights, database connectivity, and security parameters.",
    )

    config = call_api(api_admin_system_config)

    if config:
        # Platform Info
        platform_info = config.get("platform", {})
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Application", platform_info.get("name", "MoodMentor"))
        c2.metric("Release Version", platform_info.get("version", "3.0.0"))
        c3.metric("Python Version", platform_info.get("python_version", "3.13"))
        c4.metric("Environment", platform_info.get("environment", "Production"))

        st.divider()

        # Architecture & AI Models
        st.subheader("AI Engine & Classification Models")
        ai = config.get("ai_engine", {})
        col_ai1, col_ai2 = st.columns(2, gap="large")

        with col_ai1:
            with st.container(border=True):
                eyebrow("Emotion Model")
                st.markdown(f"#### {ai.get('emotion_model')}")
                st.write(f"**Format:** {ai.get('model_format')}")
                st.write(f"**Trained Classes:** {', '.join(ai.get('classes', []))}")
                st.caption("Fine-tuned DistilBERT multi-label emotion transformer architecture.")

        with col_ai2:
            with st.container(border=True):
                eyebrow("Sentiment Engine")
                st.markdown(f"#### {ai.get('sentiment_analyzer')}")
                st.write("**Method:** Lexicon and rule-based sentiment intensity analysis")
                st.write(f"**Clinical Diagnosis Active:** {ai.get('clinical_diagnosis_active')}")
                st.caption("VADER sentiment analysis with positive, neutral, negative, and compound scores.")

        st.divider()

        # Database & Security
        st.subheader("Database & Security Parameters")
        col_db, col_sec = st.columns(2, gap="large")

        db_info = config.get("database", {})
        sec_info = config.get("security", {})

        with col_db:
            with st.container(border=True):
                eyebrow("PostgreSQL Persistence")
                st.markdown(f"#### {db_info.get('engine')}")
                st.write(f"**Status:** {db_info.get('status')}")
                counts = db_info.get("counts", {})
                st.write(f"**Registered Users:** {counts.get('users', 0)}")
                st.write(f"**Stored Analyses:** {counts.get('analyses', 0)}")
                st.write(f"**Recommendations:** {counts.get('recommendations', 0)}")
                st.write(f"**Feedback Entries:** {counts.get('feedback', 0)}")
                st.write(f"**Audit Records:** {counts.get('audit_trails', 0)}")

        with col_sec:
            with st.container(border=True):
                eyebrow("Security & Authorization")
                st.markdown("#### Cryptographic & Access Controls")
                st.write(f"**JWT Algorithm:** {sec_info.get('jwt_algorithm')}")
                st.write(f"**Token Expiry:** {sec_info.get('token_expiration_minutes')} minutes")
                st.write(f"**Password Hashing:** {sec_info.get('password_hashing')}")
                st.write(f"**Role-Based Access Control:** {sec_info.get('role_based_access')}")
                st.caption("🔒 JWT secrets and database credentials are strictly guarded via environment variables.")
    else:
        st.warning("System configuration unavailable.")


# ---------- Existing Core Pages ----------

def page_analyze():
    page_header(
        "Sentiment analyzer",
        "How are you feeling today?",
        "Type your text, or upload a .txt or .csv file.",
    )

    tab_text, tab_txt, tab_csv = st.tabs(
        [
            "✍️ Type text",
            "📄 Upload .txt",
            "📊 Upload .csv",
        ]
    )

    with tab_text:
        with st.container(border=True):
            text = st.text_area(
                "Your check-in",
                height=200,
                max_chars=50_000,
                placeholder="Today I felt...",
            )

            clicked = st.button(
                "Analyze my text",
                type="primary",
                key="analyze_text_btn",
            )

        if clicked:
            with st.spinner("Analyzing..."):
                report = call_api(
                    api_analyze_text,
                    text,
                )

            if report:
                st.session_state["latest_text_report"] = report

        saved_report = st.session_state.get("latest_text_report")
        if saved_report:
            st.caption("✅ Saved to your journal.")
            show_text_report(saved_report)

    with tab_txt:
        uploaded = st.file_uploader(
            "Choose a .txt file",
            type=["txt"],
            key="txt_upload",
        )

        if st.button(
            "Analyze .txt file",
            type="primary",
            key="analyze_txt_btn",
        ):
            if uploaded is None:
                st.warning("Please choose a file first.")
            else:
                with st.spinner("Analyzing..."):
                    data = call_api(
                        api_analyze_file,
                        uploaded,
                        None,
                    )
                if data:
                    st.caption("✅ Saved to your journal.")
                    show_text_report(data["report"])

    with tab_csv:
        st.caption("Every row is scored on its own. Max 2 MB and 500 rows.")
        uploaded = st.file_uploader(
            "Choose a .csv file",
            type=["csv"],
            key="csv_upload",
        )

        column = (
            st.text_input(
                "Column with the text (optional)",
                help=(
                    "Leave blank to auto-detect a column named "
                    "text, comment, review, etc."
                ),
            ).strip()
            or None
        )

        if st.button(
            "Analyze .csv file",
            type="primary",
            key="analyze_csv_btn",
        ):
            if uploaded is None:
                st.warning("Please choose a file first.")
            else:
                with st.spinner("Analyzing every row..."):
                    data = call_api(
                        api_analyze_file,
                        uploaded,
                        column,
                    )
                if data:
                    st.caption(f"✅ {data['saved_entries']} rows saved to your journal.")
                    show_csv_report(data)


def page_journal():
    page_header(
        "Your saved entries",
        "My journal",
        "Search, filter, inspect, and export your personal mood & reflection archive.",
    )

    # Search and Filter Bar
    fc1, fc2, fc3, fc4, fc5 = st.columns([2, 1, 1, 1, 1])
    search_q = fc1.text_input("🔍 Search entries", "", placeholder="Search keywords...", key="hist_search")
    emo_q = fc2.selectbox("Emotion", ["All", "Joy", "Sadness", "Love", "Anger", "Fear", "Surprise"], key="hist_emo")
    sent_q = fc3.selectbox("Sentiment", ["All", "Positive", "Neutral", "Negative"], key="hist_sent")
    start_q = fc4.date_input("From Date", value=None, key="hist_start")
    end_q = fc5.date_input("To Date", value=None, key="hist_end")

    if "hist_page" not in st.session_state:
        st.session_state["hist_page"] = 0
    page_size = 15
    offset = st.session_state["hist_page"] * page_size

    rows = call_api(
        api_history,
        limit=page_size,
        offset=offset,
        search=search_q.strip() or None,
        emotion=emo_q,
        sentiment=sent_q,
        start_date=start_q.isoformat() if start_q else None,
        end_date=end_q.isoformat() if end_q else None,
    )
    if rows is None:
        return

    if not rows:
        st.info("No matching entries found. Try clearing filters or analyze new text first.")
        if st.session_state["hist_page"] > 0:
            if st.button("Back to Page 1", key="hist_reset"):
                st.session_state["hist_page"] = 0
                st.rerun()
        return

    table = pd.DataFrame(rows)[
        [
            "created_at",
            "source",
            "text",
            "emotion",
            "label",
            "compound",
            "positive",
            "negative",
            "neutral",
        ]
    ]

    st.dataframe(
        table,
        hide_index=True,
        use_container_width=True,
    )

    # Pagination
    p1, p2, p3 = st.columns([1, 2, 1])
    if p1.button("⬅️ Newer Entries", key="hist_prev", disabled=st.session_state["hist_page"] == 0):
        st.session_state["hist_page"] -= 1
        st.rerun()
    p2.caption(f"Page {st.session_state['hist_page'] + 1} · Showing {len(rows)} entry/entries")
    if p3.button("Older Entries ➡️", key="hist_next", disabled=len(rows) < page_size):
        st.session_state["hist_page"] += 1
        st.rerun()

    # Export Filtered History (CSV & PDF)
    st.write("")
    ex1, ex2 = st.columns(2)
    with ex1:
        csv_bytes = table.to_csv(index=False).encode("utf-8")
        st.download_button(
            "📥 Download Filtered History (CSV)",
            data=csv_bytes,
            file_name="moodmentor_journal_history.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with ex2:
        pdf_bytes = call_api_bytes(
            api_export_history_pdf,
            search=search_q.strip() or None,
            emotion=emo_q,
            sentiment=sent_q,
            start_date=start_q.isoformat() if start_q else None,
            end_date=end_q.isoformat() if end_q else None,
        )
        if pdf_bytes:
            st.download_button(
                "📄 Download History Report (PDF)",
                data=pdf_bytes,
                file_name="moodmentor_journal_report.pdf",
                mime="application/pdf",
                use_container_width=True,
            )

    # Inspect individual entries & recommendations
    recs = call_api(api_user_recommendations, limit=100) or []
    recs_by_report: dict = {}
    for rec in recs:
        rid = rec.get("report_id")
        if rid is not None:
            recs_by_report.setdefault(rid, []).append(rec)

    st.divider()
    st.markdown("#### Entry Details & Recommendations")
    for idx, row in enumerate(rows[:10]):
        rid = row.get("report_id") or row.get("id")
        emo = row.get("emotion") or "Unclear"
        icon = EMOTION_ICONS.get(emo, "✨")
        dt_short = str(row.get("created_at", ""))[:19].replace("T", " ")
        with st.expander(f"{icon} {emo} · {row.get('label', '')} ({row.get('compound', 0.0):+.2f}) — {dt_short}"):
            st.write(row.get("text", ""))
            st.caption(
                f"Scores — Pos: {row.get('positive', 0.0):.2f} | "
                f"Neu: {row.get('neutral', 0.0):.2f} | Neg: {row.get('negative', 0.0):.2f}"
            )
            linked_recs = recs_by_report.get(rid, [])
            if linked_recs:
                st.markdown("**Associated Wellness Recommendations:**")
                for lr in linked_recs:
                    fb_tag = (lr.get("feedback_status") or "pending").capitalize()
                    reason_note = f" ({lr.get('rejection_reason')})" if lr.get("rejection_reason") else ""
                    st.write(f"- {lr.get('recommendation_text')} — *Status: {fb_tag}{reason_note}*")


def _index(options, value):
    return options.index(value) if value in options else 0


def page_profile():
    page_header(
        "Your account",
        "My profile",
        "Manage your account details and journaling preferences.",
    )

    me = call_api(api_me)
    if me is None:
        return

    flash = st.session_state.pop(
        "profile_flash",
        None,
    )
    if flash:
        st.success(flash)

    with st.container(border=True):
        st.markdown(f"### {me.get('full_name') or me['username']}")
        role_badge = "👑 Admin" if me.get("role") == "admin" else "👤 User"
        st.caption(f"@{me['username']}  ·  {me['email']}  ·  {role_badge}")

        if me.get("bio"):
            st.write(me["bio"])

    with st.container(border=True):
        st.markdown("**Edit your details**")
        with st.form("profile_form"):
            full_name = st.text_input(
                "Full name",
                value=me.get("full_name") or "",
                max_chars=100,
            )
            bio = st.text_area(
                "About me",
                value=me.get("bio") or "",
                max_chars=500,
                height=110,
                placeholder="A few words about you...",
            )
            goal = st.text_area(
                "What I want from journaling",
                value=me.get("journaling_goal") or "",
                max_chars=300,
                height=90,
                placeholder="e.g. Notice my mood, feel calmer, build a daily habit",
            )

            c1, c2 = st.columns(2)
            frequency = c1.selectbox(
                "How often I want to write",
                FREQUENCY_OPTIONS,
                index=_index(
                    FREQUENCY_OPTIONS,
                    me.get("journaling_frequency"),
                ),
            )
            best_time = c2.selectbox(
                "Best time to write",
                TIME_OPTIONS,
                index=_index(
                    TIME_OPTIONS,
                    me.get("preferred_time"),
                ),
            )

            saved = st.form_submit_button(
                "Save changes",
                type="primary",
            )

    if saved:
        payload = {
            "full_name": full_name,
            "bio": bio,
            "journaling_goal": goal,
            "journaling_frequency": ("" if frequency == "Not set" else frequency),
            "preferred_time": ("" if best_time == "Not set" else best_time),
        }

        if call_api(
            api_update_profile,
            payload,
        ):
            st.session_state["profile_flash"] = "Profile updated."
            st.rerun()

    st.write("")
    st.button(
        "Log out",
        on_click=logout_click,
    )


# ---------- Navigation & Page Routing ----------

PUBLIC_PAGES = {
    "Home": page_home,
    "Login": page_login,
    "Register": page_register,
}

# Regular User Pages (PERSONAL SPACE)
USER_PAGES = {
    "User Dashboard": page_user_dashboard,
    "Analyze Text": page_analyze,
    "My Journal": page_journal,
    "My Profile": page_profile,
    # Compatibility aliases
    "Analyze text": page_analyze,
    "My journal": page_journal,
    "My profile": page_profile,
}

USER_NAV_ITEMS = [
    "User Dashboard",
    "Analyze Text",
    "My Journal",
    "My Profile",
]

USER_NAV_ICONS = {
    "User Dashboard": "📊",
    "Analyze Text": "✨",
    "My Journal": "📖",
    "My Profile": "👤",
    "Analyze text": "✨",
    "My journal": "📖",
    "My profile": "👤",
}

# Admin Pages (ADMIN SPACE)
ADMIN_PAGES = {
    "Overview": page_admin_overview,
    "User Management": page_admin_users,
    "Emotion Analytics": page_admin_emotion_analytics,
    "Recommendation Analytics": page_admin_recommendation_analytics,
    "Feedback Analysis": page_admin_feedback_analysis,
    "API Performance": page_admin_api_performance,
    "Safety Monitoring": page_admin_safety_monitoring,
    "Audit Logs": page_admin_audit_logs,
    "Reports": page_admin_reports,
    "Settings": page_admin_settings,
    # Compatibility aliases
    "Admin Overview": page_admin_overview,
    "Audit Trails": page_admin_audit_logs,
    "System Reports": page_admin_reports,
}

ADMIN_NAV_ITEMS = [
    "Overview",
    "User Management",
    "Emotion Analytics",
    "Recommendation Analytics",
    "Feedback Analysis",
    "API Performance",
    "Safety Monitoring",
    "Audit Logs",
    "Reports",
    "Settings",
]

ADMIN_NAV_ICONS = {
    "Overview": "📊",
    "User Management": "👥",
    "Emotion Analytics": "🎭",
    "Recommendation Analytics": "💡",
    "Feedback Analysis": "💬",
    "API Performance": "⚡",
    "Safety Monitoring": "🛡️",
    "Audit Logs": "📜",
    "Reports": "📑",
    "Settings": "⚙️",
    "Admin Overview": "📊",
    "Audit Trails": "📜",
    "System Reports": "📑",
}


if is_logged_in():
    user_role = st.session_state.get("user", {}).get("role", "user")
    if user_role == "admin":
        pages = ADMIN_PAGES
        nav_items = ADMIN_NAV_ITEMS
        default_page = "Overview"
        nav_icons = ADMIN_NAV_ICONS
    else:
        pages = USER_PAGES
        nav_items = USER_NAV_ITEMS
        default_page = "User Dashboard"
        nav_icons = USER_NAV_ICONS
else:
    pages = PUBLIC_PAGES
    nav_items = ["Home", "Login", "Register"]
    default_page = "Home"
    nav_icons = {}


if "goto" in st.session_state:
    target = st.session_state.pop("goto")
    if target in pages:
        st.session_state["page"] = target

# Strict role-based authorization at the page level
current_page = st.session_state.get("page")
if current_page not in pages:
    st.session_state["page"] = default_page
    current = default_page
else:
    current = current_page


if is_logged_in():
    with st.sidebar:
        st.markdown(
            logo_html(),
            unsafe_allow_html=True,
        )

        user_role = st.session_state.get("user", {}).get("role", "user")
        if user_role == "admin":
            st.markdown('<div class="side-label">ADMIN SPACE</div>', unsafe_allow_html=True)
            for name in ADMIN_NAV_ITEMS:
                st.button(
                    f"{ADMIN_NAV_ICONS.get(name, '•')}   {name}",
                    key=f"nav_admin_{name}",
                    on_click=go_to,
                    args=(name,),
                    type=("primary" if name == current or (current in ("Admin Overview", "Overview") and name == "Overview") else "secondary"),
                    use_container_width=True,
                )
        else:
            st.markdown('<div class="side-label">PERSONAL SPACE</div>', unsafe_allow_html=True)
            for name in USER_NAV_ITEMS:
                st.button(
                    f"{USER_NAV_ICONS.get(name, '•')}   {name}",
                    key=f"nav_user_{name}",
                    on_click=go_to,
                    args=(name,),
                    type=("primary" if name == current or (current.lower() == name.lower()) else "secondary"),
                    use_container_width=True,
                )

        st.divider()

        role_label = "👑 Administrator" if user_role == "admin" else "👤 User"
        st.caption(f"Signed in as **{st.session_state['user']['username']}** ({role_label})")
        st.button(
            "Log out",
            key="side_logout",
            on_click=logout_click,
            use_container_width=True,
        )
else:
    topbar()


pages[current]()
