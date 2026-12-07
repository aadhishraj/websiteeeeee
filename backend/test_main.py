import io
import json
import os
import tempfile
import unittest
from contextlib import nullcontext
from unittest.mock import AsyncMock, patch
from urllib.error import HTTPError, URLError
from pathlib import Path
from time import monotonic

from fastapi import HTTPException
from pydantic import ValidationError
from playwright.async_api import Error as PlaywrightError

from backend.ai_engine import generate_gemini_json, generate_ollama_json
from backend.browser_engine import (
    guard_browser_request,
    guard_browser_websocket,
    is_public_hostname,
    origin_for_url,
    redact_sensitive_page_text,
    validate_public_url,
)
from backend.database import list_audit_events, record_audit_event
from backend.main import (
    AIPlan,
    BrowserInteraction,
    BrowserRequest,
    ConfirmationRequest,
    ProductExtraction,
    PlannedAction,
    VerificationCheck,
    WorkflowStep,
    call_gemini,
    build_product_comparison,
    compare_products,
    choose_cookie_consent,
    execute_steps,
    find_action_target,
    investigate_demo_payment,
    is_payment_failure_question,
    pending_plans,
    requires_confirmation,
    run_workflow,
    browser_interact,
    confirm_ai_plan,
    load_browser,
    revoke_browser_permission,
    verify_step,
)
from backend.permissions import (
    cookie_consent_options,
    plan_requires_confirmation,
)
from backend.schemas import (
    CookieConsentRequest,
    PendingCookieConsent,
    PendingWorkflow,
    SitePermissionRequest,
)
from backend.workflow_engine import pending_cookie_consents, resolve_cookie_consent


class FakeControl:
    def __init__(self, label, tag="a", visible=True, role=None, is_submit=False, sensitive_form_fields=False):
        self.label = label
        self.tag = tag
        self.visible = visible
        self.role = role
        self.is_submit = is_submit
        self.sensitive_form_fields = sensitive_form_fields
        self.click_count = 0

    async def is_visible(self):
        return self.visible

    async def is_disabled(self):
        return False

    async def evaluate(self, script):
        if "element.form" in script:
            return {
                "tag": self.tag,
                "type": "submit" if self.is_submit else "",
                "role": self.role or "",
                "label": self.label,
                "href": "",
                "form_action": "",
                "has_form": self.is_submit or self.sensitive_form_fields,
                "submits_form": self.is_submit,
                "sensitive_form_fields": self.sensitive_form_fields,
            }
        return self.tag if "tagName" in script else self.label

    async def get_attribute(self, name):
        return self.role if name == "role" else None

    async def click(self, **_kwargs):
        self.click_count += 1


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
        self.url = "https://example.com/"

    def locator(self, _selector):
        return FakeControls(self.controls)


def make_step(label="Open Support", action="navigate", target="Support", kind="title_contains", expected="Support"):
    return WorkflowStep(
        label=label,
        action=action,
        target=target,
        verification=[VerificationCheck(kind=kind, expected=expected)],
    )


def make_product(name, price, rating, feature):
    return {
        "name": {"value": name, "evidence": name},
        "price": {"value": price, "evidence": price},
        "material": {"value": "", "evidence": ""},
        "rating": {"value": rating, "evidence": rating},
        "features": [{"value": feature, "evidence": feature}],
        "specifications": [],
    }


class WorkflowFakePage:
    def __init__(self, title="Support"):
        self.url = "https://example.com/support"
        self.title_text = title

    async def title(self):
        return self.title_text

    async def wait_for_load_state(self, *_args, **_kwargs):
        return None

    async def wait_for_timeout(self, *_args, **_kwargs):
        return None


class ClickableFakeControl:
    async def click(self, **_kwargs):
        return None

    async def evaluate(self, _script):
        return {
            "tag": "a",
            "type": "",
            "role": "link",
            "label": "Support",
            "href": "https://example.com/support",
            "form_action": "",
            "has_form": False,
            "submits_form": False,
            "sensitive_form_fields": False,
        }


class CookieOverlayFakeControl(FakeControl):
    async def evaluate(self, script):
        if "elementFromPoint" in script:
            return {
                "kind": "cookie_consent",
                "controls": [
                    "Accept all cookies",
                    "Reject optional cookies",
                    "Cookie settings",
                ],
            }
        return await super().evaluate(script)


class FakeRequest:
    def __init__(self, url, navigation=True, parent_frame=None):
        self.url = url
        self._navigation = navigation
        self.frame = type("Frame", (), {"parent_frame": parent_frame})()

    def is_navigation_request(self):
        return self._navigation


class FakeRoute:
    def __init__(self, request):
        self.request = request
        self.aborted = False
        self.continued = False

    async def abort(self):
        self.aborted = True

    async def continue_(self):
        self.continued = True


class FakeWebSocketRoute:
    def __init__(self, url):
        self.url = url
        self.closed = None
        self.connected = False

    async def close(self, *, code=None, reason=None):
        self.closed = (code, reason)

    async def connect_to_server(self):
        self.connected = True


class PlanValidationTests(unittest.TestCase):
    def test_rejects_actions_outside_allowlist(self):
        with self.assertRaises(ValidationError):
            AIPlan.model_validate(
                {
                    "intent": "unrestricted",
                    "reply": "No.",
                    "steps": [{
                        "label": "Run code",
                        "action": "execute_js",
                        "target": "anything",
                        "verification": [{"kind": "text_visible", "expected": "done"}],
                    }],
                    "requires_confirmation": False,
                }
            )

    def test_sensitive_target_requires_confirmation_even_if_model_does_not(self):
        plan = AIPlan(
            intent="purchase",
            reply="Please confirm.",
            steps=[make_step("Buy now", "click", "Buy now")],
            requires_confirmation=False,
        )

        self.assertTrue(requires_confirmation(plan))

    def test_workflow_steps_require_at_least_one_verification_check(self):
        with self.assertRaises(ValidationError):
            WorkflowStep(
                label="Open support",
                action="click",
                target="Support",
                verification=[],
            )


class URLSecurityTests(unittest.TestCase):
    def test_rejects_private_urls_and_embedded_credentials(self):
        for value in ("http://127.0.0.1", "http://10.0.0.1", "https://user:pass@example.com"):
            with self.subTest(value=value), self.assertRaises(HTTPException):
                validate_public_url(value)

    def test_rejects_non_http_schemes_and_normalizes_site_origins(self):
        with self.assertRaises(HTTPException):
            validate_public_url("file:///C:/Windows/win.ini")
        self.assertEqual(origin_for_url("https://Example.com:443/path"), "https://example.com")
        self.assertEqual(origin_for_url("http://[2001:4860:4860::8888]:8080/"), "http://[2001:4860:4860::8888]:8080")

    def test_hostname_is_rejected_if_any_resolved_address_is_private(self):
        addresses = [
            (None, None, None, None, ("8.8.8.8", 0)),
            (None, None, None, None, ("10.0.0.8", 0)),
        ]
        with patch("backend.browser_engine.socket.getaddrinfo", return_value=addresses):
            self.assertFalse(is_public_hostname("mixed.example"))

    def test_redacts_sensitive_page_values_without_removing_prices(self):
        text = "Password: abc123 CVV: 987 Card: 4111 1111 1111 1111 Shoes $129.99"
        redacted = redact_sensitive_page_text(text)

        self.assertNotIn("abc123", redacted)
        self.assertNotIn("987", redacted)
        self.assertNotIn("4111 1111 1111 1111", redacted)
        self.assertIn("$129.99", redacted)


class SitePermissionGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_unapproved_top_level_site_navigation_is_aborted(self):
        route = FakeRoute(FakeRequest("https://outside.example/page"))
        with patch("backend.browser_engine.is_public_hostname", return_value=True):
            with patch("backend.browser_engine.approved_origins", set()):
                await guard_browser_request(route)

        self.assertTrue(route.aborted)
        self.assertFalse(route.continued)

    async def test_explicitly_approved_top_level_site_navigation_is_allowed(self):
        route = FakeRoute(FakeRequest("https://approved.example/page"))
        with patch("backend.browser_engine.is_public_hostname", return_value=True):
            with patch("backend.browser_engine.approved_origins", {"https://approved.example"}):
                await guard_browser_request(route)

        self.assertTrue(route.continued)
        self.assertFalse(route.aborted)

    async def test_private_websocket_destinations_are_blocked(self):
        route = FakeWebSocketRoute("ws://127.0.0.1/socket")

        await guard_browser_websocket(route)

        self.assertIsNotNone(route.closed)
        self.assertFalse(route.connected)

    async def test_public_websocket_destinations_are_allowed(self):
        route = FakeWebSocketRoute("wss://public.example/socket")
        with patch("backend.browser_engine.validate_public_url"):
            await guard_browser_websocket(route)

        self.assertIsNone(route.closed)
        self.assertTrue(route.connected)

    async def test_loading_a_site_grants_origin_and_revoke_removes_it(self):
        from types import SimpleNamespace

        with tempfile.TemporaryDirectory() as directory:
            page = SimpleNamespace(goto=AsyncMock(), wait_for_timeout=AsyncMock())
            with patch("backend.database.DEMO_DB_PATH", Path(directory) / "permissions.sqlite3"):
                with patch("backend.browser_engine.browser", object()):
                    with patch("backend.browser_engine.context", object()):
                        with patch("backend.browser_engine.page", page):
                            with patch("backend.browser_engine.approved_origins", set()) as origins:
                                with patch(
                                    "backend.main.validate_public_url",
                                    return_value="https://approved.example/start",
                                ):
                                    with patch(
                                        "backend.main.capture_page",
                                        new=AsyncMock(return_value={"loaded": True}),
                                    ):
                                        with patch(
                                            "backend.browser_engine.reset_browser_context",
                                            new=AsyncMock(),
                                        ):
                                            await load_browser(BrowserRequest(url="approved.example/start"))
                                            self.assertIn("https://approved.example", origins)
                                            response = await revoke_browser_permission(
                                                SitePermissionRequest(origin="https://approved.example")
                                            )
                                            events = list_audit_events()

            self.assertEqual(response["origins"], [])
            self.assertIn("revoked", [event["outcome"] for event in events])


class TargetValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_visible_exact_link_target_is_resolved_for_navigation(self):
        page = FakePage(
            [
                FakeControl("Support", tag="a"),
                FakeControl("Warranty", tag="a", visible=False),
                FakeControl("Support tools", tag="a"),
            ]
        )
        with patch("backend.browser_engine.page", page), patch(
            "backend.browser_engine.approved_origins", {"https://example.com"}
        ):
            match = await find_action_target(PlannedAction(action="navigate", target="Support"))

        self.assertEqual(match.label, "Support")

    async def test_ambiguous_target_is_rejected(self):
        page = FakePage([FakeControl("Support"), FakeControl("Support")])
        with patch("backend.browser_engine.page", page), patch(
            "backend.browser_engine.approved_origins", {"https://example.com"}
        ):
            with self.assertRaises(HTTPException) as error:
                await find_action_target(
                    PlannedAction(action="navigate", target="Support")
                )

        self.assertEqual(error.exception.status_code, 422)


class WorkflowExecutionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        pending_cookie_consents.clear()
        self.addCleanup(pending_cookie_consents.clear)
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)
        database_patcher = patch(
            "backend.database.DEMO_DB_PATH",
            Path(self.temp_directory.name) / "audit-tests.sqlite3",
        )
        database_patcher.start()
        self.addCleanup(database_patcher.stop)
        origin_patcher = patch(
            "backend.browser_engine.approved_origins",
            {"https://example.com"},
        )
        origin_patcher.start()
        self.addCleanup(origin_patcher.stop)

    async def test_expected_text_containing_failure_word_can_still_verify(self):
        page = WorkflowFakePage(title="Not verified yet")
        with patch("backend.browser_engine.page", page):
            verified, _evidence = await verify_step([
                VerificationCheck(kind="title_contains", expected="not verified"),
            ])

        self.assertTrue(verified)

    async def test_step_is_marked_verified_only_when_postcondition_matches(self):
        page = WorkflowFakePage()
        with patch("backend.browser_engine.page", page), patch("backend.browser_engine.context", None):
            with patch("backend.permissions.find_action_target", new=AsyncMock(return_value=ClickableFakeControl())):
                results, error = await execute_steps([make_step()])

        self.assertIsNone(error)
        self.assertEqual(results[0]["status"], "verified")

    async def test_failed_verification_stops_remaining_steps(self):
        page = WorkflowFakePage(title="Support")
        steps = [
            make_step(expected="Warranty"),
            make_step("Open Warranty", target="Warranty", expected="Warranty"),
        ]
        with patch("backend.browser_engine.page", page), patch("backend.browser_engine.context", None):
            with patch("backend.permissions.find_action_target", new=AsyncMock(return_value=ClickableFakeControl())):
                results, error = await execute_steps(steps)

        self.assertIn("was performed but its expected result was not verified", error)
        self.assertEqual([result["status"] for result in results], ["verification_failed", "skipped"])

    async def test_form_submission_requires_confirmation_even_with_a_safe_label(self):
        control = FakeControl("Continue", tag="button", is_submit=True)
        page = FakePage([control])
        plan = AIPlan(
            intent="continue",
            reply="I can continue.",
            steps=[make_step("Continue", "click", "Continue")],
            requires_confirmation=False,
        )
        with patch("backend.browser_engine.page", page):
            self.assertTrue(await plan_requires_confirmation(plan))

    async def test_unconfirmed_form_submission_is_blocked_before_click(self):
        control = FakeControl("Continue", tag="button", is_submit=True)
        page = FakePage([control])
        with patch("backend.browser_engine.page", page), patch("backend.browser_engine.context", None):
            results, error = await execute_steps([make_step("Continue", "click", "Continue")])

        self.assertIn("requires user confirmation", error)
        self.assertEqual(results[0]["status"], "blocked")
        self.assertEqual(control.click_count, 0)

    async def test_control_inspection_failure_requires_confirmation(self):
        class UninspectableControl(FakeControl):
            async def evaluate(self, script):
                if "element.form" in script:
                    raise PlaywrightError("control metadata unavailable")
                return await super().evaluate(script)

        control = UninspectableControl("Continue", tag="button")
        page = FakePage([control])
        with patch("backend.browser_engine.page", page), patch("backend.browser_engine.context", None):
            with patch("backend.permissions.record_action_event"):
                results, error = await execute_steps(
                    [make_step("Continue", "click", "Continue")]
                )

        self.assertIn("requires user confirmation", error)
        self.assertEqual(results[0]["status"], "blocked")
        self.assertEqual(control.click_count, 0)

    async def test_cookie_overlay_is_detected_before_click_and_options_are_safe(self):
        control = CookieOverlayFakeControl("About Us", tag="a")
        page = WorkflowFakePage()
        with patch("backend.browser_engine.page", page):
            with patch("backend.permissions.find_action_target", new=AsyncMock(return_value=control)):
                with patch("backend.permissions.record_action_event"):
                    results, error = await execute_steps([
                        make_step("Open About Us", "navigate", "About Us", "url_contains", "/about")
                    ])

        self.assertIn("cookie consent popup", error)
        self.assertEqual(results[0]["status"], "blocked")
        self.assertEqual(results[0]["obstruction"]["kind"], "cookie_consent")
        self.assertEqual(control.click_count, 0)
        options = cookie_consent_options(results[0]["obstruction"])
        self.assertEqual(
            [option["choice"] for option in options],
            ["necessary", "customize"],
        )
        self.assertNotIn("Accept all cookies", [option["label"] for option in options])

    async def test_cookie_prompt_resumes_and_retries_only_after_necessary_choice(self):
        token = "cookie-consent-token"
        plan = AIPlan(
            intent="open_about",
            reply="I can open About Us after this consent popup is handled.",
            steps=[make_step("Open About Us", "navigate", "About Us", "url_contains", "/about")],
            requires_confirmation=False,
        )
        pending_cookie_consents[token] = PendingCookieConsent(
            expires_at=monotonic() + 300,
            message="Open About Us",
            history=[],
            plan=plan,
            prior_steps=[],
            prior_results=[],
            recovery_attempted=False,
            confirmed=False,
            page_url="https://example.com/support",
            origin="https://example.com",
            obstruction={
                "kind": "cookie_consent",
                "controls": ["Reject optional cookies", "Cookie settings", "Accept all"],
            },
            blocked_result={
                "step_index": 0,
                "status": "blocked",
                "detail": "A cookie consent popup is covering the requested control.",
                "url": "https://example.com/support",
            },
            phase="consent",
        )
        page = WorkflowFakePage()
        verified_result = [{
            "step_index": 0,
            "status": "verified",
            "detail": 'url_contains "/about": verified',
            "url": "https://example.com/about",
        }]
        with patch("backend.browser_engine.page", page):
            with patch(
                "backend.workflow_engine.click_cookie_consent_option",
                new=AsyncMock(return_value=True),
            ) as click_choice:
                with patch(
                    "backend.workflow_engine._inspect_pending_obstruction",
                    new=AsyncMock(side_effect=[
                        {
                            "kind": "cookie_consent",
                            "controls": ["Reject optional cookies"],
                        },
                        None,
                    ]),
                ):
                    with patch(
                        "backend.workflow_engine.plan_requires_confirmation",
                        new=AsyncMock(return_value=False),
                    ):
                        with patch(
                            "backend.workflow_engine.execute_steps",
                            new=AsyncMock(return_value=(verified_result, None)),
                        ) as execute:
                            with patch(
                                "backend.workflow_engine.capture_page",
                                new=AsyncMock(return_value={"loaded": True}),
                            ):
                                response = await choose_cookie_consent(
                                    CookieConsentRequest(
                                        confirmation_id=token,
                                        choice="necessary",
                                    )
                                )

        click_choice.assert_awaited_once_with("necessary")
        execute.assert_awaited_once()
        self.assertEqual(response["step_results"][0]["status"], "verified")
        self.assertIsNone(response["cookie_consent"])
        self.assertNotIn(token, pending_cookie_consents)

    async def test_cookie_popup_can_be_left_unchanged_without_clicking(self):
        token = "leave-cookie-token"
        plan = AIPlan(
            intent="open_about",
            reply="I can open About Us after this consent popup is handled.",
            steps=[make_step("Open About Us", "navigate", "About Us", "url_contains", "/about")],
            requires_confirmation=False,
        )
        pending_cookie_consents[token] = PendingCookieConsent(
            expires_at=monotonic() + 300,
            message="Open About Us",
            history=[],
            plan=plan,
            prior_steps=[],
            prior_results=[],
            recovery_attempted=False,
            confirmed=False,
            page_url="https://example.com/support",
            origin="https://example.com",
            obstruction={"kind": "cookie_consent", "controls": ["Accept all"]},
            blocked_result={
                "step_index": 0,
                "status": "blocked",
                "detail": "A cookie consent popup is covering the requested control.",
                "url": "https://example.com/support",
            },
            phase="consent",
        )
        with patch("backend.browser_engine.page", WorkflowFakePage()):
            with patch(
                "backend.workflow_engine.click_cookie_consent_option",
                new=AsyncMock(),
            ) as click_choice:
                with patch(
                    "backend.workflow_engine.capture_page",
                    new=AsyncMock(return_value={"loaded": True}),
                ):
                    response = await resolve_cookie_consent(token, "leave")

        click_choice.assert_not_awaited()
        self.assertIsNone(response["cookie_consent"])
        self.assertIn("No workflow action was performed", response["execution_error"])
        self.assertNotIn(token, pending_cookie_consents)

    async def test_sensitive_coordinate_click_is_blocked(self):
        from types import SimpleNamespace

        page = SimpleNamespace(url="https://example.com/")
        interaction = BrowserInteraction(x=20, y=30)
        metadata = {
            "tag": "button",
            "label": "Continue",
            "submits_form": True,
            "sensitive_form_fields": False,
        }
        with patch("backend.browser_engine.page", page):
            with patch("backend.main.inspect_control_at_point", new=AsyncMock(return_value=metadata)):
                with patch("backend.main.record_action_event") as audit:
                    with self.assertRaises(HTTPException) as raised:
                        await browser_interact(interaction)

        self.assertEqual(raised.exception.status_code, 403)
        audit.assert_called_once_with("manual_browser_interaction", "click", "sensitive", "blocked")

    async def test_confirmation_is_rejected_if_the_page_changed(self):
        pending_plans.clear()
        pending_plans["one-time-token"] = PendingWorkflow(
            expires_at=monotonic() + 300,
            message="Continue",
            history=[],
            plan=AIPlan(
                intent="continue",
                reply="Continue after confirmation.",
                steps=[make_step("Continue", "click", "Continue")],
                requires_confirmation=True,
            ),
            prior_steps=[],
            prior_results=[],
            recovery_attempted=False,
            page_url="https://example.com/previous",
            origin="https://example.com",
        )
        page = WorkflowFakePage()
        with patch("backend.browser_engine.page", page):
            with patch("backend.browser_engine.approved_origins", {"https://example.com"}):
                with patch("backend.main.record_audit_event"):
                    with self.assertRaises(HTTPException) as raised:
                        await confirm_ai_plan(ConfirmationRequest(confirmation_id="one-time-token"))

        self.assertEqual(raised.exception.status_code, 409)
        self.assertNotIn("one-time-token", pending_plans)

    async def test_sensitive_workflow_waits_for_confirmation(self):
        pending_plans.clear()
        plan = AIPlan(
            intent="purchase",
            reply="I can continue after confirmation.",
            steps=[make_step("Buy now", "click", "Buy now")],
            requires_confirmation=False,
        )
        with patch("backend.workflow_engine.capture_page", new=AsyncMock(return_value={"loaded": True})):
            with patch("backend.workflow_engine.execute_steps", new=AsyncMock()) as execute:
                response = await run_workflow(plan, "Buy it", [])

        self.assertTrue(response["requires_confirmation"])
        self.assertIsNotNone(response["confirmation_id"])
        execute.assert_not_awaited()

    async def test_recovery_is_attempted_once_and_uses_fresh_plan(self):
        initial = AIPlan(
            intent="open_warranty_page",
            reply="I will try the requested path.",
            steps=[make_step()],
            requires_confirmation=False,
        )
        recovery = AIPlan(
            intent="open_warranty_page",
            reply="I found another path.",
            steps=[make_step("Open Warranty", "navigate", "Warranty", "title_contains", "Warranty")],
            requires_confirmation=False,
        )
        initial_results = [{
            "step_index": 0,
            "status": "blocked",
            "detail": "Support was not found.",
            "url": "https://example.com",
        }]
        recovered_results = [{
            "step_index": 1,
            "status": "verified",
            "detail": 'title_contains "Warranty": verified',
            "url": "https://example.com/warranty",
        }]
        with patch("backend.workflow_engine.execute_steps", new=AsyncMock(side_effect=[
            (initial_results, "Step 1 was blocked."),
            (recovered_results, None),
        ])):
            with patch("backend.workflow_engine.collect_page_context", new=AsyncMock(return_value={})):
                with patch("backend.workflow_engine.call_gemini", return_value=recovery) as replan:
                    with patch("backend.workflow_engine.capture_page", new=AsyncMock(return_value={"loaded": True})):
                        response = await run_workflow(initial, "Open warranty", [])

        self.assertEqual(replan.call_count, 1)
        self.assertEqual(response["recovery_attempts"], 1)
        self.assertEqual([result["status"] for result in response["step_results"]], ["blocked", "verified"])

    async def test_recovery_timeout_returns_fallback_without_a_second_attempt(self):
        plan = AIPlan(
            intent="open_about",
            reply="I will open About Us.",
            steps=[make_step("Open About Us", "navigate", "About Us", "url_contains", "/about")],
            requires_confirmation=False,
        )
        failed_results = [{
            "step_index": 0,
            "status": "blocked",
            "detail": "The requested link could not be clicked.",
            "url": "https://example.com/",
        }]
        with patch("backend.workflow_engine.MAX_RECOVERY_ATTEMPTS", 1):
            with patch("backend.workflow_engine.RECOVERY_PLANNING_TIMEOUT_SECONDS", 12):
                with patch(
                    "backend.workflow_engine.execute_steps",
                    new=AsyncMock(return_value=(failed_results, "Step 1 was blocked.")),
                ) as execute:
                    with patch(
                        "backend.workflow_engine.plan_requires_confirmation",
                        new=AsyncMock(return_value=False),
                    ):
                        with patch(
                            "backend.workflow_engine.collect_page_context",
                            new=AsyncMock(return_value={}),
                        ):
                            with patch(
                                "backend.workflow_engine.call_gemini",
                                side_effect=HTTPException(
                                    status_code=504,
                                    detail="Gemini request timed out after 12 seconds.",
                                ),
                            ) as replan:
                                with patch(
                                    "backend.workflow_engine.capture_page",
                                    new=AsyncMock(return_value={"loaded": True}),
                                ):
                                    response = await run_workflow(
                                        plan,
                                        "Open About Us",
                                        [],
                                    )

        self.assertEqual(replan.call_count, 1)
        self.assertEqual(execute.await_count, 1)
        self.assertEqual(response["recovery_attempts"], 1)
        self.assertIn("Recovery planning timed out after 12 seconds", response["execution_error"])
        self.assertIn("No further retries were attempted", response["execution_error"])


class ProductComparisonTests(unittest.TestCase):
    def test_comparison_uses_only_page_evidence_and_calculates_value_signal(self):
        context = {
            "url": "https://shop.example/shoes",
            "text": (
                "Hoka Bondi 8 $165.00 4.7/5 plush foam. "
                "Asics Nimbus 26 $160.00 4.6/5 gel cushioning. "
                "Mizuno Rider 27 $140.00 4.4/5 wave plate."
            ),
            "controls": [],
        }
        extraction = ProductExtraction.model_validate({
            "products": [
                make_product("Hoka Bondi 8", "$165.00", "4.7/5", "plush foam"),
                make_product("Asics Nimbus 26", "$160.00", "4.6/5", "gel cushioning"),
                make_product("Mizuno Rider 27", "$140.00", "4.4/5", "wave plate"),
            ],
        })

        comparison, reply, question = build_product_comparison(extraction, context)

        self.assertEqual(len(comparison["products"]), 3)
        self.assertEqual(comparison["best_value"], "Mizuno Rider 27")
        self.assertIn("verified against", reply)
        self.assertEqual(question, "")

    def test_rejects_product_fact_without_exact_source_evidence(self):
        context = {
            "url": "https://shop.example/shoes",
            "text": "Hoka Bondi 8 $165.00 4.7/5.",
            "controls": [],
        }
        extraction = ProductExtraction.model_validate({
            "products": [
                make_product("Hoka Bondi 8", "$165.00", "4.7/5", "invented foam"),
            ],
        })

        with self.assertRaises(HTTPException) as raised:
            build_product_comparison(extraction, context)

        self.assertEqual(raised.exception.status_code, 502)


class ProductComparisonEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_product_comparison_uses_loaded_page_and_returns_structured_data(self):
        context = {
            "url": "https://shop.example/shoes",
            "text": (
                "Hoka Bondi 8 $165.00 4.7/5 plush foam. "
                "Asics Nimbus 26 $160.00 4.6/5 gel cushioning. "
                "Mizuno Rider 27 $140.00 4.4/5 wave plate."
            ),
            "controls": [],
        }
        extraction = ProductExtraction.model_validate({
            "products": [
                make_product("Hoka Bondi 8", "$165.00", "4.7/5", "plush foam"),
                make_product("Asics Nimbus 26", "$160.00", "4.6/5", "gel cushioning"),
                make_product("Mizuno Rider 27", "$140.00", "4.4/5", "wave plate"),
            ],
        })
        with patch("backend.browser_engine.collect_page_context", new=AsyncMock(return_value=context)):
            with patch("backend.ai_engine.call_product_extractor", return_value=extraction) as extract:
                with patch("backend.browser_engine.capture_page", new=AsyncMock(return_value={"loaded": True})):
                    response = await compare_products("Compare these three shoes.")

        self.assertEqual(response["feature"], "product_comparison")
        self.assertEqual(response["comparison"]["best_value"], "Mizuno Rider 27")
        extract.assert_called_once_with("Compare these three shoes.", context)


class PaymentSandboxTests(unittest.TestCase):
    def test_payment_lookup_reads_seeded_local_record(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "sandbox.sqlite3"
            with patch("backend.database.DEMO_DB_PATH", database_path):
                result = investigate_demo_payment("Why did payment IF-DEMO-1001 fail?")

        transaction = result["payment_investigation"]["transaction"]
        self.assertEqual(transaction["failure_code"], "INSUFFICIENT_FUNDS")
        self.assertIn(transaction["failure_message"], result["reply"])
        self.assertEqual(result["payment_investigation"]["source"], "Local SQLite demo sandbox")

    def test_missing_transaction_id_requests_clarification_without_guessing(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("backend.database.DEMO_DB_PATH", Path(directory) / "sandbox.sqlite3"):
                result = investigate_demo_payment("Why did my payment fail?")

        self.assertIsNone(result["payment_investigation"]["transaction"])
        self.assertTrue(result["clarification_question"])
        self.assertEqual(len(result["payment_investigation"]["demo_transactions"]), 3)

    def test_payment_failure_intent_requires_failure_language(self):
        self.assertTrue(is_payment_failure_question("Why was my payment declined?"))
        self.assertFalse(is_payment_failure_question("Open payment settings"))


class AuditLogTests(unittest.TestCase):
    def test_persists_only_safe_action_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("backend.database.DEMO_DB_PATH", Path(directory) / "audit.sqlite3"):
                record_audit_event(
                    event_type="workflow_step",
                    action="click",
                    category="sensitive",
                    outcome="verified",
                    origin="https://shop.example",
                    step_index=2,
                )
                events = list_audit_events()

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["origin"], "https://shop.example")
        self.assertEqual(events[0]["outcome"], "verified")
        self.assertEqual(events[0]["step_index"], 2)
        self.assertNotIn("target", events[0])
        self.assertNotIn("details", events[0])


class GeminiRequestTests(unittest.TestCase):
    def test_uses_current_default_model_and_parses_plan(self):
        response_body = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "intent": "open_warranty_page",
                            "reply": "I can open that page.",
                            "steps": [{
                                "label": "Open Support",
                                "action": "navigate",
                                "target": "Support",
                                "verification": [{
                                    "kind": "control_visible",
                                    "expected": "Warranty",
                                }],
                            }],
                            "requires_confirmation": False,
                            "clarification_question": "",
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
            with patch("backend.ai_engine.urllib.request.urlopen", return_value=FakeResponse()) as urlopen:
                plan = call_gemini(
                    "Open warranty",
                    [],
                    {"url": "https://example.com"},
                    timeout_seconds=12,
                )

        self.assertEqual(plan.steps[0].target, "Support")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 12)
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
            with patch("backend.ai_engine.urllib.request.urlopen", side_effect=error):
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
            with patch("backend.ai_engine.urllib.request.urlopen", return_value=FakeResponse()):
                with self.assertRaises(HTTPException) as raised:
                    call_gemini("Hi", [], {"url": "https://example.com"})

        self.assertIn("content type: text/html", raised.exception.detail)

    def test_gemini_timeout_falls_back_to_ollama(self):
        plan_json = json.dumps({
            "intent": "open_warranty_page",
            "reply": "I can open that page.",
            "steps": [{
                "label": "Open Support",
                "action": "navigate",
                "target": "Support",
                "verification": [{
                    "kind": "control_visible",
                    "expected": "Warranty",
                }],
            }],
            "requires_confirmation": False,
            "clarification_question": "",
        })
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("backend.ai_engine.urllib.request.urlopen", side_effect=TimeoutError):
                with patch(
                    "backend.ai_engine.generate_ollama_json",
                    return_value=plan_json,
                ) as ollama:
                    plan = call_gemini("Hi", [], {"url": "https://example.com"})

        self.assertEqual(plan.intent, "open_warranty_page")
        ollama.assert_called_once()

    def test_connection_failure_retries_then_uses_ollama(self):
        plan_json = json.dumps({
            "intent": "answer_question",
            "reply": "Hello.",
            "steps": [],
            "requires_confirmation": False,
            "clarification_question": "",
        })
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch(
                "backend.ai_engine.urllib.request.urlopen",
                side_effect=URLError("Connection refused"),
            ) as urlopen:
                with patch(
                    "backend.ai_engine.generate_ollama_json",
                    return_value=plan_json,
                ) as ollama:
                    with patch("backend.ai_engine.time.sleep"):
                        plan = call_gemini(
                            "Hi",
                            [],
                            {"url": "https://example.com"},
                        )

        self.assertEqual(urlopen.call_count, 2)
        ollama.assert_called_once()
        self.assertEqual(plan.reply, "Hello.")

    def test_transient_gemini_errors_retry_then_use_ollama_plan(self):
        plan_json = json.dumps({
            "intent": "open_about_page",
            "reply": "I can open the About page.",
            "steps": [{
                "label": "Open About",
                "action": "navigate",
                "target": "About us",
                "verification": [{
                    "kind": "title_contains",
                    "expected": "About",
                }],
            }],
            "requires_confirmation": False,
            "clarification_question": "",
        })

        for status_code in (429, 503):
            with self.subTest(status_code=status_code):
                def unavailable_error():
                    body = io.BytesIO(
                        json.dumps({
                            "error": {"message": "Temporarily unavailable."}
                        }).encode("utf-8")
                    )
                    return HTTPError(
                        "https://generativelanguage.googleapis.com/",
                        status_code,
                        "Unavailable",
                        {},
                        body,
                    )

                with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
                    with patch(
                        "backend.ai_engine.urllib.request.urlopen",
                        side_effect=[
                            unavailable_error(),
                            unavailable_error(),
                        ],
                    ) as urlopen:
                        with patch(
                            "backend.ai_engine.generate_ollama_json",
                            return_value=plan_json,
                        ) as ollama:
                            with patch("backend.ai_engine.time.sleep"):
                                plan = call_gemini(
                                    "Open About us",
                                    [],
                                    {"url": "https://example.com"},
                                )

                self.assertEqual(urlopen.call_count, 2)
                ollama.assert_called_once()
                self.assertEqual(plan.steps[0].target, "About us")

    def test_missing_gemini_key_uses_ollama(self):
        plan_json = json.dumps({
            "intent": "answer_question",
            "reply": "Hello.",
            "steps": [],
            "requires_confirmation": False,
            "clarification_question": "",
        })
        with patch.dict(os.environ, {}, clear=True):
            with patch(
                "backend.ai_engine.urllib.request.urlopen"
            ) as urlopen:
                with patch(
                    "backend.ai_engine.generate_ollama_json",
                    return_value=plan_json,
                ) as ollama:
                    plan = call_gemini("Hi", [], {"url": "https://example.com"})

        urlopen.assert_not_called()
        ollama.assert_called_once()
        self.assertEqual(plan.reply, "Hello.")

    def test_reports_both_provider_failures_without_hiding_error(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch(
                "backend.ai_engine.urllib.request.urlopen",
                side_effect=HTTPError(
                    "https://generativelanguage.googleapis.com/",
                    503,
                    "Unavailable",
                    {},
                    io.BytesIO(b'{"error":{"message":"Try again later."}}'),
                ),
            ):
                with patch(
                    "backend.ai_engine.generate_ollama_json",
                    side_effect=HTTPException(
                        status_code=503,
                        detail="Could not connect to Ollama.",
                    ),
                ):
                    with patch("backend.ai_engine.time.sleep"):
                        with self.assertRaises(HTTPException) as raised:
                            generate_gemini_json(
                                "instructions",
                                [],
                                {"type": "object"},
                            )

        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("Gemini returned HTTP 503", raised.exception.detail)
        self.assertIn("Could not connect to Ollama", raised.exception.detail)

    def test_ollama_request_uses_chat_history_and_structured_schema(self):
        class FakeResponse:
            headers = {"Content-Type": "application/json"}

            def read(self):
                return json.dumps({
                    "message": {"content": '{"result":"ok"}'}
                }).encode("utf-8")

        schema = {
            "type": "OBJECT",
            "properties": {"result": {"type": "STRING"}},
            "required": ["result"],
        }
        contents = [
            {"role": "model", "parts": [{"text": "Earlier answer."}]},
            {"role": "user", "parts": [{"text": "Continue."}]},
        ]
        with patch("backend.ai_engine.OLLAMA_BASE_URL", "http://127.0.0.1:11434"):
            with patch("backend.ai_engine.OLLAMA_MODEL", "test-model"):
                with patch(
                    "backend.ai_engine.urllib.request.urlopen",
                    return_value=nullcontext(FakeResponse()),
                ) as urlopen:
                    result = generate_ollama_json(
                        "System instructions.",
                        contents,
                        schema,
                        timeout_seconds=4,
                    )

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/chat")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 4)
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(
            payload["format"],
            {
                "type": "object",
                "properties": {"result": {"type": "string"}},
                "required": ["result"],
            },
        )
        self.assertEqual(
            payload["messages"],
            [
                {"role": "system", "content": "System instructions."},
                {"role": "assistant", "content": "Earlier answer."},
                {"role": "user", "content": "Continue."},
            ],
        )
        self.assertEqual(result, '{"result":"ok"}')
