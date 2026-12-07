from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .config import MAX_DOCUMENT_TEXT_CHARACTERS


class BrowserRequest(BaseModel):
    url: str


class BrowserInteraction(BaseModel):
    x: float = Field(ge=0, le=1280)
    y: float = Field(ge=0, le=720)
    delta_y: float | None = Field(default=None, ge=-3000, le=3000)


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=10)


class PlannedAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["click", "navigate"]
    target: str = Field(min_length=1, max_length=160)


class VerificationCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["url_contains", "title_contains", "text_visible", "control_visible"]
    expected: str = Field(min_length=1, max_length=200)


class WorkflowStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=160)
    action: Literal["click", "navigate"]
    target: str = Field(min_length=1, max_length=160)
    verification: list[VerificationCheck] = Field(min_length=1, max_length=3)


class AIPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: str = Field(min_length=1, max_length=120)
    reply: str = Field(min_length=1, max_length=2000)
    steps: list[WorkflowStep] = Field(max_length=6)
    requires_confirmation: bool
    clarification_question: str = Field(default="", max_length=500)


class ProductFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str = Field(default="", max_length=300)
    evidence: str = Field(default="", max_length=400)


class ExtractedProduct(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ProductFact
    price: ProductFact
    material: ProductFact
    rating: ProductFact
    features: list[ProductFact] = Field(max_length=5)
    specifications: list[ProductFact] = Field(max_length=8)


class ProductExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    products: list[ExtractedProduct] = Field(max_length=3)


class DocumentSection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    heading: str = Field(min_length=1, max_length=120)
    content: str = Field(max_length=8000)
    evidence: list[str] = Field(max_length=5)


class DocumentAIResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=4000)
    summary_evidence: list[str] = Field(min_length=1, max_length=5)
    sections: list[DocumentSection] = Field(max_length=15)
    missing_information: list[str] = Field(max_length=20)


class DocumentGenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_name: str = Field(min_length=1, max_length=255)
    text: str = Field(min_length=1, max_length=MAX_DOCUMENT_TEXT_CHARACTERS)
    mode: Literal["summarize", "report"]
    report_type: Literal["work_experience", "project_report", "resume", "custom"]
    instructions: str = Field(default="", max_length=2000)


class DocumentExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["pdf", "docx"]
    report: DocumentAIResult


class ConfirmationRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=64)


class CookieConsentRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=64)
    choice: Literal["necessary", "customize", "continue", "leave"]


class SitePermissionRequest(BaseModel):
    origin: str = Field(min_length=8, max_length=512)


@dataclass
class PendingWorkflow:
    expires_at: float
    message: str
    history: list[ChatTurn]
    plan: AIPlan
    prior_steps: list[WorkflowStep]
    prior_results: list[dict]
    recovery_attempted: bool
    page_url: str
    origin: str


@dataclass
class PendingCookieConsent:
    expires_at: float
    message: str
    history: list[ChatTurn]
    plan: AIPlan
    prior_steps: list[WorkflowStep]
    prior_results: list[dict]
    recovery_attempted: bool
    confirmed: bool
    page_url: str
    origin: str
    obstruction: dict
    blocked_result: dict
    phase: Literal["consent", "customizing", "manual"]
