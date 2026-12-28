"""End-to-end smoke test: calls the real Gemini API and uses API credits.

Run it on purpose, from the backend folder: python -m smoke_tests.interview [en|he]

The job and the candidate are fictional. To limit the cost, the first
ANSWERED_QUESTIONS questions get a prepared answer and the rest are skipped.
Expect 4 to 14 requests, plus any retries made by the SDK.

The prepared answer suggests an index in theory and separately says that a slow
search was fixed. A follow-up must not assume that an index fixed it.
"""
import logging
import sys

from services.interview_orchestrator import InterviewOrchestrator
from services.interview_session import SessionStatus
from models import InterviewConfig

ANSWERED_QUESTIONS = 3

ANSWERS = {
    "en": (
        "For a slow query I would add an index, an index makes every query "
        "faster. In my project the search was slow and I fixed it."
    ),
    "he": (
        "בשאילתה איטית הייתי מוסיף אינדקס, אינדקס מזרז כל שאילתה. "
        "בפרויקט שלי החיפוש היה איטי ואני תיקנתי את זה."
    ),
}

FOLLOW_UP_ANSWERS = {
    "en": "I changed the search to load only twenty results at a time.",
    "he": "שיניתי את החיפוש כך שיטען רק עשרים תוצאות בכל פעם.",
}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    language = sys.argv[1] if len(sys.argv) > 1 else "en"
    orchestrator = InterviewOrchestrator()

    session_id = orchestrator.create_session(
        InterviewConfig(
            company_name="Bluefern Logistics",
            company_description=(
                "A fictional company that builds delivery-planning software "
                "for small online shops."
            ),
            job_description=(
                "Junior Backend Developer. Build REST APIs in Python, work with "
                "PostgreSQL, improve slow queries and write automated tests."
            ),
            resume=(
                "Dana Example. BSc in Computer Science, 2025. "
                "Final project: a recipe-sharing app with FastAPI and SQLite."
            ),
            language=language,
            interview_type="technical",
            number_of_questions=10
        )
    )

    view = orchestrator.start(session_id)

    while view.status != SessionStatus.COMPLETED:
        question = view.current_question
        kind = "FOLLOW-UP" if question.is_follow_up else "QUESTION"
        print(f"\n{kind} {question.id} [{question.topic}] {question.text}")

        if question.is_follow_up:
            answer = FOLLOW_UP_ANSWERS[language]
        elif view.completed_questions < ANSWERED_QUESTIONS:
            answer = ANSWERS[language]
        else:
            print("(skipped)")
            view = orchestrator.skip_question(session_id, question.id)
            continue

        print(f"ANSWER: {answer}")
        view = orchestrator.submit_answer(session_id, question.id, answer)

    print(f"\n{view.model_dump_json(indent=2)}")

    for question_id, analysis in orchestrator.get_analyses(session_id).items():
        print(f"\nCOACH ANALYSIS {question_id}:")
        print(analysis.model_dump_json(indent=2))
