import re

from fastapi import HTTPException
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from . import browser_engine
from . import database
from .schemas import AIPlan, PlannedAction, VerificationCheck, WorkflowStep

SENSITIVE_ACTION_PATTERN = re.compile(
    r"\b(buy|purchase|checkout|place order|pay|payment|submit|delete|remove|cancel|transfer|send|publish)\b",
    re.IGNORECASE,
)
SENSITIVE_FIELD_PATTERN = re.compile(
    r"(password|passcode|secret|card|cc-number|cvc|cvv|security.?code|iban|bank|payment)",
    re.IGNORECASE,
)
CONTROL_METADATA_SCRIPT = """element => {
  const form = element.form || element.closest('form');
  const fields = form
    ? Array.from(form.querySelectorAll('input,select,textarea')).map(field => [
        field.name,
        field.id,
        field.type,
        field.autocomplete,
        field.getAttribute('aria-label'),
        field.getAttribute('placeholder')
      ].filter(Boolean).join(' ')).join(' ')
    : '';
  return {
    tag: element.tagName.toLowerCase(),
    type: (element.getAttribute('type') || '').toLowerCase(),
    role: element.getAttribute('role') || '',
    label: (
      element.getAttribute('aria-label')
      || element.getAttribute('title')
      || element.innerText
      || element.value
      || ''
    ).replace(/\\s+/g, ' ').trim(),
    href: element.href || '',
    form_action: form ? form.action : '',
    has_form: Boolean(form),
    submits_form: Boolean(form && (
      element.matches('button[type="submit"],button:not([type]),input[type="submit"],input[type="image"]')
    )),
    sensitive_form_fields: /password|passcode|secret|card|cc-number|cvc|cvv|security.?code|iban|bank|payment/i.test(fields)
  };
}"""
CONTROL_AT_POINT_SCRIPT = """({x, y}) => {
  const clicked = document.elementFromPoint(x, y);
  if (!clicked) return null;
  const control = clicked.closest(
    'a,button,input[type="button"],input[type="submit"],input[type="image"],' +
    '[role="button"],[role="link"],[role="menuitem"],[onclick]'
  );
  if (!control) return null;
  const form = control.form || control.closest('form');
  const fields = form
    ? Array.from(form.querySelectorAll('input,select,textarea')).map(field => [
        field.name,
        field.id,
        field.type,
        field.autocomplete,
        field.getAttribute('aria-label'),
        field.getAttribute('placeholder')
      ].filter(Boolean).join(' ')).join(' ')
    : '';
  return {
    tag: control.tagName.toLowerCase(),
    type: (control.getAttribute('type') || '').toLowerCase(),
    role: control.getAttribute('role') || '',
    label: (
      control.getAttribute('aria-label')
      || control.getAttribute('title')
      || control.innerText
      || control.value
      || ''
    ).replace(/\\s+/g, ' ').trim(),
    href: control.href || '',
    form_action: form ? form.action : '',
    has_form: Boolean(form),
    submits_form: Boolean(form && (
      control.matches('button[type="submit"],button:not([type]),input[type="submit"],input[type="image"]')
    )),
    sensitive_form_fields: /password|passcode|secret|card|cc-number|cvc|cvv|security.?code|iban|bank|payment/i.test(fields)
  };
}"""
OVERLAY_INSPECTION_SCRIPT = """target => {
  const isVisible = element => {
    const style = window.getComputedStyle(element);
    const bounds = element.getBoundingClientRect();
    return bounds.width > 0 && bounds.height > 0 &&
      style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0';
  };
  const selector = [
    'dialog[open]',
    '[role="dialog"]',
    '[aria-modal="true"]',
    '[id*="cookie" i]',
    '[class*="cookie" i]',
    '[data-testid*="cookie" i]',
    '[id*="consent" i]',
    '[class*="consent" i]',
    '[id*="privacy" i]',
    '[class*="privacy" i]',
    '[id*="onetrust" i]',
    '[class*="onetrust" i]'
  ].join(',');
  const bounds = target.getBoundingClientRect();
  if (
    bounds.width <= 0 || bounds.height <= 0 ||
    bounds.right <= 0 || bounds.bottom <= 0 ||
    bounds.left >= window.innerWidth || bounds.top >= window.innerHeight
  ) return null;
  const x = Math.min(Math.max(bounds.left + bounds.width / 2, 0), window.innerWidth - 1);
  const y = Math.min(Math.max(bounds.top + bounds.height / 2, 0), window.innerHeight - 1);
  const hit = document.elementFromPoint(x, y);
  if (!hit || hit === target || target.contains(hit)) return null;

  const candidates = Array.from(document.querySelectorAll(selector))
    .filter(isVisible)
    .sort((left, right) => {
      const a = left.getBoundingClientRect();
      const b = right.getBoundingClientRect();
      return (b.width * b.height) - (a.width * a.height);
    });
  let overlay = candidates.find(candidate => candidate === hit || candidate.contains(hit)) ||
    candidates.find(candidate => {
      const rect = candidate.getBoundingClientRect();
      const coversTarget = x >= rect.left && x <= rect.right && y >= rect.top && y <= rect.bottom;
      return coversTarget && (
        candidate.matches('dialog[open], [role="dialog"], [aria-modal="true"]') ||
        window.getComputedStyle(candidate).position === 'fixed'
      );
    });
  if (!overlay) {
    let ancestor = hit;
    for (let depth = 0; ancestor && ancestor !== document.body && depth < 8; depth += 1) {
      const text = `${ancestor.getAttribute('aria-label') || ''} ${ancestor.innerText || ''}`;
      const controls = ancestor.querySelectorAll(
        'button,[role="button"],input[type="button"],input[type="submit"],input[type="image"]'
      );
      if (/cookie|consent|privacy/i.test(text) && controls.length > 0) {
        overlay = ancestor;
        if (controls.length > 1) break;
      }
      ancestor = ancestor.parentElement;
    }
  }
  const text = overlay
    ? `${overlay.getAttribute('aria-label') || ''} ${overlay.id || ''} ${overlay.className || ''} ${overlay.innerText || ''}`
    : '';
  const isCookieConsent = /cookie|consent|privacy|onetrust/i.test(text);
  const controls = overlay
    ? Array.from([
        ...(overlay.matches('button,[role="button"],input[type="button"],input[type="submit"],input[type="image"]')
          ? [overlay]
          : []),
        ...overlay.querySelectorAll(
        'button,[role="button"],input[type="button"],input[type="submit"],input[type="image"]'
        )
      ])
        .filter(isVisible)
        .map(control => (
          control.getAttribute('aria-label')
          || control.getAttribute('title')
          || control.innerText
          || control.value
          || ''
        ).replace(/\\s+/g, ' ').trim())
        .filter(Boolean)
        .slice(0, 12)
    : [];
  return {
    kind: isCookieConsent ? 'cookie_consent' : 'overlay',
    controls
  };
}"""
COOKIE_CONTROL_METADATA_SCRIPT = """element => {
  const selector = [
    'dialog[open]',
    '[role="dialog"]',
    '[aria-modal="true"]',
    '[id*="cookie" i]',
    '[class*="cookie" i]',
    '[data-testid*="cookie" i]',
    '[id*="consent" i]',
    '[class*="consent" i]',
    '[id*="privacy" i]',
    '[class*="privacy" i]',
    '[id*="onetrust" i]',
    '[class*="onetrust" i]'
  ].join(',');
  const overlay = element.closest(selector);
  const overlayText = overlay
    ? `${overlay.getAttribute('aria-label') || ''} ${overlay.id || ''} ${overlay.className || ''} ${overlay.innerText || ''}`
    : '';
  return {
    in_cookie_overlay: Boolean(overlay && /cookie|consent|privacy|onetrust/i.test(overlayText)),
    label: (
      element.getAttribute('aria-label')
      || element.getAttribute('title')
      || element.innerText
      || element.value
      || ''
    ).replace(/\\s+/g, ' ').trim()
  };
}"""
NECESSARY_COOKIE_CHOICE = re.compile(
    r"^(?:(?:accept|allow)\s+)?(?:(?:only\s+)?(?:necessary|essential|strictly necessary)"
    r"(?:\s+cookies?)?(?:\s+only)?)$|^(?:reject|decline)\s+(?:optional|non[- ]?essential|"
    r"marketing|analytics)(?:\s+cookies?)?$",
    re.IGNORECASE,
)
CUSTOMIZE_COOKIE_CHOICE = re.compile(
    r"customi[sz](?:e|ation)|preferences|manage cookies|cookie settings",
    re.IGNORECASE,
)


def requires_confirmation(plan: AIPlan, message: str = "") -> bool:
    return plan.requires_confirmation or SENSITIVE_ACTION_PATTERN.search(message) is not None or any(
        SENSITIVE_ACTION_PATTERN.search(step.target) is not None
        or SENSITIVE_ACTION_PATTERN.search(step.label) is not None
        for step in plan.steps
    )


def is_sensitive_control(metadata: dict | None, additional_text: str = "") -> bool:
    if metadata is None:
        return SENSITIVE_ACTION_PATTERN.search(additional_text) is not None
    if metadata.get("submits_form") or metadata.get("sensitive_form_fields"):
        return True
    action_text = " ".join(
        str(value)
        for value in (
            additional_text,
            metadata.get("label", ""),
            metadata.get("href", ""),
            metadata.get("form_action", ""),
        )
    )
    return SENSITIVE_ACTION_PATTERN.search(action_text) is not None


async def inspect_control_at_point(x: float, y: float) -> dict | None:
    if browser_engine.page is None:
        raise HTTPException(status_code=409, detail="The browser page is no longer available.")
    return await browser_engine.page.evaluate(
        CONTROL_AT_POINT_SCRIPT,
        {"x": x, "y": y},
    )


async def inspect_blocking_overlay(control) -> dict | None:
    try:
        result = await control.evaluate(OVERLAY_INSPECTION_SCRIPT)
    except PlaywrightError as exc:
        raise HTTPException(
            status_code=409,
            detail="The browser could not inspect the page overlay; no action was taken.",
        ) from exc
    if not isinstance(result, dict):
        return None

    kind = result.get("kind")
    if kind not in {"cookie_consent", "overlay"}:
        return None
    controls = result.get("controls")
    labels = [
        " ".join(label.split())[:120]
        for label in controls
        if isinstance(label, str) and label.strip()
    ] if isinstance(controls, list) else []
    return {"kind": kind, "controls": labels}


def cookie_consent_options(overlay: dict) -> list[dict[str, str]]:
    options = []
    labels = overlay.get("controls", [])
    for label in labels:
        if NECESSARY_COOKIE_CHOICE.search(label):
            options.append({
                "choice": "necessary",
                "label": "Accept only necessary cookies",
                "site_label": label,
            })
            break
    for label in labels:
        if CUSTOMIZE_COOKIE_CHOICE.search(label):
            options.append({
                "choice": "customize",
                "label": "Customize cookie preferences",
                "site_label": label,
            })
            break
    return options


async def click_cookie_consent_option(choice: str) -> bool:
    if browser_engine.page is None:
        raise HTTPException(status_code=409, detail="The browser page is no longer available.")
    if choice not in {"necessary", "customize"}:
        raise HTTPException(status_code=400, detail="Unsupported cookie consent choice.")

    controls = browser_engine.page.locator(
        'button,[role="button"],input[type="button"],input[type="submit"],input[type="image"]'
    )
    matching_controls = []
    for index in range(min(await controls.count(), 300)):
        control = controls.nth(index)
        if not await control.is_visible() or await control.is_disabled():
            continue
        metadata = await control.evaluate(COOKIE_CONTROL_METADATA_SCRIPT)
        label = metadata["label"]
        matches_choice = (
            NECESSARY_COOKIE_CHOICE.search(label)
            if choice == "necessary"
            else CUSTOMIZE_COOKIE_CHOICE.search(label)
        )
        if metadata["in_cookie_overlay"] and matches_choice:
            matching_controls.append(control)

    if len(matching_controls) != 1:
        return False
    await matching_controls[0].click(timeout=5_000)
    return True


async def plan_requires_confirmation(plan: AIPlan, message: str = "") -> bool:
    if requires_confirmation(plan, message):
        return True

    for step in plan.steps:
        try:
            control = await find_action_target(
                PlannedAction(action=step.action, target=step.target)
            )
            metadata = await control.evaluate(CONTROL_METADATA_SCRIPT)
        except HTTPException as exc:
            if exc.status_code in {403, 409, 422}:
                continue
            raise
        except PlaywrightError:
            return True
        if is_sensitive_control(metadata, f"{step.label} {step.target}"):
            return True
    return False


async def find_action_target(action: PlannedAction):
    if browser_engine.page is None:
        raise HTTPException(status_code=409, detail="The browser page is no longer available.")
    browser_engine.require_current_site_permission()

    selector = 'a,button,[role="button"],[role="link"],[role="menuitem"],summary,input[type="button"],input[type="submit"]'
    controls = browser_engine.page.locator(selector)
    target = " ".join(action.target.split()).casefold()
    matches = []
    for index in range(await controls.count()):
        control = controls.nth(index)
        if not await control.is_visible() or await control.is_disabled():
            continue
        label = await control.evaluate(
            """element => (
              element.getAttribute('aria-label')
              || element.getAttribute('title')
              || element.innerText
              || element.value
              || ''
            ).replace(/\\s+/g, ' ').trim()"""
        )
        if " ".join(label.split()).casefold() != target:
            continue
        tag_name = await control.evaluate("element => element.tagName.toLowerCase()")
        role = await control.get_attribute("role")
        if action.action == "navigate" and tag_name != "a" and role != "link":
            continue
        matches.append(control)

    if not matches:
        raise HTTPException(
            status_code=422,
            detail=f'No visible website control matches "{action.target}".',
        )
    if len(matches) > 1:
        raise HTTPException(
            status_code=422,
            detail=f'The target "{action.target}" is ambiguous; no action was taken.',
        )
    return matches[0]


def current_origin() -> str:
    if browser_engine.page is None:
        return ""
    try:
        return browser_engine.origin_for_url(browser_engine.page.url)
    except HTTPException:
        return ""


def record_action_event(
    event_type: str,
    action: str,
    category: str,
    outcome: str,
    step_index: int | None = None,
) -> None:
    database.record_audit_event(
        event_type=event_type,
        action=action,
        category=category,
        outcome=outcome,
        origin=current_origin(),
        step_index=step_index,
    )


async def verify_step(checks: list[VerificationCheck]) -> tuple[bool, list[str]]:
    if browser_engine.page is None:
        return False, ["Browser page is no longer available."]

    outcomes = []
    all_matched = True
    for check in checks:
        expected = check.expected
        matched = False
        if check.kind == "url_contains":
            matched = expected.casefold() in browser_engine.page.url.casefold()
        elif check.kind == "title_contains":
            matched = expected.casefold() in (await browser_engine.page.title()).casefold()
        elif check.kind == "text_visible":
            matches = browser_engine.page.get_by_text(expected, exact=False)
            for index in range(min(await matches.count(), 20)):
                if await matches.nth(index).is_visible():
                    matched = True
                    break
        elif check.kind == "control_visible":
            try:
                await find_action_target(PlannedAction(action="click", target=expected))
                matched = True
            except HTTPException:
                matched = False

        outcomes.append(
            f'{check.kind} "{expected}": {"verified" if matched else "not verified"}'
        )
        all_matched = all_matched and matched
    return all_matched, outcomes


async def execute_steps(
    steps: list[WorkflowStep], start_index: int = 0, confirmed: bool = False
) -> tuple[list[dict], str | None]:
    results = []
    for local_index, step in enumerate(steps):
        index = start_index + local_index
        category = "interaction"
        try:
            action = PlannedAction(action=step.action, target=step.target)
            control = await find_action_target(action)
            obstruction = await inspect_blocking_overlay(control)
            if obstruction is not None:
                reason = (
                    "A cookie consent popup is covering the requested control."
                    if obstruction["kind"] == "cookie_consent"
                    else "A website overlay is covering the requested control."
                )
                record_action_event(
                    "workflow_step",
                    step.action,
                    obstruction["kind"],
                    "awaiting_user_choice",
                    index,
                )
                results.append(
                    {
                        "step_index": index,
                        "status": "blocked",
                        "detail": reason,
                        "url": browser_engine.page.url if browser_engine.page is not None else "",
                        "obstruction": obstruction,
                    }
                )
                for skipped_index in range(local_index + 1, len(steps)):
                    results.append(
                        {
                            "step_index": start_index + skipped_index,
                            "status": "skipped",
                            "detail": "Not attempted while the website overlay is being handled.",
                            "url": browser_engine.page.url if browser_engine.page is not None else "",
                        }
                    )
                return results, f"Step {index + 1} was blocked: {reason}"
            try:
                metadata = await control.evaluate(CONTROL_METADATA_SCRIPT)
            except PlaywrightError:
                metadata = None
            sensitive = metadata is None or is_sensitive_control(
                metadata,
                f"{step.label} {step.target}",
            )
            category = "sensitive" if sensitive else "navigation" if step.action == "navigate" else "interaction"
            if sensitive and not confirmed:
                raise HTTPException(
                    status_code=403,
                    detail="This website control requires user confirmation before it can run.",
                )
            record_action_event("workflow_step", step.action, category, "started", index)
            await control.click(timeout=5_000)
            if browser_engine.context is not None:
                open_pages = [
                    candidate
                    for candidate in browser_engine.context.pages
                    if not candidate.is_closed()
                ]
                if open_pages and open_pages[-1] is not browser_engine.page:
                    browser_engine.page = open_pages[-1]
            try:
                await browser_engine.page.wait_for_load_state("domcontentloaded", timeout=2_500)
            except PlaywrightTimeoutError:
                pass
            await browser_engine.page.wait_for_timeout(350)
            verified, evidence = await verify_step(step.verification)
            if not verified:
                detail = "; ".join(evidence)
                record_action_event("workflow_step", step.action, category, "verification_failed", index)
                results.append(
                    {
                        "step_index": index,
                        "status": "verification_failed",
                        "detail": detail,
                        "url": browser_engine.page.url,
                    }
                )
                error = f"Step {index + 1} was performed but its expected result was not verified: {detail}"
                for skipped_index in range(local_index + 1, len(steps)):
                    results.append(
                        {
                            "step_index": start_index + skipped_index,
                            "status": "skipped",
                            "detail": "Not attempted because an earlier step was not verified.",
                            "url": browser_engine.page.url,
                        }
                    )
                return results, error
            record_action_event("workflow_step", step.action, category, "verified", index)
            results.append(
                {
                    "step_index": index,
                    "status": "verified",
                    "detail": "; ".join(evidence),
                    "url": browser_engine.page.url,
                }
            )
        except HTTPException as exc:
            record_action_event(
                "workflow_step",
                step.action,
                category,
                "blocked",
                index,
            )
            results.append(
                {
                    "step_index": index,
                    "status": "blocked",
                    "detail": exc.detail,
                    "url": browser_engine.page.url if browser_engine.page is not None else "",
                }
            )
            for skipped_index in range(local_index + 1, len(steps)):
                results.append(
                    {
                        "step_index": start_index + skipped_index,
                        "status": "skipped",
                        "detail": "Not attempted because an earlier step was blocked.",
                        "url": browser_engine.page.url if browser_engine.page is not None else "",
                    }
                )
            return results, f"Step {index + 1} was blocked: {exc.detail}"
        except PlaywrightError as exc:
            detail = str(exc)
            record_action_event(
                "workflow_step",
                step.action,
                "sensitive" if SENSITIVE_ACTION_PATTERN.search(f"{step.label} {step.target}") else "interaction",
                "failed",
                index,
            )
            results.append(
                {
                    "step_index": index,
                    "status": "failed",
                    "detail": detail,
                    "url": browser_engine.page.url if browser_engine.page is not None else "",
                }
            )
            for skipped_index in range(local_index + 1, len(steps)):
                results.append(
                    {
                        "step_index": start_index + skipped_index,
                        "status": "skipped",
                        "detail": "Not attempted because an earlier step failed.",
                        "url": browser_engine.page.url if browser_engine.page is not None else "",
                    }
                )
            return results, f"Step {index + 1} failed in the browser: {detail}"
    return results, None
