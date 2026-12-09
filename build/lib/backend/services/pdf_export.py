"""Clean, non-clinical PDF report generator for MoodMentor using fpdf2."""

from datetime import datetime, timezone
from fpdf import FPDF
from fpdf.enums import XPos, YPos


def _safe_text(value: object) -> str:
    """Convert text safely to Latin-1 compatible string so Helvetica never fails on emojis."""
    if value is None:
        return ""
    text = str(value)
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u00b7": "|",
        "\u2264": "<=",
        "\u2265": ">=",
        "\u00d7": "x",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", "ignore").decode("latin-1").strip()


class _MoodMentorPDF(FPDF):
    """Consistent MoodMentor branding header and footer."""

    def __init__(self, doc_title: str = "MoodMentor Report"):
        super().__init__()
        self.doc_title = _safe_text(doc_title)
        self.set_auto_page_break(auto=True, margin=18)

    def header(self):
        self.set_fill_color(59, 111, 224)  # #3B6FE0 MoodMentor primary blue
        self.rect(0, 0, 210, 24, "F")
        self.set_y(6)
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(255, 255, 255)
        self.cell(0, 7, "MoodMentor", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="L")
        self.set_font("Helvetica", "", 9)
        self.cell(0, 5, self.doc_title, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="L")
        self.set_text_color(27, 37, 64)  # #1B2540
        self.ln(8)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(110, 122, 150)
        self.cell(
            0,
            6,
            f"Page {self.page_no()} | MoodMentor - Non-clinical wellness reflection tool (not medical advice)",
            align="C",
        )


def _section_heading(pdf: _MoodMentorPDF, title: str):
    pdf.set_x(pdf.l_margin)
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(47, 88, 200)
    pdf.cell(0, 7, _safe_text(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_draw_color(213, 222, 245)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(3)
    pdf.set_text_color(27, 37, 64)


def _write_wrapped(pdf: _MoodMentorPDF, h: float, text: str):
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, h, _safe_text(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def generate_analysis_pdf(report: dict, username: str | None = None) -> bytes:
    """Generate a single-analysis PDF report with sentiment, emotions, scores, and recommendations."""
    pdf = _MoodMentorPDF("Personal Sentiment & Emotion Analysis Report")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, "Sentiment & Emotion Analysis Report", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_font("Helvetica", "", 10)
    gen_at = _safe_text(report.get("generated_at") or datetime.now(timezone.utc).isoformat())
    meta_parts = [f"Analysis Date: {gen_at}"]
    if username:
        meta_parts.insert(0, f"User: {_safe_text(username)}")
    pdf.cell(0, 6, " | ".join(meta_parts), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(
        0,
        6,
        f"Word Count: {report.get('word_count', 0)} | Characters: {report.get('char_count', 0)}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    # Summary
    _section_heading(pdf, "Executive Summary")
    pdf.set_font("Helvetica", "", 10)
    _write_wrapped(pdf, 6, report.get("summary", "No summary available."))

    # Sentiment
    sentiment = report.get("sentiment", {})
    _section_heading(pdf, "Sentiment Analysis (VADER)")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(
        0,
        6,
        f"Overall Label: {_safe_text(sentiment.get('label', 'N/A'))} "
        f"(Compound: {float(sentiment.get('compound', 0.0)):+.3f})",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        6,
        f"Positive: {float(sentiment.get('positive', 0.0)):.3f}   |   "
        f"Neutral: {float(sentiment.get('neutral', 0.0)):.3f}   |   "
        f"Negative: {float(sentiment.get('negative', 0.0)):.3f}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    # Emotions
    emotion = report.get("emotion", {})
    _section_heading(pdf, "Detected Emotions & Confidence Scores")
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(
        0,
        6,
        f"Dominant Emotion: {_safe_text(emotion.get('label', 'N/A'))} "
        f"(Engine: {_safe_text(emotion.get('engine', 'auto'))})",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    detected = emotion.get("detected", [])
    if detected:
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(
            0,
            6,
            f"Detected Categories: {_safe_text(', '.join(detected))}",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )

    scores = emotion.get("scores", {})
    if scores:
        pdf.ln(1)
        pdf.set_font("Helvetica", "", 10)
        for name, val in sorted(scores.items(), key=lambda item: float(item[1]), reverse=True):
            pct = float(val) * 100.0 if float(val) <= 1.0 else float(val)
            pdf.cell(45, 6, f"- {_safe_text(str(name).capitalize())}:", border=0)
            pdf.cell(0, 6, f"{pct:.1f}%", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Recommendations
    recs = report.get("recommendations", [])
    _section_heading(pdf, "Curated Wellness Recommendations")
    pdf.set_font("Helvetica", "", 10)
    if recs:
        for idx, rec in enumerate(recs, start=1):
            _write_wrapped(pdf, 6, f"{idx}. {_safe_text(rec)}")
            pdf.ln(1)
    else:
        pdf.cell(0, 6, "No recommendations available for this entry.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Disclaimer
    _section_heading(pdf, "Non-Clinical Wellness Notice")
    pdf.set_font("Helvetica", "I", 9)
    _write_wrapped(
        pdf,
        5,
        report.get(
            "disclaimer",
            "MoodMentor provides non-clinical wellness reflection tools and does not diagnose medical conditions.",
        ),
    )

    return bytes(pdf.output())


def generate_user_history_pdf(
    username: str,
    entries: list[dict],
    emotion_summary: dict | None = None,
    recommendations: list[dict] | None = None,
    date_range: str = "All Available History",
) -> bytes:
    """Generate a personal multi-entry mood history & analytics PDF report."""
    pdf = _MoodMentorPDF("Personal Wellness & Journal History Report")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, f"MoodMentor Personal Report - {_safe_text(username)}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(
        0,
        6,
        f"Generated At: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.cell(
        0,
        6,
        f"Date Range: {_safe_text(date_range)} | Entries Included: {len(entries)}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    # Emotion Summary
    if emotion_summary:
        _section_heading(pdf, "Emotion Summary")
        pdf.set_font("Helvetica", "", 10)
        top_emo = emotion_summary.get("top_emotion") or "N/A"
        tot = emotion_summary.get("total_analyzed", len(entries))
        pdf.cell(
            0,
            6,
            f"Most Frequent Emotion: {_safe_text(top_emo)} (Total Analyzed: {tot})",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        freqs = emotion_summary.get("emotion_frequencies", {})
        if freqs:
            for emo, cnt in freqs.items():
                pdf.cell(45, 6, f"- {_safe_text(emo)}:")
                pdf.cell(0, 6, f"{cnt} entries", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Recent Analyses History
    _section_heading(pdf, "Journal & Analysis History")
    pdf.set_font("Helvetica", "", 9)
    if entries:
        for idx, row in enumerate(entries[:40], start=1):
            dt_str = _safe_text(str(row.get("created_at", ""))[:19].replace("T", " "))
            emo = _safe_text(row.get("emotion") or "N/A")
            lbl = _safe_text(row.get("label") or "N/A")
            comp = row.get("compound")
            comp_str = f"{float(comp):+.3f}" if comp is not None else "N/A"
            snippet = _safe_text(str(row.get("text") or ""))[:140]
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(
                0,
                5,
                f"{idx}. [{dt_str}] Emotion: {emo} | Sentiment: {lbl} ({comp_str})",
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
            pdf.set_font("Helvetica", "", 9)
            _write_wrapped(pdf, 5, f"   Excerpt: {snippet}")
            pdf.ln(1)
    else:
        pdf.cell(0, 6, "No matching journal entries found for this filter.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Recommendations
    if recommendations:
        _section_heading(pdf, "Recommendation & Feedback Summary")
        pdf.set_font("Helvetica", "", 9)
        for idx, rec in enumerate(recommendations[:25], start=1):
            r_text = _safe_text(rec.get("recommendation_text", ""))
            r_emo = _safe_text(rec.get("associated_emotion", ""))
            fb = _safe_text(rec.get("feedback_status") or "pending").upper()
            _write_wrapped(pdf, 5, f"{idx}. [{r_emo} | {fb}] {r_text}")

    _section_heading(pdf, "Disclaimer")
    pdf.set_font("Helvetica", "I", 9)
    _write_wrapped(
        pdf,
        5,
        "This personal report summarizes self-reflection logs and automated sentiment/emotion estimates. "
        "It does not constitute clinical diagnosis or medical treatment.",
    )

    return bytes(pdf.output())


def generate_admin_summary_pdf(report_data: dict, perf_data: dict | None = None) -> bytes:
    """Generate a privacy-preserving aggregated platform report PDF for administrators."""
    pdf = _MoodMentorPDF("Platform Aggregated Executive Summary")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, "MoodMentor - Platform System Report", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Generated At: {_safe_text(report_data.get('generated_at', ''))}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(
        0,
        6,
        "Privacy Guarantee: Aggregated metrics only. No private journal content included.",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    users = report_data.get("users", {})
    analyses = report_data.get("analyses", {})
    feedback = report_data.get("feedback", {})

    _section_heading(pdf, "Platform Overview Metrics")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Total Registered Users: {users.get('total_registered_users', 0)}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(
        0,
        6,
        f"Active Users (30d): {users.get('active_users', 0)} | Inactive: {users.get('inactive_users', 0)}",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.cell(0, 6, f"Total Text Analyses: {analyses.get('total_analyses', 0)}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(0, 6, f"Total Recommendations Generated: {analyses.get('total_recommendations', 0)}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(
        0,
        6,
        f"Recommendation Acceptance Rate: {feedback.get('acceptance_rate', 0.0):.1f}% "
        f"(Accepted: {feedback.get('accepted', 0)}, Rejected: {feedback.get('rejected', 0)})",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    _section_heading(pdf, "Aggregated Emotion Distribution")
    pdf.set_font("Helvetica", "", 10)
    emo_dist = report_data.get("emotion_distribution", {})
    if emo_dist:
        for emo, cnt in emo_dist.items():
            pdf.cell(50, 6, f"- {_safe_text(emo)}:")
            pdf.cell(0, 6, f"{cnt}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        pdf.cell(0, 6, "No emotion data recorded.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    _section_heading(pdf, "Aggregated Sentiment Distribution")
    pdf.set_font("Helvetica", "", 10)
    sent_dist = report_data.get("sentiment_distribution", {})
    if sent_dist:
        for lbl, cnt in sent_dist.items():
            pdf.cell(50, 6, f"- {_safe_text(lbl)}:")
            pdf.cell(0, 6, f"{cnt}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        pdf.cell(0, 6, "No sentiment data recorded.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    reasons = feedback.get("rejection_reasons", {})
    if reasons:
        _section_heading(pdf, "Aggregated Rejection Reasons")
        pdf.set_font("Helvetica", "", 10)
        for reason, cnt in reasons.items():
            pdf.cell(85, 6, f"- {_safe_text(reason)}:")
            pdf.cell(0, 6, f"{cnt}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    if perf_data:
        _section_heading(pdf, "API Performance Snapshot")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, f"Total Requests (since boot): {perf_data.get('total_requests', 0)}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.cell(
            0,
            6,
            f"Average Response Time: {perf_data.get('average_response_time_ms', 0.0):.2f} ms",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        pdf.cell(
            0,
            6,
            f"P95 Response Time: {perf_data.get('p95_response_time_ms', 0.0):.2f} ms",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        pdf.cell(0, 6, f"Error Rate: {perf_data.get('error_rate', 0.0):.2f}%", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    return bytes(pdf.output())
