import io
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from fastapi import HTTPException
from pydantic import ValidationError

from backend.main import (
    AIPlan,
    PlannedAction,
    call_gemini,
    find_action_target,
    requires_confirmation,
)


class FakeControl:
    def __init__(self, label, tag="a", visible=True, role=None):
        self.label = label
        self.tag = tag
        self.visible = visible
        self.role = role

    async def is_visible(self):
        return self.visible

    async def is_disabled(self):
        return False

    async def evaluate(self, script):
        return self.tag if "tagName" in script else self.label

    async def get_attribute(self, name):
        return self.role if name == "role" else None


class FakeControls:
    def __init__(self, controls):
        self.controls = controls

    async def count(self):
        return len(self.controls)

    def nth(self, index):
        return self.controls[index]


class FakePage:
    def __init__(self, controls):
        self.controls = controls

    def locator(self, _selector):
        return FakeControls(self.controls)


class PlanValidationTests(unittest.TestCase):
    def test_rejects_actions_outside_allowlist(self):
        with self.assertRaises(ValidationError):
            AIPlan.model_validate(
                {
                    "intent": "unrestricted",
                    "reply": "No.",
                    "actions": [{"action": "execute_js", "target": "anything"}],
                    "requires_confirmation": False,
                }
            )

    def test_sensitive_target_requires_confirmation_even_if_model_does_not(self):
        plan = AIPlan(
            intent="purchase",
            reply="Please confirm.",
            actions=[PlannedAction(action="click", target="Buy now")],
            requires_confirmation=False,
        )

        self.assertTrue(requires_confirmation(plan))


class TargetValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_visible_exact_link_target_is_resolved_for_navigation(self):
        page = FakePage(
            [
                FakeControl("Support", tag="a"),
                FakeControl("Warranty", tag="a", visible=False),
                FakeControl("Support tools", tag="a"),
            ]
        )
        with patch("backend.main.page", page):
            match = await find_action_target(
                PlannedAction(action="navigate", target="Support")
            )

        self.assertEqual(match.label, "Support")

    async def test_ambiguous_target_is_rejected(self):
        page = FakePage([FakeControl("Support"), FakeControl("Support")])
        with patch("backend.main.page", page):
            with self.assertRaises(HTTPException) as error:
                await find_action_target(
                    PlannedAction(action="navigate", target="Support")
                )

        self.assertEqual(error.exception.status_code, 422)


class GeminiRequestTests(unittest.TestCase):
    def test_uses_current_default_model_and_parses_plan(self):
        response_body = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "intent": "open_warranty_page",
                            "reply": "I can open that page.",
                            "actions": [{"action": "navigate", "target": "Support"}],
                            "requires_confirmation": False,
                        })
                    }]
                }
            }]
        }

        class FakeResponse:
            headers = {"Content-Type": "application/json"}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps(response_body).encode("utf-8")

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("backend.main.urllib.request.urlopen", return_value=FakeResponse()) as urlopen:
                plan = call_gemini("Open warranty", [], {"url": "https://example.com"})

        self.assertEqual(plan.actions[0].target, "Support")
        request = urlopen.call_args.args[0]
        self.assertIn("/gemini-3.8-flash:generateContent", request.full_url)

    def test_provider_error_message_is_included_for_diagnosis(self):
        error_body = io.BytesIO(
            json.dumps({"error": {"message": "Model was not found."}}).encode("utf-8")
        )
        error = HTTPError(
            "https://generativelanguage.googleapis.com/",
            404,
            "Not Found",
            {},
            error_body,
        )

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("backend.main.urllib.request.urlopen", side_effect=error):
                with self.assertRaises(HTTPException) as raised:
                    call_gemini("Open warranty", [], {"url": "https://example.com"})

        self.assertIn("Model was not found.", raised.exception.detail)

    def test_non_json_provider_response_has_actionable_diagnostic(self):
        class FakeResponse:
            headers = {"Content-Type": "text/html"}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b"<html>proxy error</html>"

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("backend.main.urllib.request.urlopen", return_value=FakeResponse()):
                with self.assertRaises(HTTPException) as raised:
                    call_gemini("Hi", [], {"url": "https://example.com"})

        self.assertIn("content type: text/html", raised.exception.detail)

    def test_provider_timeout_is_reported_as_timeout(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("backend.main.urllib.request.urlopen", side_effect=TimeoutError):
                with self.assertRaises(HTTPException) as raised:
                    call_gemini("Hi", [], {"url": "https://example.com"})

        self.assertEqual(raised.exception.status_code, 504)
