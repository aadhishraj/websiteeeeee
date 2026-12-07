import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")
AI_PROVIDER_MAX_RETRIES = 1
AI_PROVIDER_RETRY_DELAY_SECONDS = 0.5
AI_PROVIDER_MAX_RETRY_DELAY_SECONDS = 2.0

DEMO_DB_PATH = PROJECT_ROOT / "intentflow_demo.sqlite3"
MAX_WORKFLOW_STEPS = 6
MAX_RECOVERY_ATTEMPTS = 1
RECOVERY_PLANNING_TIMEOUT_SECONDS = 12
MAX_DOCUMENT_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_DOCUMENT_TEXT_CHARACTERS = 120_000
MAX_DOCUMENT_PDF_PAGES = 100
DEMO_TRANSACTIONS = (
    (
        "IF-DEMO-1001",
        "failed",
        "129.99",
        "USD",
        "INSUFFICIENT_FUNDS",
        "The issuing bank reported insufficient available funds.",
        "2026-12-05T08:30:00Z",
        "Use a different payment method or contact the issuing bank.",
    ),
    (
        "IF-DEMO-1002",
        "failed",
        "84.50",
        "USD",
        "EXPIRED_CARD",
        "The card expiration date on file has passed.",
        "2026-12-05T09:10:00Z",
        "Update the card expiration date or use another payment method.",
    ),
    (
        "IF-DEMO-1003",
        "failed",
        "42.00",
        "USD",
        "AUTHENTICATION_REQUIRED",
        "The required 3-D Secure authentication was not completed.",
        "2026-12-05T10:00:00Z",
        "Retry the payment and complete the bank's authentication prompt.",
    ),
)
