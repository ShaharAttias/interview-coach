"""Automated tests. Gemini is always mocked.

Run from the backend folder: .venv/bin/python -m unittest
"""
import os

# This runs before any test module is imported, so the real key is never used:
# load_dotenv() does not replace variables that already exist.
os.environ["GEMINI_API_KEY"] = "fake-key-for-tests"
os.environ["APP_ENV"] = "local"
