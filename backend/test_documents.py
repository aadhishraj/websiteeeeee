import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document as WordDocument
from fastapi import HTTPException, UploadFile
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from backend import database
from backend.document_engine import (
    _pdf_fonts,
    extract_document,
    generate_document_content,
    render_document_export,
    report_download_filename,
    validate_document_evidence,
)
from backend.main import (
    app,
    export_document,
    generate_document,
    preview_document,
)
from backend.schemas import (
    DocumentAIResult,
    DocumentExportRequest,
    DocumentGenerationRequest,
    DocumentSection,
)


def sample_report() -> DocumentAIResult:
    return DocumentAIResult(
        title="Project Report",
        summary="The source describes a satellite monitoring project.",
        summary_evidence=["The project monitors satellite imagery."],
        sections=[
            DocumentSection(
                heading="Overview",
                content="The project monitors satellite imagery.",
                evidence=["The project monitors satellite imagery."],
            ),
        ],
        missing_information=["Project duration"],
    )


def make_pdf(text: str = "The project monitors satellite imagery.") -> bytes:
    output = io.BytesIO()
    pdf = canvas.Canvas(output)
    if text:
        pdf.drawString(72, 720, text)
    pdf.save()
    return output.getvalue()


def make_docx() -> bytes:
    document = WordDocument()
    document.add_paragraph("Work experience: Example Company, 2021 to 2024.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Project"
    table.cell(0, 1).text = "Orion"
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


class DocumentExtractionTests(unittest.TestCase):
    def test_extracts_text_from_pdf_and_reports_page_count(self):
        result = extract_document("source.pdf", make_pdf())

        self.assertEqual(result["format"], "PDF")
        self.assertEqual(result["page_count"], 1)
        self.assertIn("satellite imagery", result["text"])
        self.assertFalse(result["truncated"])

    def test_extracts_docx_paragraphs_and_tables_in_document_order(self):
        result = extract_document(r"C:\uploads\source.docx", make_docx())

        self.assertEqual(result["name"], "source.docx")
        self.assertLess(
            result["text"].index("Example Company"),
            result["text"].index("Project | Orion"),
        )

    def test_caps_extracted_text_and_marks_truncation(self):
        result = extract_document("source.txt", b"a" * 120_001)

        self.assertEqual(result["characters"], 120_000)
        self.assertTrue(result["truncated"])

    def test_rejects_empty_unsupported_invalid_and_oversized_documents(self):
        cases = [
            ("empty.txt", b"", 400),
            ("unsupported.csv", b"a,b", 415),
            ("invalid.pdf", b"not a pdf", 400),
            ("too-large.txt", b"a" * (10 * 1024 * 1024 + 1), 413),
        ]
        for filename, content, status_code in cases:
            with self.subTest(filename=filename):
                with self.assertRaises(HTTPException) as raised:
                    extract_document(filename, content)
                self.assertEqual(raised.exception.status_code, status_code)

    def test_scanned_pdf_without_extractable_text_is_not_misrepresented(self):
        with self.assertRaises(HTTPException) as raised:
            extract_document("scan.pdf", make_pdf(text=""))

        self.assertEqual(raised.exception.status_code, 422)
        self.assertIn("OCR", raised.exception.detail)

    def test_rejects_invalid_utf8_text(self):
        with self.assertRaises(HTTPException) as raised:
            extract_document("source.txt", b"\xff")

        self.assertEqual(raised.exception.status_code, 400)


class DocumentGenerationTests(unittest.TestCase):
    def test_rejects_source_evidence_not_found_in_document(self):
        report = sample_report().model_copy(update={
            "summary_evidence": ["The project lasted for five years."],
        })

        with self.assertRaises(HTTPException) as raised:
            validate_document_evidence(report, "The project monitors satellite imagery.")

        self.assertEqual(raised.exception.status_code, 502)

    def test_requires_evidence_for_nonempty_report_sections(self):
        report = sample_report().model_copy(update={
            "sections": [
                DocumentSection(
                    heading="Unsupported",
                    content="An unsupported claim.",
                    evidence=[],
                ),
            ],
        })

        with self.assertRaises(HTTPException) as raised:
            validate_document_evidence(report, "The project monitors satellite imagery.")

        self.assertEqual(raised.exception.status_code, 502)

    def test_generation_prompt_requires_document_evidence_and_returns_validated_result(self):
        request = DocumentGenerationRequest(
            source_name="source.txt",
            text="The project monitors satellite imagery.",
            mode="report",
            report_type="project_report",
            instructions="Use concise headings.",
        )
        with patch(
            "backend.document_engine.generate_gemini_json",
            return_value=sample_report().model_dump_json(),
        ) as generate:
            result = generate_document_content(request)

        self.assertEqual(result.title, "Project Report")
        instructions = generate.call_args.args[0]
        contents = generate.call_args.args[1]
        self.assertIn("Never invent", instructions)
        self.assertNotIn(request.text, instructions)
        self.assertIn(request.text, contents[0]["parts"][0]["text"])


class DocumentExportTests(unittest.TestCase):
    def test_pdf_font_cache_uses_registered_fallback_when_bold_font_is_missing(self):
        with patch(
            "backend.document_engine.pdfmetrics.getRegisteredFontNames",
            return_value=["IntentFlowSans"],
        ):
            self.assertEqual(_pdf_fonts(), ("IntentFlowSans", "IntentFlowSans"))

    def test_creates_readable_docx_with_missing_information(self):
        content = render_document_export(sample_report(), "docx")
        document = WordDocument(io.BytesIO(content))
        paragraphs = "\n".join(paragraph.text for paragraph in document.paragraphs)

        self.assertIn("Project Report", paragraphs)
        self.assertIn("satellite imagery", paragraphs)
        self.assertIn("Project duration", paragraphs)

    def test_creates_readable_pdf_with_report_content(self):
        content = render_document_export(sample_report(), "pdf")
        pages = PdfReader(io.BytesIO(content)).pages
        text = "\n".join(page.extract_text() or "" for page in pages)

        self.assertIn("Project Report", text)
        self.assertIn("satellite imagery", text)
        self.assertIn("Project duration", text)

    def test_download_filename_is_safe(self):
        self.assertEqual(
            report_download_filename("../../Unsafe report", "pdf"),
            "Unsafe-report.pdf",
        )

    def test_rejects_unknown_export_format(self):
        with self.assertRaises(HTTPException) as raised:
            render_document_export(sample_report(), "html")

        self.assertEqual(raised.exception.status_code, 400)


class DocumentEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_endpoint_extracts_text_without_persisting_document_contents(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "audit.sqlite3"
            with patch("backend.database.DEMO_DB_PATH", database_path):
                result = await preview_document(
                    UploadFile(filename="source.txt", file=io.BytesIO(b"Private source text."))
                )
                events = database.list_audit_events()

        self.assertEqual(result["text"], "Private source text.")
        self.assertEqual(events[0]["action"], "preview")
        self.assertNotIn("Private source text.", str(events))

    async def test_preview_failure_is_recorded_without_document_content(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch("backend.database.DEMO_DB_PATH", Path(directory) / "audit.sqlite3"):
                with self.assertRaises(HTTPException):
                    await preview_document(
                        UploadFile(filename="source.csv", file=io.BytesIO(b"private,data"))
                    )
                events = database.list_audit_events()

        self.assertEqual(events[0]["outcome"], "failed")
        self.assertNotIn("private,data", str(events))

    async def test_generate_endpoint_returns_report_and_records_action_metadata(self):
        request = DocumentGenerationRequest(
            source_name="source.txt",
            text="The project monitors satellite imagery.",
            mode="summarize",
            report_type="custom",
        )
        with tempfile.TemporaryDirectory() as directory:
            with patch("backend.database.DEMO_DB_PATH", Path(directory) / "audit.sqlite3"):
                with patch(
                    "backend.document_engine.generate_gemini_json",
                    return_value=sample_report().model_dump_json(),
                ):
                    response = await generate_document(request)
                events = database.list_audit_events()

        self.assertEqual(response["report"]["title"], "Project Report")
        self.assertEqual(events[0]["category"], "documents")
        self.assertEqual(events[0]["outcome"], "completed")

    async def test_export_endpoint_returns_download_headers(self):
        request = DocumentExportRequest(format="docx", report=sample_report())

        with tempfile.TemporaryDirectory() as directory:
            with patch("backend.database.DEMO_DB_PATH", Path(directory) / "audit.sqlite3"):
                response = await export_document(request)

        self.assertEqual(response.status_code, 200)
        self.assertIn(".docx", response.headers["content-disposition"])
        self.assertTrue(response.body.startswith(b"PK"))


class DocumentRouteTests(unittest.TestCase):
    def test_document_endpoints_are_registered(self):
        paths = app.openapi()["paths"]

        self.assertIn("/documents/preview", paths)
        self.assertIn("/documents/generate", paths)
        self.assertIn("/documents/export", paths)


if __name__ == "__main__":
    unittest.main()
