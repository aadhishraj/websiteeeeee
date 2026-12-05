import asyncio
import time
import uuid

from fastapi import HTTPException

from .ai_engine import call_gemini
from . import browser_engine
from .browser_engine import capture_page, collect_page_context
from .config import (
    MAX_RECOVERY_ATTEMPTS,
    MAX_WORKFLOW_STEPS,
    RECOVERY_PLANNING_TIMEOUT_SECONDS,
)
from .permissions import (
    click_cookie_consent_option,
    cookie_consent_options,
    execute_steps,
    find_action_target,
    inspect_blocking_overlay,
    plan_requires_confirmation,
    record_action_event,
)
from .schemas import (
    AIPlan,
    ChatTurn,
    PendingCookieConsent,
    PendingWorkflow,
    PlannedAction,
    WorkflowStep,
)

pending_plans: dict[str, PendingWorkflow] = {}
pending_cookie_consents: dict[str, PendingCookieConsent] = {}


def workflow_response(
    plan: AIPlan,
    steps: list[WorkflowStep],
    results: list[dict],
    execution_error: str | None = None,
    clarification_question: str = "",
    requires_user_confirmation: bool = False,
    confirmation_id: str | None = None,
    recovery_attempts: int = 0,
    cookie_consent: dict | None = None,
) -> dict:
    return {
        "intent": plan.intent,
        "reply": plan.reply,
        "steps": [step.model_dump() for step in steps],
        "step_results": results,
        "requires_confirmation": requires_user_confirmation,
        "confirmation_id": confirmation_id,
        "execution_error": execution_error,
        "clarification_question": clarification_question,
        "recovery_attempts": recovery_attempts,
        "cookie_consent": cookie_consent,
    }


def cookie_consent_prompt(
    confirmation_id: str,
    pending: PendingCookieConsent,
) -> dict:
    options = []
    if pending.phase == "consent" and pending.obstruction["kind"] == "cookie_consent":
        options.extend(cookie_consent_options(pending.obstruction))

    if pending.phase == "consent":
        options.append({
            "choice": "continue",
            "label": "I handled the popup manually",
        })
    else:
        options.append({
            "choice": "continue",
            "label": "Continue after saving",
        })
    options.append({"choice": "leave", "label": "Leave popup unchanged"})

    is_cookie_consent = pending.obstruction["kind"] == "cookie_consent"
    issue = (
        "A cookie consent popup is covering the requested control."
        if is_cookie_consent
        else "A website overlay is covering the requested control."
    )
    if pending.phase == "customizing":
        instruction = (
            "Cookie preferences are open. Make your choices in the website preview, "
            "save them there, then continue."
        )
    elif pending.phase == "manual":
        instruction = (
            "Handle the popup in the website preview. The workflow will retry only "
            "after the overlay is gone."
        )
    else:
        instruction = (
            "Choose a site-provided necessary-only option, customize preferences, "
            "or leave the popup unchanged. Optional cookies are never accepted automatically."
        )
    return {
        "confirmation_id": confirmation_id,
        "kind": pending.obstruction["kind"],
        "phase": pending.phase,
        "requested_action": pending.plan.steps[0].label,
        "requested_request": pending.message,
        "issue": issue,
        "instruction": instruction,
        "site_options": pending.obstruction.get("controls", []),
        "options": options,
    }


async def cookie_consent_response(
    confirmation_id: str,
    pending: PendingCookieConsent,
    execution_error: str | None = None,
    show_prompt: bool = True,
) -> dict:
    response = workflow_response(
        pending.plan,
        pending.prior_steps + pending.plan.steps,
        pending.prior_results + [pending.blocked_result],
        execution_error=execution_error or pending.blocked_result["detail"],
        clarification_question=(
            "Please choose how to handle the website overlay."
            if show_prompt
            else ""
        ),
        recovery_attempts=int(pending.recovery_attempted),
        cookie_consent=(
            cookie_consent_prompt(confirmation_id, pending)
            if show_prompt
            else None
        ),
    )
    response["browser"] = await capture_page()
    return response


async def _inspect_pending_obstruction(
    pending: PendingCookieConsent,
) -> dict | None:
    if browser_engine.page is None:
        raise HTTPException(status_code=409, detail="The browser page is no longer available.")
    step = pending.plan.steps[0]
    control = await find_action_target(
        PlannedAction(action=step.action, target=step.target)
    )
    return await inspect_blocking_overlay(control)


async def _resume_cookie_workflow(pending: PendingCookieConsent) -> dict:
    return await run_workflow(
        pending.plan,
        pending.message,
        pending.history,
        prior_steps=pending.prior_steps,
        prior_results=pending.prior_results,
        recovery_attempted=pending.recovery_attempted,
        confirmed=pending.confirmed,
    )


async def resolve_cookie_consent(
    confirmation_id: str,
    choice: str,
) -> dict:
    if choice not in {"necessary", "customize", "continue", "leave"}:
        raise HTTPException(status_code=400, detail="Unsupported cookie consent choice.")
    pending = pending_cookie_consents.get(confirmation_id)
    if pending is None:
        raise HTTPException(
            status_code=404,
            detail="This cookie prompt has expired or was already handled.",
        )
    if pending.expires_at <= time.monotonic():
        del pending_cookie_consents[confirmation_id]
        raise HTTPException(status_code=410, detail="This cookie prompt has expired.")

    current_url = browser_engine.page.url if browser_engine.page is not None else ""
    try:
        current_origin = browser_engine.origin_for_url(current_url)
    except HTTPException:
        current_origin = ""
    if current_url != pending.page_url or current_origin != pending.origin:
        del pending_cookie_consents[confirmation_id]
        raise HTTPException(
            status_code=409,
            detail="The website changed while the cookie prompt was open. Ask the assistant to try again.",
        )
    if pending.origin not in browser_engine.approved_origins:
        del pending_cookie_consents[confirmation_id]
        raise HTTPException(
            status_code=403,
            detail="This website permission was revoked. Approve the site and try again.",
        )

    if choice == "leave":
        del pending_cookie_consents[confirmation_id]
        record_action_event(
            "cookie_consent",
            "leave",
            "consent",
            "left_unchanged",
        )
        return await cookie_consent_response(
            confirmation_id,
            pending,
            "The popup was left unchanged. No workflow action was performed.",
            show_prompt=False,
        )

    if choice in {"necessary", "customize"}:
        obstruction = await _inspect_pending_obstruction(pending)
        if obstruction is None:
            del pending_cookie_consents[confirmation_id]
            record_action_event(
                "cookie_consent",
                "continue",
                "consent",
                "overlay_already_dismissed",
            )
            return await _resume_cookie_workflow(pending)
        pending.obstruction = obstruction
        if obstruction["kind"] != "cookie_consent":
            pending.phase = "manual"
            return await cookie_consent_response(
                confirmation_id,
                pending,
                "The cookie choices are no longer available. Handle the current overlay manually or leave it unchanged.",
            )
        available_choices = {
            option["choice"]
            for option in cookie_consent_options(pending.obstruction)
        }
        if (
            pending.phase != "consent"
            or pending.obstruction["kind"] != "cookie_consent"
            or choice not in available_choices
        ):
            raise HTTPException(
                status_code=409,
                detail="That cookie choice is not available on this page.",
            )
        clicked = await click_cookie_consent_option(choice)
        if not clicked:
            pending.phase = "manual"
            return await cookie_consent_response(
                confirmation_id,
                pending,
                "The consent control could not be matched safely. Handle the popup manually or leave it unchanged.",
            )
        record_action_event(
            "cookie_consent",
            choice,
            "consent",
            "selected" if choice == "necessary" else "preferences_opened",
        )
        if choice == "customize":
            pending.phase = "customizing"
            return await cookie_consent_response(confirmation_id, pending)

    obstruction = await _inspect_pending_obstruction(pending)
    if obstruction is not None:
        pending.obstruction = obstruction
        pending.phase = "customizing" if obstruction["kind"] == "cookie_consent" else "manual"
        return await cookie_consent_response(
            confirmation_id,
            pending,
            "The popup is still blocking the page. Finish your cookie choices in the browser, then continue.",
        )

    del pending_cookie_consents[confirmation_id]
    record_action_event(
        "cookie_consent",
        "continue",
        "consent",
        "overlay_dismissed",
    )
    return await _resume_cookie_workflow(pending)


async def run_workflow(
    plan: AIPlan,
    message: str,
    history: list[ChatTurn],
    prior_steps: list[WorkflowStep] | None = None,
    prior_results: list[dict] | None = None,
    recovery_attempted: bool = False,
    confirmed: bool = False,
) -> dict:
    prior_steps = prior_steps or []
    results = list(prior_results or [])
    steps = prior_steps + plan.steps
    question = plan.clarification_question

    if question or not plan.steps:
        response = workflow_response(plan, steps, results, clarification_question=question)
        response["browser"] = await capture_page()
        return response

    if not confirmed and await plan_requires_confirmation(plan, message):
        for index, step in enumerate(plan.steps):
            record_action_event(
                "workflow_step",
                step.action,
                "sensitive",
                "awaiting_confirmation",
                len(prior_steps) + index,
            )
        now = time.monotonic()
        for token, pending in list(pending_plans.items()):
            if pending.expires_at <= now:
                del pending_plans[token]
        confirmation_id = str(uuid.uuid4())
        pending_plans[confirmation_id] = PendingWorkflow(
            expires_at=now + 300,
            message=message,
            history=history,
            plan=plan,
            prior_steps=prior_steps,
            prior_results=results,
            recovery_attempted=recovery_attempted,
            page_url=browser_engine.page.url if browser_engine.page is not None else "",
            origin=(
                browser_engine.origin_for_url(browser_engine.page.url)
                if browser_engine.page is not None
                else ""
            ),
        )
        response = workflow_response(
            plan,
            steps,
            results,
            requires_user_confirmation=True,
            confirmation_id=confirmation_id,
            recovery_attempts=int(recovery_attempted),
        )
        response["browser"] = await capture_page()
        return response

    new_results, execution_error = await execute_steps(
        plan.steps, len(prior_steps), confirmed=confirmed
    )
    results.extend(new_results)
    obstruction_result = next(
        (
            result for result in new_results
            if isinstance(result.get("obstruction"), dict)
        ),
        None,
    )
    if obstruction_result is not None:
        blocked_index = obstruction_result["step_index"]
        local_index = blocked_index - len(prior_steps)
        token = str(uuid.uuid4())
        now = time.monotonic()
        for expired_token, pending in list(pending_cookie_consents.items()):
            if pending.expires_at <= now:
                del pending_cookie_consents[expired_token]
        pending_plan = plan.model_copy(update={"steps": plan.steps[local_index:]})
        blocked_result = {
            key: value
            for key, value in obstruction_result.items()
            if key != "obstruction"
        }
        pending_cookie_consents[token] = PendingCookieConsent(
            expires_at=now + 300,
            message=message,
            history=history,
            plan=pending_plan,
            prior_steps=steps[:blocked_index],
            prior_results=[
                result for result in results if result["step_index"] < blocked_index
            ],
            recovery_attempted=recovery_attempted,
            confirmed=confirmed,
            page_url=browser_engine.page.url if browser_engine.page is not None else "",
            origin=(
                browser_engine.origin_for_url(browser_engine.page.url)
                if browser_engine.page is not None
                else ""
            ),
            obstruction=obstruction_result["obstruction"],
            blocked_result=blocked_result,
            phase="consent",
        )
        return await cookie_consent_response(token, pending_cookie_consents[token])

    if execution_error is None:
        response = workflow_response(
            plan, steps, results, recovery_attempts=int(recovery_attempted)
        )
        response["browser"] = await capture_page()
        return response

    if int(recovery_attempted) >= MAX_RECOVERY_ATTEMPTS:
        response = workflow_response(
            plan,
            steps,
            results,
            execution_error=execution_error,
            clarification_question=(
                "I could not verify the recovery attempt. What would you like me to try next?"
            ),
            recovery_attempts=MAX_RECOVERY_ATTEMPTS,
        )
        response["browser"] = await capture_page()
        return response

    attempted_count = sum(1 for result in results if result["status"] != "skipped")
    remaining_budget = MAX_WORKFLOW_STEPS - attempted_count
    if remaining_budget <= 0:
        response = workflow_response(
            plan,
            steps,
            results,
            execution_error=execution_error,
            clarification_question=(
                "I reached the workflow's safe step limit. What would you like me to try next?"
            ),
            recovery_attempts=0,
        )
        response["browser"] = await capture_page()
        return response

    recovery_context = {
        "previous_steps": [step.model_dump() for step in steps],
        "step_results": results,
        "execution_error": execution_error,
        "remaining_request": message,
        "remaining_step_budget": remaining_budget,
    }
    try:
        current_context = await collect_page_context()
        recovery_plan = await asyncio.wait_for(
            asyncio.to_thread(
                call_gemini,
                message,
                history,
                current_context,
                recovery_context,
                timeout_seconds=RECOVERY_PLANNING_TIMEOUT_SECONDS,
            ),
            timeout=RECOVERY_PLANNING_TIMEOUT_SECONDS + 1,
        )
    except asyncio.TimeoutError:
        response = workflow_response(
            plan,
            steps,
            results,
            execution_error=(
                f"{execution_error} Recovery planning timed out after "
                f"{RECOVERY_PLANNING_TIMEOUT_SECONDS} seconds. No further retries were attempted."
            ),
            clarification_question=(
                "The page was not changed further. Resolve any page obstruction manually, "
                "then ask me to try again."
            ),
            recovery_attempts=MAX_RECOVERY_ATTEMPTS,
        )
        response["browser"] = await capture_page()
        return response
    except HTTPException as exc:
        recovery_failure = (
            f"Recovery planning timed out after {RECOVERY_PLANNING_TIMEOUT_SECONDS} seconds."
            if exc.status_code == 504
            else f"Recovery planning failed: {exc.detail}"
        )
        response = workflow_response(
            plan,
            steps,
            results,
            execution_error=(
                f"{execution_error} {recovery_failure} No further retries were attempted."
            ),
            clarification_question=(
                "The page was not changed further. Resolve any page obstruction manually, "
                "then ask me to try again."
            ),
            recovery_attempts=MAX_RECOVERY_ATTEMPTS,
        )
        response["browser"] = await capture_page()
        return response

    if recovery_plan.clarification_question:
        response = workflow_response(
            recovery_plan,
            steps,
            results,
            execution_error=execution_error,
            clarification_question=recovery_plan.clarification_question,
            recovery_attempts=MAX_RECOVERY_ATTEMPTS,
        )
        response["browser"] = await capture_page()
        return response

    attempted_indices = {
        result["step_index"]
        for result in results
        if result["status"] != "skipped"
    }
    attempted_actions = {
        (steps[index].action, steps[index].target)
        for index in attempted_indices
        if index < len(steps)
    }
    if len(recovery_plan.steps) > remaining_budget or not recovery_plan.steps or any(
        (step.action, step.target) in attempted_actions for step in recovery_plan.steps
    ):
        response = workflow_response(
            recovery_plan,
            steps,
            results,
            execution_error=execution_error,
            clarification_question=(
                "I could not find a safe, non-repeating recovery path. What should I try instead?"
            ),
            recovery_attempts=MAX_RECOVERY_ATTEMPTS,
        )
        response["browser"] = await capture_page()
        return response

    return await run_workflow(
        recovery_plan,
        message,
        history,
        prior_steps=steps,
        prior_results=results,
        recovery_attempted=True,
    )
