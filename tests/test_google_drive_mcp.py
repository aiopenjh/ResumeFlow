from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import BytesIO, StringIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from integrations.google_drive_mcp import DriveMcpError, download_pdf
from review.demos import main


SYNTHETIC_RESUME = Path(__file__).parent / "fixtures" / "synthetic-resume.pdf"
FAKE_FILE_ID = "synthetic-pdf-for-test"


def download_message(encoded_pdf, file_id=FAKE_FILE_ID):
    file_content = {"id": file_id, "mimeType": "application/pdf", "content": encoded_pdf}
    return {"jsonrpc": "2.0", "id": 1, "result": {"structuredContent": file_content}}


class DriveMcpTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("pypdf"), "PDF 검증에는 pypdf가 필요합니다.")
    @patch("integrations.google_drive_mcp.HTTPSConnection")
    @patch("review.demos.authorize_drive_file", return_value="mock-token")
    def test_cli_downloads_one_file_and_compares_hash_and_pages(self, authorize, connect):
        encoded_pdf = b64encode(SYNTHETIC_RESUME.read_bytes()).decode("ascii")
        reply = download_message(encoded_pdf)
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.getheader.return_value = "text/event-stream"
        event_stream = BytesIO(b"event: message\ndata: " + json.dumps(reply).encode() + b"\n\n")
        response.readline.side_effect = event_stream.readline

        output = StringIO()
        with redirect_stdout(output):
            main(["--pdf", str(SYNTHETIC_RESUME), "--drive-pdf-id", FAKE_FILE_ID])

        authorize.assert_called_once_with(FAKE_FILE_ID)
        connect.assert_called_once_with("drivemcp.googleapis.com", timeout=20)
        request = connect.return_value.request
        request.assert_called_once()
        method, url_path, body, headers = request.call_args.args
        self.assertEqual(method, "POST")
        self.assertEqual(url_path, "/mcp/v1self")
        self.assertEqual(headers["Authorization"], "Bearer mock-token")
        self.assertEqual(json.loads(body)["params"], {
            "name": "download_file_content",
            "arguments": {"fileId": FAKE_FILE_ID},
        })
        self.assertEqual(json.loads(output.getvalue()), {
            "sha256_matches": True,
            "page_text_and_numbers_match": True,
        })

    @patch("integrations.google_drive_mcp.HTTPSConnection")
    def test_denied_download_stops_after_one_request(self, connect):
        response = connect.return_value.getresponse.return_value
        for status in (403, 404):
            with self.subTest(status=status):
                connect.reset_mock()
                response.status = status
                with self.assertRaisesRegex(DriveMcpError, f"HTTP {status}"):
                    download_pdf("mock-token", FAKE_FILE_ID)
                connect.return_value.request.assert_called_once()
                response.read.assert_not_called()

    @patch("integrations.google_drive_mcp.HTTPSConnection")
    def test_rejects_malformed_base64_or_unexpected_file(self, connect):
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.getheader.return_value = "application/json"
        for reply in (download_message("%%%"), download_message("%%%", "wrong-id")):
            with self.subTest(reply=reply):
                response.read.return_value = json.dumps(reply).encode()
                with self.assertRaises(DriveMcpError):
                    download_pdf("mock-token", FAKE_FILE_ID)

    @unittest.skipUnless(find_spec("pypdf"), "PDF 검증에는 pypdf가 필요합니다.")
    @patch("review.demos.authorize_drive_file", return_value="mock-token")
    @patch("review.demos.download_pdf")
    def test_cli_reports_hash_mismatch_even_when_page_text_matches(self, download, authorize):
        download.return_value = SYNTHETIC_RESUME.read_bytes() + b"\n"
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as error:
                main(["--pdf", str(SYNTHETIC_RESUME), "--drive-pdf-id", FAKE_FILE_ID])

        self.assertEqual(error.exception.code, 1)
        self.assertEqual(json.loads(output.getvalue()), {
            "sha256_matches": False,
            "page_text_and_numbers_match": True,
        })
