# MoodMentor Known Limitations & Scope Notes

1. **Non-Clinical Wellness Scope**:
   - MoodMentor is a personal emotional reflection and awareness assistant. Neither VADER sentiment scores nor DistilBERT emotion predictions constitute psychological, psychiatric, or medical diagnosis or treatment.
   - Crisis helpline notices are keyword-triggered heuristics and cannot replace emergency human intervention.

2. **Model Weights Size & Distribution**:
   - Fine-tuned DistilBERT weights (`backend/models/moodmentor_emotion/model.safetensors`, ~255 MB) are not fetched automatically during `pip install .`. Users must keep the local `moodmentor_emotion` directory alongside the project or configure `MOODMENTOR_MODEL_DIR`.

3. **In-Memory API Performance Telemetry**:
   - Real-time request counts, latencies, P95, and error rates displayed in Admin **API Performance** are gathered in-memory by `PerformanceMetrics` middleware since the latest FastAPI server startup. Restarting the backend resets live counters cleanly rather than fabricating historical telemetry.

4. **Language & Short-Text Constraints**:
   - Both `VADER` and `DistilBERT` (fine-tuned on DAIR-AI English Emotion dataset, `max_length=128` tokens) are optimized for English prose. Non-English entries or texts exceeding 50,000 characters are out of scope.

5. **Single-Node CPU Inference**:
   - Default CPU inference processes ~21–22 entries/second (~46 ms/entry). Heavy concurrent API traffic would benefit from GPU acceleration or dedicated Uvicorn worker scaling.
