"""Smoke test: calls the real Gemini API and uses API credits.

Run it on purpose, from the backend folder: python -m smoke_tests.interviewer_agent [en|he]
The company and the candidate are fictional.
"""
import logging
import sys

from agents.interviewer_agent import generate_interview_plan
from models import InterviewConfig


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    plan = generate_interview_plan(
        InterviewConfig(
            company_name="Bluefern Logistics",
            company_description=(
                "A fictional company that builds delivery-planning software "
                "for small online shops."
            ),
            job_description=(
                "Junior Backend Developer. Build REST APIs in Python, work with "
                "PostgreSQL, write automated tests and join code reviews. "
                "Up to 2 years of experience."
            ),
            resume=(
                "Dana Example. BSc in Computer Science, 2025. "
                "Six-month internship building Flask APIs. "
                "Final project: a recipe-sharing app with FastAPI and SQLite. "
                "Volunteer programming tutor. No PostgreSQL experience yet."
            ),
            language=sys.argv[1] if len(sys.argv) > 1 else "en",
            interview_type="mixed",
            number_of_questions=10
        )
    )

    for question in plan.questions:
        print(f"{question.id}. [{question.topic}] {question.text}")
