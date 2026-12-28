"""Smoke test: calls the real Gemini API and uses API credits.

Run it on purpose, from the backend folder: python -m smoke_tests.coach_agent [en|he]
The job and the candidate are fictional. The answers contain deliberate
speech-to-text errors, and the current answer is incomplete.
"""
import logging
import sys

from agents.coach_agent import analyze_answer, describe_missing_details
from models import AnsweredQuestion, CoachContext, Question

# (topic, question, answer) for the previous and the current question.
CONVERSATIONS = {
    "en": [
        (
            "Final project",
            "What did you build for your final project?",
            "I built a recipe sharing app with fast a p i and sequel light, "
            "I did the back end by myself."
        ),
        (
            "Databases",
            "How would you speed up a slow database query?",
            "So um I would add an index, an index makes every query faster. "
            "In my project the search was slow and I, I fixed it."
        ),
    ],
    "he": [
        (
            "פרויקט גמר",
            "מה בנית בפרויקט הגמר שלך?",
            "בניתי אפליקציה לשיתוף מתכונים עם פאסט איי פי איי ואס קיו לייט, "
            "את צד השרת עשיתי לבד."
        ),
        (
            "מסדי נתונים",
            "מה היה עוזר לך לשפר שאילתה איטית במסד נתונים?",
            "אז אמ הייתי מוסיף אינדקס, אינדקס מזרז כל שאילתה. "
            "בפרויקט שלי החיפוש היה איטי ואני אני תיקנתי את זה."
        ),
    ],
}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    language = sys.argv[1] if len(sys.argv) > 1 else "en"

    previous, current = [
        AnsweredQuestion(
            question=Question(id=number, topic=topic, text=question),
            answer=answer
        )
        for number, (topic, question, answer)
        in enumerate(CONVERSATIONS[language], start=1)
    ]

    analysis = analyze_answer(
        CoachContext(
            job_description=(
                "Junior Backend Developer. Build REST APIs in Python, work with "
                "PostgreSQL and write automated tests."
            ),
            language=language,
            interview_type="technical"
        ),
        current,
        [previous]
    )

    print(analysis.model_dump_json(indent=2))

    for line in describe_missing_details(analysis, language):
        print(line)
