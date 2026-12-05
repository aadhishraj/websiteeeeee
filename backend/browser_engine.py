import asyncio
import base64
import ipaddress
import re
import socket
from urllib.parse import urlparse

from fastapi import HTTPException
from playwright.async_api import (
    Browser,
    BrowserContext,
    Error as PlaywrightError,
    Page,
    WebSocketRoute,
)

browser: Browser | None = None
context: BrowserContext | None = None
page: Page | None = None
playwright = None
approved_origins: set[str] = set()
SENSITIVE_LABEL_VALUE_PATTERN = re.compile(
    r"\b(?:password|passcode|one[- ]time (?:password|code)|otp|cvv|cvc|security code|"
    r"card number|account number|routing number|iban)\b(?:\s+is\s+|[:#]\s*|\s+)"
    r"[A-Za-z0-9][A-Za-z0-9!@#$%^&*._-]{2,30}",
    re.IGNORECASE,
)
CARD_NUMBER_PATTERN = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")


def validate_public_url(raw_url: str) -> str:
    value = raw_url.strip()
    if not value:
        raise HTTPException(status_code=400, detail="Website URL is required.")

    if "://" not in value:
        value = f"https://{value}"

    try:
        parsed = urlparse(value)
        parsed.port
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Enter a valid website URL.") from exc
    if parsed.scheme not in {"http", "https"}:
        raise HTTPException(status_code=400, detail="Only HTTP and HTTPS URLs are supported.")
    if not parsed.hostname:
        raise HTTPException(status_code=400, detail="Enter a valid website URL.")
    if parsed.username is not None or parsed.password is not None:
        raise HTTPException(
            status_code=400,
            detail="Do not include account credentials in a website URL.",
        )
    hostname = parsed.hostname.lower()
    if not is_public_hostname(hostname):
        raise HTTPException(
            status_code=400,
            detail="The website hostname could not be resolved publicly or uses a private network address.",
        )

    return value


def origin_for_url(value: str) -> str:
    try:
        parsed = urlparse(value)
        port = parsed.port
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Enter a valid website origin.") from exc
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Only HTTP and HTTPS website origins are supported.")
    if parsed.username is not None or parsed.password is not None:
        raise HTTPException(status_code=400, detail="Account credentials are not allowed in website origins.")

    hostname = parsed.hostname.lower()
    if ":" in hostname:
        hostname = f"[{hostname}]"
    default_port = 80 if parsed.scheme == "http" else 443
    port_suffix = f":{port}" if port is not None and port != default_port else ""
    return f"{parsed.scheme.lower()}://{hostname}{port_suffix}"


def redact_sensitive_page_text(value: str) -> str:
    value = SENSITIVE_LABEL_VALUE_PATTERN.sub("[redacted]", value)
    return CARD_NUMBER_PATTERN.sub("[redacted]", value)


def is_public_hostname(hostname: str) -> bool:
    try:
        try:
            addresses = [ipaddress.ip_address(hostname)]
        except ValueError:
            resolved = socket.getaddrinfo(hostname, None)
            addresses = [ipaddress.ip_address(address[4][0]) for address in resolved]
        if not addresses:
            return False
        for address in addresses:
            if not address.is_global:
                return False
    except (OSError, ValueError):
        return False
    return True


async def guard_browser_request(route):
    request = route.request
    parsed = urlparse(request.url)
    if request.is_navigation_request() and parsed.scheme not in {"http", "https"}:
        await route.abort()
        return
    if parsed.scheme in {"http", "https"}:
        try:
            validate_public_url(request.url)
        except HTTPException:
            await route.abort()
            return
        if request.is_navigation_request():
            try:
                is_top_level = request.frame.parent_frame is None
            except PlaywrightError:
                await route.abort()
                return
            if is_top_level and origin_for_url(request.url) not in approved_origins:
                await route.abort()
                return
    await route.continue_()


async def guard_browser_websocket(route: WebSocketRoute) -> None:
    parsed = urlparse(route.url)
    if parsed.scheme not in {"ws", "wss"}:
        await route.close(code=1008, reason="Only public WebSocket destinations are allowed.")
        return
    http_scheme = "http" if parsed.scheme == "ws" else "https"
    try:
        await asyncio.to_thread(
            validate_public_url,
            parsed._replace(scheme=http_scheme).geturl(),
        )
    except HTTPException:
        await route.close(code=1008, reason="Private-network WebSocket destinations are blocked.")
        return
    await route.connect_to_server()


async def reset_browser_context() -> None:
    global context, page
    if browser is None:
        context = None
        page = None
        return
    if context is not None:
        await context.close()
    context = await browser.new_context(viewport={"width": 1280, "height": 720})
    await context.route("**/*", guard_browser_request)
    await context.route_web_socket("**/*", guard_browser_websocket)
    page = await context.new_page()


async def capture_page() -> dict:
    if page is None:
        return {"loaded": False, "url": "", "title": "", "image": ""}

    screenshot = await page.screenshot(full_page=False, type="jpeg", quality=80)
    return {
        "loaded": True,
        "url": page.url,
        "title": await page.title(),
        "image": base64.b64encode(screenshot).decode("ascii"),
    }


def require_current_site_permission() -> str:
    if page is None or page.url == "about:blank":
        raise HTTPException(status_code=409, detail="Load a website before using the browser.")
    origin = origin_for_url(page.url)
    if origin not in approved_origins:
        raise HTTPException(
            status_code=403,
            detail="This website permission was revoked. Load the site again to approve it.",
        )
    return origin


async def collect_page_context(text_limit: int = 6000) -> dict:
    require_current_site_permission()

    context_data = await page.evaluate(
        """textLimit => {
          const selector = 'a,button,[role="button"],[role="link"],[role="menuitem"],summary,input[type="button"],input[type="submit"]';
          const controls = Array.from(document.querySelectorAll(selector)).slice(0, 100).map((element) => {
            const label = element.getAttribute('aria-label')
              || element.getAttribute('title')
              || element.innerText
              || element.value
              || '';
            const style = window.getComputedStyle(element);
            const rect = element.getBoundingClientRect();
            return {
              label: label.replace(/\\s+/g, ' ').trim().slice(0, 160),
              type: element.tagName.toLowerCase(),
              visible: style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0,
            };
          }).filter((item) => item.label);
          return {
            title: document.title,
            text: (document.body?.innerText || '').replace(/\\s+/g, ' ').slice(0, textLimit),
            controls,
          };
        }""",
        text_limit,
    )
    context_data["text"] = redact_sensitive_page_text(context_data["text"])
    context_data["url"] = origin_for_url(page.url)
    return context_data
