from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient
from langchain_core.prompts import ChatPromptTemplate

from integrations.langfuse import REGISTRATION_MESSAGES
from integrations.notion import publish_card
from main import create_app
from review.demos import DEMO_INPUTS
from review.graph import build_graph
from review.reviewers import build_model_inputs
from salary_mcp.server import check_salary_band


SYNTHETIC_PDF = Path(__file__).parent / "fixtures" / "synthetic-resume.pdf"


class PhaseOneTests(unittest.TestCase):
    def test_salary_demo_band_includes_the_boundaries_and_reports_unknown_rules(self):
        self.assertEqual(check_salary_band("백엔드 개발자", 3, 40_000_000)["status"], "범위 내")
        self.assertEqual(check_salary_band("백엔드 개발자", 5, 50_000_000)["status"], "범위 내")
        self.assertEqual(check_salary_band("백엔드 개발자", 6, 50_000_000)["reason"], "no_matching_demo_rule")
        self.assertEqual(check_salary_band("백엔드 개발자", 3, 0)["reason"], "invalid_input")

    def test_http_accepts_only_approved_synthetic_drive_id(self):
        download = Mock(return_value=SYNTHETIC_PDF.read_bytes())
        app = create_app(authorized_drive_id="approved-synthetic", drive_download=download)
        salary = AsyncMock(return_value={"status": "범위 내", "rule_id": "fake-rule"})

        with TestClient(app) as client, patch("review.verification.call_salary_band", salary):
            denied = client.post("/v1/candidate/screen", json={"drive_file_id": "other"})
            self.assertEqual(denied.status_code, 422)
            download.assert_not_called()
            denied_pdf = client.post("/v1/candidate/screen", json={"pdf_path": "other.pdf"})
            self.assertEqual(denied_pdf.status_code, 422)

            response = client.post("/v1/candidate/screen", json={"drive_file_id": "approved-synthetic"})
            self.assertEqual(response.status_code, 201)
            job_id = response.json()["job_id"]
            dossier = client.get(f"/v1/candidate/{job_id}/dossier").json()

        download.assert_called_once_with("approved-synthetic")
        salary.assert_awaited_once()
        self.assertEqual(dossier["resume_facts"]["source"], "drive_mcp")
        self.assertEqual(dossier["resume_facts"]["evidence"][0]["page_number"], 1)
        self.assertNotIn("drive_file_id", dossier)

    def test_structured_review_inputs_preserve_model_and_prompt_versions(self):
        model = Mock()
        conversations = []

        def model_output(schema):
            def invoke(messages):
                conversations.append(messages)
                if "summary" in schema.model_fields:
                    return schema(summary="실무 및 HR 의견 확인")
                return schema(position="advance", reason="가상 근거 확인")

            return SimpleNamespace(invoke=invoke)

        def fake_prompt(_langfuse, name):
            messages = []
            for message in REGISTRATION_MESSAGES[name]:
                content = message["content"].replace("{{", "{").replace("}}", "}")
                messages.append((message["role"], content))
            prompt = ChatPromptTemplate.from_messages(messages)
            prompt.metadata = {"langfuse_prompt": SimpleNamespace(version=3)}
            return prompt

        model.with_structured_output.side_effect = model_output
        factory = Mock(return_value=model)
        with patch("review.reviewers.load_staging_prompt", side_effect=fake_prompt):
            inputs = build_model_inputs(
                DEMO_INPUTS, model_factory=factory, langfuse=object(), target_role="백엔드 개발자",
                role_criteria="주문 API 설계", hr_criteria="희망 연봉 범위 확인",
            )
        result = build_graph(inputs).invoke({"candidate_id": "in_band"})

        factory.assert_called_once_with(model="gpt-6-luna")
        self.assertEqual(result["prompt_versions"], {"chair": 3, "tech": 3, "hr": 3})
        self.assertEqual(result["chair_summary"], "실무 및 HR 의견 확인")
        self.assertTrue(any("상대 의견: advance / 가상 근거 확인" in messages[-1].content for messages in conversations))


class NotionPreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_checks_existing_card_after_lost_response(self):
        gateway = Mock()
        gateway.find_by_job_id = AsyncMock(side_effect=[None, "https://example.invalid/synthetic-card"])
        gateway.create_card = AsyncMock(side_effect=TimeoutError)
        preview = {"job_id": "synthetic-1"}

        with self.assertRaises(TimeoutError):
            await publish_card(preview, gateway)
        url = await publish_card(preview, gateway)

        self.assertEqual(url, "https://example.invalid/synthetic-card")
        gateway.create_card.assert_awaited_once_with(preview)

    async def test_unknown_lookup_does_not_create_card(self):
        gateway = Mock()
        gateway.find_by_job_id = AsyncMock(side_effect=TimeoutError)
        gateway.create_card = AsyncMock()

        with self.assertRaises(TimeoutError):
            await publish_card({"job_id": "synthetic-2"}, gateway)
        gateway.create_card.assert_not_awaited()
