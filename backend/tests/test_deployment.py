"""Tests for the public demo: access, isolation, limits, expiry and static files.

Run with: python -m unittest -v tests.test_deployment
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx2
from fastapi.testclient import TestClient
from google import genai
from google.genai import types

import main
from api import access, routes
from core import llm_client
from core.limits import LimitError, RateLimiter
from core.settings import SettingsError, load_settings
from models import InterviewPlan
from services.interview_orchestrator import InterviewOrchestrator
from services.interview_session import SessionNotFoundError
from tests.test_interviewer_agent import make_config, make_questions

ORIGIN = "https://demo.example"
CODE = "a-fake-access-code"
PRODUCTION = {
    "APP_ENV": "production",
    "GEMINI_API_KEY": "fake-gemini-key",
    "DEMO_ACCESS_CODE": CODE,
    "RENDER_EXTERNAL_URL": ORIGIN,
}


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class SettingsTests(unittest.TestCase):
    def test_local_needs_no_configuration(self):
        settings = load_settings({})
        self.assertFalse(settings.production)
        self.assertIn("http://localhost:5173", settings.allowed_origins)

    def test_production_fails_closed(self):
        self.assertEqual(load_settings(PRODUCTION).allowed_origins, (ORIGIN,))

        for changes in (
            {"GEMINI_API_KEY": ""},
            {"DEMO_ACCESS_CODE": ""},
            {"DEMO_ACCESS_CODE": "short"},
            {"RENDER_EXTERNAL_URL": ""},
            {"ALLOWED_ORIGINS": "http://demo.example"},
            {"ALLOWED_ORIGINS": "*"},
            {"APP_ENV": "prodution"},
            {"MODEL_CALLS_PER_DAY": "0"},
            {"MAX_SESSIONS": "many"},
        ):
            with self.subTest(changes), self.assertRaises(SettingsError) as caught:
                load_settings({**PRODUCTION, **changes})
            self.assertNotIn("fake", str(caught.exception))

    def test_secrets_are_not_printed(self):
        self.assertNotIn("fake", repr(load_settings(PRODUCTION)))


class DemoTestCase(unittest.TestCase):
    def setUp(self):
        self.orchestrator = InterviewOrchestrator()
        plan = patch(
            "services.interview_orchestrator.generate_interview_plan",
            side_effect=lambda config: InterviewPlan(
                questions=make_questions(config.number_of_questions)
            ),
        )
        for patcher in (
            patch.object(routes, "orchestrator", self.orchestrator), plan
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def make_app(self, **env):
        return main.create_app(load_settings({**PRODUCTION, **env}))

    def visitor(self, app, code=CODE):
        """A separate browser. With a code, it has already entered the demo."""
        client = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
        if code:
            response = client.post("/api/access", json={"code": code})
            self.assertEqual(response.status_code, 200, response.text)
        return client

    def create(self, client):
        return client.post("/api/interviews", json=make_config().model_dump())

    def assert_error(self, response, status, code):
        self.assertEqual(
            (response.status_code, response.json()["code"]), (status, code)
        )


class AccessTests(DemoTestCase):
    def interview_requests(self, session_id):
        base = f"/api/interviews/{session_id}"
        return [
            ("GET", base, None),
            ("GET", f"{base}/report", None),
            ("POST", f"{base}/answer", {"question_id": 1, "answer": "Hi"}),
            ("POST", f"{base}/skip", {"question_id": 1}),
            ("POST", f"{base}/resume", None),
            ("POST", f"{base}/continue", None),
            ("DELETE", base, None),
        ]

    def test_every_interview_endpoint_needs_access(self):
        app = self.make_app()
        session_id = self.create(self.visitor(app)).json()["session_id"]
        stranger = self.visitor(app, code=None)

        self.assert_error(self.create(stranger), 401, "access_required")
        for method, url, body in self.interview_requests(session_id):
            with self.subTest(method=method, url=url):
                self.assert_error(
                    stranger.request(method, url, json=body), 401, "access_required"
                )

        stranger.cookies.set(access.COOKIE, "invented")
        self.assert_error(self.create(stranger), 401, "access_required")

    def test_the_list_above_is_complete(self):
        tested = {
            (method, url) for method, url, _ in
            self.interview_requests("{session_id}")
        } | {("POST", "/api/interviews")}
        existing = {
            (method, route.path) for route in routes.router.routes
            for method in route.methods if route.path != "/health"
        }
        self.assertEqual(tested, existing)

    def test_visitors_cannot_use_each_others_interviews(self):
        app = self.make_app()
        owner, other = self.visitor(app), self.visitor(app)
        session_id = self.create(owner).json()["session_id"]

        for method, url, body in self.interview_requests(session_id):
            with self.subTest(method=method, url=url):
                self.assert_error(
                    other.request(method, url, json=body), 404, "session_not_found"
                )

        state = owner.get(f"/api/interviews/{session_id}").json()
        self.assertEqual(state["current_question"]["id"], 1)

    def test_code_and_cookie(self):
        client = self.visitor(self.make_app(), code=None)
        self.assertEqual(client.get("/api/access").json(), {"granted": False})

        wrong = client.post("/api/access", json={"code": "wrong"})
        self.assert_error(wrong, 403, "wrong_code")
        self.assertNotIn("set-cookie", wrong.headers)

        right = client.post("/api/access", json={"code": f" {CODE} "})
        cookie = right.headers["set-cookie"]
        for part in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api"):
            self.assertIn(part, cookie)
        self.assertNotIn(CODE, cookie)
        self.assertEqual(client.get("/api/access").json(), {"granted": True})

    def test_wrong_codes_are_limited(self):
        client = self.visitor(self.make_app(), code=None)
        for _ in range(access.WRONG_CODES_PER_MINUTE):
            response = client.post("/api/access", json={"code": "wrong"})
            self.assert_error(response, 403, "wrong_code")
        response = client.post("/api/access", json={"code": "wrong"})
        self.assert_error(response, 429, "limit_reached")

    def test_access_ends(self):
        clock = Clock()
        gate = access.DemoGate(load_settings(PRODUCTION), clock)
        token = gate.enter(CODE)
        request = type("Request", (), {"cookies": {access.COOKIE: token}})
        self.assertIsNotNone(gate.find_visitor(request))
        clock.now += access.VISIT_SECONDS
        self.assertIsNone(gate.find_visitor(request))

    def test_other_origins_are_refused(self):
        client = self.visitor(self.make_app())
        for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}):
            response = client.post(
                "/api/interviews", json=make_config().model_dump(), headers=headers
            )
            self.assert_error(response, 403, "origin_not_allowed")

        del client.headers["Origin"]
        self.assert_error(self.create(client), 403, "origin_not_allowed")
        self.assertEqual(self.orchestrator._sessions, {})

    def test_local_development_has_no_gate(self):
        client = TestClient(main.create_app(load_settings({})))
        self.assertEqual(client.get("/api/access").json(), {"granted": True})
        self.assertEqual(self.create(client).status_code, 201)


class LimitTests(DemoTestCase):
    def test_requests_per_minute(self):
        app = self.make_app(REQUESTS_PER_MINUTE="3")
        client, other = self.visitor(app), self.visitor(app)
        for _ in range(3):
            self.assertEqual(client.get("/api/interviews/x").status_code, 404)
        self.assert_error(client.get("/api/interviews/x"), 429, "limit_reached")
        self.assertEqual(other.get("/api/interviews/x").status_code, 404)

    def test_new_interviews(self):
        app = self.make_app(INTERVIEWS_PER_HOUR="1", INTERVIEWS_PER_DAY="2")
        first, second, third = (self.visitor(app) for _ in range(3))
        self.assertEqual(self.create(first).status_code, 201)
        self.assertIn("last hour", self.create(first).json()["message"])
        self.assertEqual(self.create(second).status_code, 201)
        self.assertIn("for today", self.create(third).json()["message"])

    def test_open_interviews(self):
        self.orchestrator._max_sessions = 1
        client = self.visitor(self.make_app())
        session_id = self.create(client).json()["session_id"]
        self.assert_error(self.create(client), 429, "limit_reached")

        client.delete(f"/api/interviews/{session_id}")
        self.assertEqual(self.create(client).status_code, 201)

    def test_input_size(self):
        client = self.visitor(self.make_app(MAX_REQUEST_BYTES="30000"))
        config = make_config().model_dump()

        response = client.post(
            "/api/interviews", json={**config, "resume": "x" * 20001}
        )
        self.assert_error(response, 422, "validation_error")
        self.assertEqual(response.json()["invalid_fields"], ["resume"])

        response = client.post(
            "/api/interviews", json={**config, "resume": "x" * 40000}
        )
        self.assert_error(response, 413, "too_large")

        response = client.post("/api/interviews", content=iter([b"{}"]))
        self.assertEqual(response.status_code, 411)

    def test_limiter_forgets_old_events(self):
        clock = Clock()
        limiter = RateLimiter(1, 60, clock)
        self.assertEqual([limiter.allow("a"), limiter.allow("a")], [True, False])
        clock.now += 60
        self.assertTrue(limiter.allow("b"))
        self.assertEqual(list(limiter._events), ["b"])
        self.assertTrue(limiter.allow("a"))


class ExpiryTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.orchestrator = InterviewOrchestrator(1, 100, self.clock)
        self.id = self.orchestrator.create_session(make_config())

    def test_unused_interviews_are_deleted(self):
        self.clock.now += 100
        self.orchestrator.get_view(self.id)  # This counts as use.
        self.clock.now += 100
        self.orchestrator.delete_expired()
        self.assertIn(self.id, self.orchestrator._sessions)

        self.clock.now += 101
        with self.assertRaises(SessionNotFoundError):
            self.orchestrator.get_view(self.id)
        self.orchestrator.delete_expired()
        self.assertEqual(self.orchestrator._sessions, {})

    def test_expired_interviews_make_room(self):
        with self.assertRaises(LimitError):
            self.orchestrator.create_session(make_config())
        self.clock.now += 101
        self.orchestrator.create_session(make_config())

    def test_an_interview_is_kept_while_it_is_processed(self):
        with self.orchestrator._locked(self.id):
            self.clock.now += 101
            self.orchestrator.delete_expired()
            self.assertIn(self.id, self.orchestrator._sessions)


class ModelLimitTests(unittest.TestCase):
    """The real SDK with a fake network, because the SDK makes the retries."""

    def setUp(self):
        self.status = 200
        self.sent = 0

        def reply(request):
            self.sent += 1
            text = {"candidates": [{"content": {"parts": [{"text": "Hi"}]}}]}
            return httpx2.Response(self.status, json=text)

        client = genai.Client(api_key="fake", http_options=types.HttpOptions(
            client_args={
                "transport": httpx2.MockTransport(reply),
                **llm_client.client._api_client._http_options.client_args,
            },
            retry_options=types.HttpRetryOptions(
                attempts=3, initial_delay=0.001, max_delay=0.001
            ),
        ))
        self.replace("client", client)

    def replace(self, name, value):
        patcher = patch.object(llm_client, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_every_attempt_counts(self):
        self.replace("model_calls", RateLimiter(4, 60))
        self.assertEqual(llm_client.generate_response("Hello"), "Hi")

        self.status = 503
        with self.assertRaises(llm_client.LLMError) as caught:
            llm_client.generate_response("Hello")
        self.assertNotIsInstance(caught.exception, LimitError)
        self.assertEqual(self.sent, 4)  # 1 + 3 attempts

        with self.assertRaises(llm_client.ModelLimitError):
            llm_client.generate_response("Hello")
        self.assertEqual(self.sent, 4)

    def test_concurrent_calls_are_limited(self):
        self.replace("SLOT_TIMEOUT", 0.01)
        slots = llm_client.BoundedSemaphore(1)
        self.replace("model_slots", slots)

        with slots, self.assertRaises(llm_client.ModelLimitError):
            llm_client.generate_response("Hello")
        self.assertEqual(self.sent, 0)
        self.assertEqual(llm_client.generate_response("Hello"), "Hi")

    def test_the_user_sees_a_clear_message(self):
        self.replace("model_calls", RateLimiter(0, 60))
        with patch.object(routes, "orchestrator", InterviewOrchestrator()):
            response = TestClient(main.app).post(
                "/api/interviews", json=make_config().model_dump()
            )
            self.assertEqual(routes.orchestrator._sessions, {})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["code"], "limit_reached")
        self.assertIn("tomorrow", response.json()["message"])


class FrontendTests(DemoTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "assets").mkdir()
        (root / "index.html").write_text("<title>InterviewCoach</title>")
        (root / "assets" / "app.js").write_text("run()")
        self.client = self.visitor(self.make_app(FRONTEND_DIR=str(root)), code=None)

    def test_page_and_assets_are_public(self):
        page = self.client.get("/")
        self.assertIn("InterviewCoach", page.text)
        self.assertEqual(page.headers["cache-control"], "no-store")
        self.assertIn("default-src 'self'", page.headers["content-security-policy"])

        asset = self.client.get("/assets/app.js")
        self.assertEqual(asset.text, "run()")
        self.assertIn("immutable", asset.headers["cache-control"])

    def test_unknown_urls_are_json_errors(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        for url in ("/nope", "/assets/nope.js", "/docs", "/openapi.json",
                    "/../main.py", "/%2e%2e/main.py"):
            self.assert_error(self.client.get(url), 404, "http_error")

        self.client.post("/api/access", json={"code": CODE})
        self.assert_error(self.client.get("/api/nope"), 404, "http_error")


if __name__ == "__main__":
    unittest.main()
