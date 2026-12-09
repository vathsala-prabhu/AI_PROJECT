
from backend.services.recommendation import get_recommendation
from backend.services.feedback import (
    submit_feedback,
    get_feedback_summary
)


# Simulated emotion prediction from the existing model
dominant_emotion = "fear"

# Step 1: Get three recommendations
recommendations = get_recommendation(dominant_emotion)

print("\nDetected Emotion:", dominant_emotion)

print("\nRecommended Activities:")

for index, recommendation in enumerate(recommendations, start=1):
    print(f"{index}. {recommendation}")


# Step 2: Collect feedback for each recommendation
print("\nSubmitting User Feedback:")

for index, recommendation in enumerate(recommendations, start=1):

    # Simulated user feedback
    user_feedback = "accept" if index == 1 else "reject"

    result = submit_feedback(
        dominant_emotion,
        recommendation,
        user_feedback
    )

    print(f"Recommendation {index}: {result['message']}")


# Step 3: Display feedback statistics
print("\nFeedback Summary:")
summary = get_feedback_summary()

print("Total Feedback:", summary["total_feedback"])
print("Accepted:", summary["accepted"])
print("Rejected:", summary["rejected"])
print("Acceptance Percentage:", summary["acceptance_percentage"], "%")
