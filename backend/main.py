import asyncio
import os
import time
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from playwright.async_api import TimeoutError as PlaywrightTimeoutError, async_playwright
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from . import browser_engine
from .ai_engine import (
    build_product_comparison,
    call_gemini,
    call_product_extractor,
    compare_products,
    generate_gemini_json,
    is_product_comparison_request,
)
from .browser_engine import (
    capture_page,
    collect_page_context,
    validate_public_url,
)
from .config import MAX_DOCUMENT_UPLOAD_BYTES
from .database import (
    get_requested_demo_transaction_id,
    investigate_demo_payment,
    is_payment_failure_question,
    list_audit_events,
    record_audit_event,
)
from .document_engine import (
    extract_document,
    generate_document_content,
    render_document_export,
    report_download_filename,
)
from .permissions import (
    execute_steps,
    find_action_target,
    inspect_control_at_point,
    is_sensitive_control,
    record_action_event,
    requires_confirmation,
    verify_step,
)
from .schemas import (
    AIPlan,
    BrowserInteraction,
    BrowserRequest,
    ChatRequest,
    ChatTurn,
    CookieConsentRequest,
    ConfirmationRequest,
    DocumentExportRequest,
    DocumentGenerationRequest,
    PlannedAction,
    ProductExtraction,
    SitePermissionRequest,
    VerificationCheck,
    WorkflowStep,
)
from .workflow_engine import (
    pending_plans,
    resolve_cookie_consent,
    run_workflow,
    workflow_response,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    browser_engine.approved_origins.clear()
    browser_engine.playwright = await async_playwright().start()
    browser_engine.browser = await browser_engine.playwright.chromium.launch(headless=True)
    browser_engine.context = await browser_engine.browser.new_context(
        viewport={"width": 1280, "height": 720}
    )
    await browser_engine.context.route("**/*", browser_engine.guard_browser_request)
    await browser_engine.context.route_web_socket(
        "**/*",
        browser_engine.guard_browser_websocket,
    )
    browser_engine.page = await browser_engine.context.new_page()
    yield
    if browser_engine.browser:
        await browser_engine.browser.close()
    if browser_engine.playwright:
        await browser_engine.playwright.stop()


app = FastAPI(title="IntentFlow Browser API", lifespan=lifespan)
ALLOWED_FRONTEND_ORIGINS = {
    "http://127.0.0.1:5173",
    "http://localhost:5173",
}
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(ALLOWED_FRONTEND_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def reject_untrusted_browser_origins(
    request: Request,
    call_next: RequestResponseEndpoint,
) -> Response:
    origin = request.headers.get("origin")
    if (
        request.method not in {"GET", "HEAD", "OPTIONS"}
        and origin is not None
        and origin not in ALLOWED_FRONTEND_ORIGINS
    ):
        return JSONResponse(
            status_code=403,
            content={"detail": "Requests from this website origin are not permitted."},
        )
    return await call_next(request)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "browser": browser_engine.browser is not None,
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY")),
        "gemini_model": os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
    }


@app.post("/ai/chat")
async def chat_with_ai(request: ChatRequest):
    message = request.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Enter a message.")

    if is_payment_failure_question(message):
        result = investigate_demo_payment(message)
        transaction = result["payment_investigation"]["transaction"]
        record_audit_event(
            event_type="payment_investigation",
            action="lookup",
            category="sandbox",
            outcome="retrieved" if transaction else "clarification_required",
            origin=permissions_current_origin(),
        )
        return {
            "intent": "payment_failure_investigation",
            "feature": "payment_investigation",
            **result,
            "steps": [],
            "step_results": [],
            "requires_confirmation": False,
            "confirmation_id": None,
            "execution_error": None,
            "recovery_attempts": 0,
            "browser": await capture_page(),
        }

    if is_product_comparison_request(message):
        try:
            response = await compare_products(message)
        except HTTPException:
            record_audit_event(
                event_type="product_comparison",
                action="compare",
                category="read_only",
                outcome="failed",
                origin=permissions_current_origin(),
            )
            raise
        record_audit_event(
            event_type="product_comparison",
            action="compare",
            category="read_only",
            outcome="completed",
            origin=permissions_current_origin(),
        )
        return response

    page_context = await collect_page_context()
    plan = await asyncio.to_thread(call_gemini, message, request.history, page_context)
    return await run_workflow(plan, message, request.history)


@app.post("/ai/confirm")
async def confirm_ai_plan(request: ConfirmationRequest):
    pending = pending_plans.pop(request.confirmation_id, None)
    if pending is None:
        raise HTTPException(status_code=404, detail="This confirmation has expired or was already used.")

    if pending.expires_at <= time.monotonic():
        raise HTTPException(status_code=410, detail="This confirmation has expired. Ask the assistant again.")

    current_url = browser_engine.page.url if browser_engine.page is not None else ""
    current_origin = permissions_current_origin()
    if current_url != pending.page_url or current_origin != pending.origin:
        record_audit_event(
            event_type="user_confirmation",
            action="confirm",
            category="sensitive",
            outcome="rejected_stale_context",
            origin=current_origin,
        )
        raise HTTPException(
            status_code=409,
            detail="The website changed after this plan was prepared. Ask the assistant to create a fresh plan.",
        )
    if pending.origin not in browser_engine.approved_origins:
        raise HTTPException(
            status_code=403,
            detail="This website permission was revoked. Approve the site and request a new plan.",
        )

    record_audit_event(
        event_type="user_confirmation",
        action="confirm",
        category="sensitive",
        outcome="approved",
        origin=permissions_current_origin(),
    )
    return await run_workflow(
        pending.plan,
        pending.message,
        pending.history,
        prior_steps=pending.prior_steps,
        prior_results=pending.prior_results,
        recovery_attempted=pending.recovery_attempted,
        confirmed=True,
    )


@app.post("/ai/cookie-consent")
async def choose_cookie_consent(request: CookieConsentRequest):
    return await resolve_cookie_consent(request.confirmation_id, request.choice)


@app.post("/documents/preview")
async def preview_document(file: UploadFile = File(...)):
    try:
        try:
            content = await file.read(MAX_DOCUMENT_UPLOAD_BYTES + 1)
        finally:
            await file.close()
        document = await asyncio.to_thread(
            extract_document,
            file.filename or "",
            content,
        )
    except HTTPException:
        record_audit_event(
            event_type="document_intelligence",
            action="preview",
            category="documents",
            outcome="failed",
            origin="local",
        )
        raise
    record_audit_event(
        event_type="document_intelligence",
        action="preview",
        category="documents",
        outcome="loaded",
        origin="local",
    )
    return document


@app.post("/documents/generate")
async def generate_document(request: DocumentGenerationRequest):
    try:
        report = await asyncio.to_thread(generate_document_content, request)
    except HTTPException:
        record_audit_event(
            event_type="document_intelligence",
            action=request.mode,
            category="documents",
            outcome="failed",
            origin="local",
        )
        raise
    record_audit_event(
        event_type="document_intelligence",
        action=request.mode,
        category="documents",
        outcome="completed",
        origin="local",
    )
    return {"report": report.model_dump()}


@app.post("/documents/export")
async def export_document(request: DocumentExportRequest):
    try:
        content = await asyncio.to_thread(
            render_document_export,
            request.report,
            request.format,
        )
    except HTTPException:
        record_audit_event(
            event_type="document_intelligence",
            action=f"export_{request.format}",
            category="documents",
            outcome="failed",
            origin="local",
        )
        raise
    filename = report_download_filename(request.report.title, request.format)
    media_type = (
        "application/pdf"
        if request.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    record_audit_event(
        event_type="document_intelligence",
        action=f"export_{request.format}",
        category="documents",
        outcome="completed",
        origin="local",
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/ai/cancel")
async def cancel_ai_plan(request: ConfirmationRequest):
    pending = pending_plans.pop(request.confirmation_id, None)
    if pending is not None:
        record_audit_event(
            event_type="user_confirmation",
            action="cancel",
            category="sensitive",
            outcome="cancelled",
            origin=permissions_current_origin(),
        )
    return {"cancelled": True}


def permissions_current_origin() -> str:
    if browser_engine.page is None:
        return ""
    try:
        return browser_engine.origin_for_url(browser_engine.page.url)
    except HTTPException:
        return ""


@app.get("/browser/permissions")
async def list_browser_permissions():
    return {"origins": sorted(browser_engine.approved_origins)}


@app.post("/browser/permissions/revoke")
async def revoke_browser_permission(request: SitePermissionRequest):
    parsed = urlparse(request.origin)
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise HTTPException(status_code=400, detail="Enter only the website origin to revoke.")
    origin = browser_engine.origin_for_url(request.origin)
    if origin not in browser_engine.approved_origins:
        raise HTTPException(status_code=404, detail="This website origin has no active permission.")
    browser_engine.approved_origins.remove(origin)
    record_audit_event(
        event_type="site_permission",
        action="revoke",
        category="permission",
        outcome="revoked",
        origin=origin,
    )
    await browser_engine.reset_browser_context()
    return {
        "origins": sorted(browser_engine.approved_origins),
        "browser": await capture_page(),
    }


@app.get("/audit/history")
async def audit_history():
    return {"events": list_audit_events()}


@app.post("/browser/load")
async def load_browser(request: BrowserRequest):
    if browser_engine.browser is None or browser_engine.context is None or browser_engine.page is None:
        raise HTTPException(status_code=503, detail="Browser is not ready.")

    url = validate_public_url(request.url)
    origin = browser_engine.origin_for_url(url)
    is_new_permission = origin not in browser_engine.approved_origins
    browser_engine.approved_origins.add(origin)
    if is_new_permission:
        record_audit_event(
            event_type="site_permission",
            action="grant",
            category="permission",
            outcome="approved",
            origin=origin,
        )
    record_audit_event(
        event_type="browser_navigation",
        action="load",
        category="navigation",
        outcome="started",
        origin=origin,
    )
    try:
        await browser_engine.page.goto(url, wait_until="domcontentloaded", timeout=30_000)
        await browser_engine.page.wait_for_timeout(800)
    except Exception as exc:
        record_audit_event(
            event_type="browser_navigation",
            action="load",
            category="navigation",
            outcome="failed",
            origin=origin,
        )
        raise HTTPException(status_code=502, detail=f"Unable to load website: {exc}") from exc

    record_audit_event(
        event_type="browser_navigation",
        action="load",
        category="navigation",
        outcome="loaded",
        origin=origin,
    )
    return await capture_page()


@app.post("/browser/back")
async def browser_back():
    if browser_engine.page is None:
        raise HTTPException(status_code=404, detail="No page is loaded.")
    browser_engine.require_current_site_permission()
    try:
        await browser_engine.page.go_back(wait_until="domcontentloaded", timeout=15_000)
    except Exception:
        record_action_event("browser_navigation", "back", "navigation", "blocked")
        raise HTTPException(status_code=409, detail="No previous page is available.")
    record_action_event("browser_navigation", "back", "navigation", "completed")
    return await capture_page()


@app.post("/browser/forward")
async def browser_forward():
    if browser_engine.page is None:
        raise HTTPException(status_code=404, detail="No page is loaded.")
    browser_engine.require_current_site_permission()
    try:
        await browser_engine.page.go_forward(wait_until="domcontentloaded", timeout=15_000)
    except Exception:
        record_action_event("browser_navigation", "forward", "navigation", "blocked")
        raise HTTPException(status_code=409, detail="No next page is available.")
    record_action_event("browser_navigation", "forward", "navigation", "completed")
    return await capture_page()


@app.post("/browser/refresh")
async def browser_refresh():
    if browser_engine.page is None:
        raise HTTPException(status_code=404, detail="No page is loaded.")
    browser_engine.require_current_site_permission()
    record_action_event("browser_navigation", "refresh", "navigation", "started")
    try:
        await browser_engine.page.reload(wait_until="domcontentloaded", timeout=30_000)
    except Exception:
        record_action_event("browser_navigation", "refresh", "navigation", "failed")
        raise
    record_action_event("browser_navigation", "refresh", "navigation", "completed")
    return await capture_page()


@app.post("/browser/interact")
async def browser_interact(interaction: BrowserInteraction):
    if browser_engine.page is None:
        raise HTTPException(status_code=404, detail="No page is loaded.")
    browser_engine.require_current_site_permission()
    if interaction.delta_y is None:
        metadata = await inspect_control_at_point(interaction.x, interaction.y)
        if is_sensitive_control(metadata):
            record_action_event("manual_browser_interaction", "click", "sensitive", "blocked")
            raise HTTPException(
                status_code=403,
                detail=(
                    "This control appears to submit a form or perform a sensitive action. "
                    "Use the AI Assistant to review it; execution will wait for your confirmation."
                ),
            )
    action = "scroll" if interaction.delta_y is not None else "click"
    category = "navigation" if interaction.delta_y is not None else "interaction"
    record_action_event("manual_browser_interaction", action, category, "started")
    try:
        await browser_engine.page.mouse.move(interaction.x, interaction.y)
        if interaction.delta_y is None:
            await browser_engine.page.mouse.click(interaction.x, interaction.y)
            if browser_engine.context is not None:
                open_pages = [
                    candidate
                    for candidate in browser_engine.context.pages
                    if not candidate.is_closed()
                ]
                if open_pages and open_pages[-1] is not browser_engine.page:
                    browser_engine.page = open_pages[-1]
            try:
                await browser_engine.page.wait_for_load_state("domcontentloaded", timeout=3_000)
            except PlaywrightTimeoutError:
                pass
        else:
            await browser_engine.page.mouse.wheel(0, interaction.delta_y)
        await browser_engine.page.wait_for_timeout(350)
    except HTTPException:
        raise
    except Exception as exc:
        record_action_event("manual_browser_interaction", action, category, "failed")
        raise HTTPException(status_code=502, detail=f"Browser interaction failed: {exc}") from exc
    record_action_event("manual_browser_interaction", action, category, "completed")
    return await capture_page()


@app.get("/browser/screenshot")
async def browser_screenshot():
    return await capture_page()
