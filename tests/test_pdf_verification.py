from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from review.demos import main


SYNTHETIC_RESUME = Path(__file__).parent / "fixtures" / "synthetic-resume.pdf"


@unittest.skipUnless(find_spec("pypdf"), "PDF 검증에는 pypdf가 필요합니다.")
class PdfVerificationTests(unittest.TestCase):
    def run_pdf_demo(self, path):
        output = StringIO()
        with redirect_stdout(output):
            main(["--pdf", str(path)])
        return json.loads(output.getvalue())

    def test_keeps_text_with_its_source_page(self):
        result = self.run_pdf_demo(SYNTHETIC_RESUME)

        self.assertEqual(result["status"], "읽음")
        self.assertEqual(result["pages"], [
            {"page_number": 1, "text": "Synthetic resume: Order API design"},
            {"page_number": 2, "text": "Synthetic resume: Automated integration tests"},
        ])
        self.assertEqual(result["issues"], [])

    def test_flags_blank_page_without_renumbering_later_text(self):
        from pypdf import PdfWriter

        with TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "synthetic-blank-first-page.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=612, height=792)
            writer.append(SYNTHETIC_RESUME, pages=(1, 2))
            writer.write(pdf_path)
            result = self.run_pdf_demo(pdf_path)

        self.assertEqual(result["status"], "확인 필요")
        self.assertEqual(result["pages"], [
            {"page_number": 2, "text": "Synthetic resume: Automated integration tests"},
        ])
        self.assertEqual(result["issues"], [{"page_number": 1, "reason": "추출할 텍스트 없음"}])

    def test_flags_unreadable_pdf_without_guessing_a_page_number(self):
        with TemporaryDirectory() as directory:
            missing_path = Path(directory) / "missing.pdf"
            invalid_path = Path(directory) / "synthetic-invalid.pdf"
            invalid_path.write_bytes(b"")

            for pdf_path in (missing_path, invalid_path):
                with self.subTest(pdf_path=pdf_path.name):
                    result = self.run_pdf_demo(pdf_path)
                    self.assertEqual(result["status"], "확인 필요")
                    self.assertEqual(result["pages"], [])
                    self.assertEqual(result["issues"], [
                        {"page_number": None, "reason": "PDF를 읽을 수 없음"},
                    ])
