"""Command Line Interface (CLI) for MoodMentor."""

import argparse
import json
import os
import sys
from pathlib import Path

from moodmentor import __version__, analyze_text
from backend.services.emotion_model import get_last_load_error, get_model_dir
from backend.services.validation import ValidationError


def _format_human_readable(report: dict) -> str:
    """Format analysis report into readable terminal output."""
    sentiment = report["sentiment"]
    emotion = report["emotion"]
    pre = report["preprocessing"]
    recs = report.get("recommendations", [])

    lines = [
        "=" * 64,
        "  MoodMentor Analysis Report",
        "=" * 64,
        f"Input Text   : {report['original_text']}",
        f"Word Count   : {report['word_count']} ({report['char_count']} chars)",
        f"Cleaned Text : {pre.get('cleaned_text', '')}",
        f"Lemmas       : {', '.join(pre.get('lemmas', [])) or '(none)'}",
        "-" * 64,
        "Sentiment (VADER):",
        f"  Label      : {sentiment['label']}",
        f"  Compound   : {sentiment['compound']:+.4f}",
        (
            f"  Breakdown  : Pos {sentiment['positive']:.3f} | "
            f"Neu {sentiment['neutral']:.3f} | Neg {sentiment['negative']:.3f}"
        ),
        "-" * 64,
        f"Emotion Analysis ({emotion.get('engine', 'unknown')}):",
        f"  Dominant   : {emotion.get('label', 'Unknown')}",
        f"  Detected   : {', '.join(emotion.get('detected', []))}",
    ]

    scores = emotion.get("scores", {})
    if scores:
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        score_str = ", ".join(f"{k}: {v:.2%}" for k, v in sorted_scores)
        lines.append(f"  Confidence : {score_str}")

    lines.append("-" * 64)
    lines.append("Wellness Recommendations (Non-clinical):")
    if recs:
        for idx, rec in enumerate(recs, start=1):
            lines.append(f"  {idx}. {rec}")
    else:
        lines.append("  (No recommendations generated.)")

    if report.get("crisis_escalation"):
        lines.append("-" * 64)
        lines.append(f"SUPPORT NOTICE: {report['crisis_escalation']}")

    lines.append("-" * 64)
    lines.append(f"Note: {report.get('disclaimer', '')}")
    lines.append("=" * 64)
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="moodmentor",
        description="MoodMentor CLI: Sentiment Analysis, Emotion Detection & Wellness Recommendations",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"moodmentor {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Analyze text input for sentiment, emotions, and wellness recommendations.",
    )
    analyze_parser.add_argument(
        "--text",
        "-t",
        type=str,
        default=None,
        help="Text string to analyze.",
    )
    analyze_parser.add_argument(
        "--file",
        "-f",
        type=str,
        default=None,
        help="Path to a UTF-8 text file to analyze.",
    )
    analyze_parser.add_argument(
        "--engine",
        choices=["auto", "transformer", "keyword"],
        default="auto",
        help="Emotion detection engine ('auto' uses DistilBERT if available, 'transformer' requires DistilBERT, 'keyword' uses lexicon fallback).",
    )
    analyze_parser.add_argument(
        "--model-dir",
        type=str,
        default=None,
        help="Optional path to the DistilBERT emotion model directory.",
    )
    analyze_parser.add_argument(
        "--count",
        "-c",
        type=int,
        default=3,
        help="Maximum number of wellness recommendations to return (default: 3).",
    )
    analyze_parser.add_argument(
        "--json",
        action="store_true",
        help="Output the complete analysis report as formatted JSON.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command != "analyze":
        parser.print_help()
        return 1

    # Resolve model directory override if provided
    if args.model_dir:
        os.environ["MOODMENTOR_MODEL_DIR"] = str(Path(args.model_dir).expanduser().resolve())

    # Validate engine choice & model availability
    if args.engine == "keyword":
        os.environ["MOODMENTOR_EMOTION_ENGINE"] = "keyword"
    else:
        os.environ["MOODMENTOR_EMOTION_ENGINE"] = "auto"

    if args.count < 0 or args.count > 10:
        print("Error: --count must be between 0 and 10.", file=sys.stderr)
        return 2

    # Obtain text from --text or --file
    raw_text = args.text
    if args.file is not None:
        if raw_text is not None:
            print("Error: Provide either --text or --file, not both.", file=sys.stderr)
            return 2
        file_path = Path(args.file)
        if not file_path.is_file():
            print(f"Error: Input file not found: {file_path}", file=sys.stderr)
            return 2
        try:
            raw_text = file_path.read_text(encoding="utf-8")
        except Exception as exc:
            print(f"Error reading file '{file_path}': {exc}", file=sys.stderr)
            return 2

    if raw_text is None:
        print("Error: Text input is required. Use --text \"Your text here\" or --file path.txt.", file=sys.stderr)
        return 2

    # Explicitly validate model presence if transformer engine is strictly requested
    if args.engine == "transformer":
        model_dir = get_model_dir()
        if not (model_dir / "config.json").exists():
            print(
                f"Error: DistilBERT model files missing at '{model_dir}'. "
                "Ensure 'backend/models/moodmentor_emotion' is present or pass --model-dir / set MOODMENTOR_MODEL_DIR.",
                file=sys.stderr,
            )
            return 3

    try:
        report = analyze_text(raw_text, recommendation_count=args.count)
    except ValidationError as exc:
        print(f"Validation Error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Analysis Error: {exc}", file=sys.stderr)
        return 1

    # Check if transformer was strictly requested but failed to load
    if args.engine == "transformer" and report.get("emotion", {}).get("engine") != "transformer":
        load_err = get_last_load_error() or "Unknown model loading failure."
        print(f"Model Error: Failed to run transformer emotion model. {load_err}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(_format_human_readable(report))

    return 0


if __name__ == "__main__":
    sys.exit(main())
