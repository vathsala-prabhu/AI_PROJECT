"""500-Entry Performance Benchmark for MoodMentor Analysis Pipeline.

Measures real end-to-end execution across:
Text Validation -> spaCy Preprocessing -> VADER Sentiment -> DistilBERT Emotion Model
-> Recommendation Engine -> Report Generation.

Does NOT mock model inference. Explicitly separates model loading time and
500-entry inference runtime, and reports both alongside the <120s target.
"""

import csv
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
import time

# Force real DistilBERT transformer inference
os.environ["MOODMENTOR_EMOTION_ENGINE"] = "auto"

import torch
from moodmentor import analyze_text, get_model_dir
from backend.services.emotion_model import _load as load_emotion_model
from backend.services.preprocessing import get_nlp
from backend.services.sentiment import get_analyzer


SEED_TEMPLATES = [
    ("joy", "I am feeling wonderfully happy and grateful after finishing my project today with great teamwork."),
    ("sadness", "I feel deeply sad and exhausted tonight because things did not work out the way I hoped."),
    ("love", "Spending time with my family reminded me how much love and appreciation I have in my life."),
    ("anger", "I am honestly furious and frustrated about how poorly that meeting was handled this afternoon."),
    ("fear", "I feel anxious and worried about upcoming deadlines and uncertainty about the next few weeks."),
    ("surprise", "Wait, I am completely shocked and amazed by the unexpected good news that just arrived!"),
    ("joy", "What a peaceful morning walk in the sunshine, I feel energized and proud of my progress."),
    ("sadness", "It has been a lonely and discouraging week, and I miss having my friends nearby."),
    ("fear", "My heart is racing before tomorrow's presentation and I feel nervous about making mistakes."),
    ("love", "Thank you for always supporting me with kindness, I truly cherish our friendship."),
]


def ensure_dataset(dataset_path: Path, count: int = 500) -> list[str]:
    """Generate or load a deterministic 500-entry text dataset CSV."""
    dataset_path.parent.mkdir(parents=True, exist_ok=True)
    if not dataset_path.exists():
        with dataset_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["entry_id", "seed_category", "text"])
            for i in range(count):
                cat, base = SEED_TEMPLATES[i % len(SEED_TEMPLATES)]
                text = f"Entry #{i + 1}: {base}"
                writer.writerow([i + 1, cat, text])

    entries = []
    with dataset_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            entries.append(row["text"])
    return entries[:count]


def run_benchmark():
    root = Path(__file__).resolve().parents[1]
    dataset_path = root / "benchmarks" / "sample_500_entries.csv"
    reports_dir = root / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    entries = ensure_dataset(dataset_path, count=500)
    total_entries = len(entries)

    # Measure model & pipeline cold loading time explicitly
    load_start = time.perf_counter()
    get_analyzer()
    get_nlp()
    loaded_model = load_emotion_model()
    load_elapsed_s = time.perf_counter() - load_start

    if loaded_model is None:
        raise RuntimeError(f"DistilBERT emotion model failed to load from {get_model_dir()}")

    device_used = str(loaded_model[3])

    # Run 500 entries through real MoodMentor pipeline
    failed = []
    emotion_counts = Counter()
    sentiment_counts = Counter()
    latencies_ms = []

    run_start = time.perf_counter()
    for idx, text in enumerate(entries, start=1):
        t0 = time.perf_counter()
        try:
            report = analyze_text(text)
            emo = report["emotion"]["label"]
            sent = report["sentiment"]["label"]
            emotion_counts[emo] += 1
            sentiment_counts[sent] += 1
            if report["emotion"].get("engine") != "transformer":
                failed.append({"index": idx, "error": "Fallback keyword engine used instead of transformer"})
        except Exception as exc:
            failed.append({"index": idx, "error": str(exc)})
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    processing_elapsed_s = time.perf_counter() - run_start
    total_with_load_s = load_elapsed_s + processing_elapsed_s

    avg_ms = (processing_elapsed_s * 1000.0) / total_entries if total_entries else 0.0
    sorted_lat = sorted(latencies_ms)
    p95_ms = sorted_lat[int(len(sorted_lat) * 0.95) - 1] if sorted_lat else 0.0
    throughput = total_entries / processing_elapsed_s if processing_elapsed_s > 0 else 0.0
    target_met = processing_elapsed_s < 120.0 and total_with_load_s < 120.0

    results = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "python_version": sys.version.split()[0],
            "torch_version": torch.__version__,
            "inference_device": device_used,
            "cpu_count": os.cpu_count(),
        },
        "model_configuration": {
            "emotion_model": "Fine-tuned DistilBERT (multi-label, 6 classes)",
            "model_dir": str(get_model_dir()),
            "max_length": 128,
            "sentiment_engine": "VADER (SentimentIntensityAnalyzer)",
            "preprocessing": "spaCy en_core_web_sm",
        },
        "metrics": {
            "dataset_size": total_entries,
            "failed_entries": len(failed),
            "model_loading_time_s": round(load_elapsed_s, 3),
            "processing_time_s": round(processing_elapsed_s, 3),
            "total_time_including_load_s": round(total_with_load_s, 3),
            "avg_time_per_entry_ms": round(avg_ms, 2),
            "p95_time_per_entry_ms": round(p95_ms, 2),
            "throughput_entries_per_sec": round(throughput, 2),
            "target_seconds": 120.0,
            "target_achieved": target_met,
        },
        "emotion_distribution": dict(emotion_counts),
        "sentiment_distribution": dict(sentiment_counts),
        "failures": failed[:20],
    }

    log_path = reports_dir / "benchmark_500.log"
    md_path = reports_dir / "benchmark_report.md"

    log_lines = [
        "=" * 70,
        "MoodMentor 500-Entry Performance Benchmark Log",
        "=" * 70,
        f"Timestamp                     : {results['timestamp']}",
        f"OS / Hardware                 : {results['environment']['os']} | CPUs: {results['environment']['cpu_count']}",
        f"Python / PyTorch              : Python {results['environment']['python_version']} | PyTorch {results['environment']['torch_version']}",
        f"Inference Device              : {device_used}",
        f"Model Directory               : {results['model_configuration']['model_dir']}",
        f"Dataset File                  : {dataset_path} ({total_entries} entries)",
        "-" * 70,
        f"Model Cold-Start Load Time    : {load_elapsed_s:.3f} s (included in total below)",
        f"500-Entry Processing Time     : {processing_elapsed_s:.3f} s",
        f"Total Time (incl. model load) : {total_with_load_s:.3f} s",
        f"Average Time per Entry        : {avg_ms:.2f} ms",
        f"P95 Time per Entry            : {p95_ms:.2f} ms",
        f"Throughput                    : {throughput:.2f} entries/sec",
        f"Failed Entries                : {len(failed)}",
        f"Target (< 120.0 s) Achieved   : {'YES' if target_met else 'NO'}",
        "-" * 70,
        f"Emotion Counts                : {dict(emotion_counts)}",
        f"Sentiment Counts              : {dict(sentiment_counts)}",
        "=" * 70,
    ]
    log_text = "\n".join(log_lines) + "\n"
    log_path.write_text(log_text, encoding="utf-8")

    md_text = f"""# MoodMentor 500-Entry Performance Benchmark Report

**Generated:** `{results['timestamp']}`  
**Target Requirement:** Process 500 text entries in under 2 minutes (`120.0 s`) using real model inference.  
**Result:** **{'PASSED' if target_met else 'FAILED'}** (`{processing_elapsed_s:.3f} s` processing / `{total_with_load_s:.3f} s` including cold model load).

---

## 1. Environment & Model Configuration

| Parameter | Value |
| :--- | :--- |
| Operating System | `{results['environment']['os']}` |
| CPU Cores | `{results['environment']['cpu_count']}` |
| Python Version | `{results['environment']['python_version']}` |
| PyTorch Version | `{results['environment']['torch_version']}` |
| Inference Device | `{device_used}` |
| Emotion Model | Fine-tuned DistilBERT (6-class multi-label, `max_length=128`) |
| Sentiment Engine | VADER (`nltk.sentiment.vader`) |
| Preprocessing | `spaCy` (`en_core_web_sm`) |
| Model Directory | `{results['model_configuration']['model_dir']}` |

---

## 2. Benchmark Results Summary

| Metric | Measured Value |
| :--- | :--- |
| Dataset Size | `{total_entries}` entries (`benchmarks/sample_500_entries.csv`) |
| Failed Entries | `{len(failed)}` |
| Cold Model Loading Time | `{load_elapsed_s:.3f} s` |
| Warm 500-Entry Execution Time | `{processing_elapsed_s:.3f} s` |
| Total Execution Time (incl. model load) | `{total_with_load_s:.3f} s` |
| Average Time per Entry | `{avg_ms:.2f} ms` |
| P95 Latency per Entry | `{p95_ms:.2f} ms` |
| Throughput | `{throughput:.2f} entries/sec` |
| Under 2-Minute (`120s`) Target Achieved | **{'YES' if target_met else 'NO'}** |

---

## 3. Observed Inference Output Distribution

- **Emotions Predicted (DistilBERT):** `{json.dumps(dict(emotion_counts))}`
- **Sentiments Predicted (VADER):** `{json.dumps(dict(sentiment_counts))}`

> All 500 entries were executed end-to-end through real `spaCy` preprocessing, `VADER` polarity scoring, `DistilBERT` PyTorch inference, `get_recommendations`, and report assembly without mocks.
"""
    md_path.write_text(md_text, encoding="utf-8")

    print(log_text)
    if not target_met or failed:
        sys.exit(1)


if __name__ == "__main__":
    run_benchmark()
