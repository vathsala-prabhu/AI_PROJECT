# MoodMentor 500-Entry Performance Benchmark Report

**Generated:** `2026-12-09T12:02:58.567762+00:00`  
**Target Requirement:** Process 500 text entries in under 2 minutes (`120.0 s`) using real model inference.  
**Result:** **PASSED** (`20.571 s` processing / `26.293 s` including cold model load).

---

## 1. Environment & Model Configuration

| Parameter | Value |
| :--- | :--- |
| Operating System | `Windows 11 (AMD64)` |
| CPU Cores | `12` |
| Python Version | `3.13.0` |
| PyTorch Version | `2.15.0+cpu` |
| Inference Device | `cpu` |
| Emotion Model | Fine-tuned DistilBERT (6-class multi-label, `max_length=128`) |
| Sentiment Engine | VADER (`nltk.sentiment.vader`) |
| Preprocessing | `spaCy` (`en_core_web_sm`) |
| Model Directory | `C:\MoodMentor\backend\models\moodmentor_emotion` |

---

## 2. Benchmark Results Summary

| Metric | Measured Value |
| :--- | :--- |
| Dataset Size | `500` entries (`benchmarks/sample_500_entries.csv`) |
| Failed Entries | `0` |
| Cold Model Loading Time | `5.721 s` |
| Warm 500-Entry Execution Time | `20.571 s` |
| Total Execution Time (incl. model load) | `26.293 s` |
| Average Time per Entry | `41.14 ms` |
| P95 Latency per Entry | `45.81 ms` |
| Throughput | `24.31 entries/sec` |
| Under 2-Minute (`120s`) Target Achieved | **YES** |

---

## 3. Observed Inference Output Distribution

- **Emotions Predicted (DistilBERT):** `{"Joy": 100, "Sadness": 100, "Love": 100, "Anger": 50, "Fear": 100, "Surprise": 50}`
- **Sentiments Predicted (VADER):** `{"Positive": 250, "Negative": 250}`

> All 500 entries were executed end-to-end through real `spaCy` preprocessing, `VADER` polarity scoring, `DistilBERT` PyTorch inference, `get_recommendations`, and report assembly without mocks.
