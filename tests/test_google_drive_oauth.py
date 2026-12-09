from base64 import urlsafe_b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from http.client import HTTPConnection
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from integrations.google_drive_oauth import DRIVE_FILE_SCOPE, authorize_drive_file


class GoogleDriveOAuthTests(unittest.TestCase):
    def simulate_google_callback(self, start_url):
        local = urlsplit(start_url)
        connection = HTTPConnection(local.hostname, local.port, timeout=5)
        try:
            connection.request("GET", local.path)
            response = connection.getresponse()
            self.assertEqual(response.status, 302)
            google_url = urlsplit(response.getheader("Location"))
            response.read()
            params = parse_qs(google_url.query)

            connection.request("GET", "/callback?state=wrong&code=fake")
            response = connection.getresponse()
            self.assertEqual(response.status, 400)
            response.read()

            callback_params = {
                "state": params["state"][0], "code": "mock-code",
                "picked_file_ids": "mock-file-id",
            }
            connection.request("GET", "/callback?" + urlencode(callback_params))
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            response.read()
            return google_url, params
        finally:
            connection.close()

    def run_fake_oauth(self, connect, login_hint=""):
        response = connect.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"access_token": "mock-token", "scope": DRIVE_FILE_SCOPE}).encode()

        with TemporaryDirectory() as directory, ThreadPoolExecutor(max_workers=1) as executor:
            client_file = Path(directory) / "fake-config.json"
            config = {"installed": {"client_id": "mock-id", "client_secret": "mock-secret"}}
            client_file.write_text(json.dumps(config), encoding="utf-8")
            browser_tasks = []

            def start_browser(url):
                task = executor.submit(self.simulate_google_callback, url)
                browser_tasks.append(task)

            with patch("integrations.google_drive_oauth.CLIENT_FILE", client_file), patch.dict(
                "os.environ", {"RESUMEFLOW_GOOGLE_LOGIN_HINT": login_hint}
            ):
                with patch("integrations.google_drive_oauth.webbrowser.open", side_effect=start_browser):
                    with redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as status:
                        self.assertEqual(authorize_drive_file("mock-file-id"), "mock-token")

            google_url, auth = browser_tasks[0].result(timeout=5)

        self.assertNotIn("mock-", output.getvalue())
        self.assertIn("지정한 가상 PDF 한 건이 선택되었습니다", status.getvalue())
        self.assertNotIn("mock-", status.getvalue())
        return google_url, auth

    @patch("integrations.google_drive_oauth.HTTPSConnection")
    def test_desktop_callback_uses_pkce_and_requests_only_drive_file(self, connect):
        google_url, auth = self.run_fake_oauth(connect)

        self.assertEqual(google_url.hostname, "accounts.google.com")
        self.assertEqual(auth["scope"], [DRIVE_FILE_SCOPE])
        self.assertEqual(auth["access_type"], ["online"])
        self.assertEqual(auth["code_challenge_method"], ["S256"])
        self.assertEqual(auth["prompt"], ["select_account consent"])
        self.assertNotIn("login_hint", auth)
        self.assertEqual(auth["trigger_onepick"], ["true"])
        self.assertEqual(auth["file_ids"], ["mock-file-id"])
        connect.assert_called_once_with("oauth2.googleapis.com", timeout=15)
        method, path, form, _ = connect.return_value.request.call_args.args
        self.assertEqual((method, path), ("POST", "/token"))
        fields = parse_qs(form)
        self.assertEqual(fields["code"], ["mock-code"])
        verifier = fields["code_verifier"][0]
        digest = sha256(verifier.encode("ascii")).digest()
        challenge = urlsafe_b64encode(digest).decode("ascii").rstrip("=")
        self.assertEqual(auth["code_challenge"], [challenge])

    @patch("integrations.google_drive_oauth.HTTPSConnection")
    def test_process_login_hint_keeps_the_picker_and_file_limit(self, connect):
        _, auth = self.run_fake_oauth(connect, login_hint="mock-owner@example.invalid")

        self.assertEqual(auth["login_hint"], ["mock-owner@example.invalid"])
        self.assertEqual(auth["prompt"], ["consent"])
        self.assertEqual(auth["scope"], [DRIVE_FILE_SCOPE])
        self.assertEqual(auth["trigger_onepick"], ["true"])
        self.assertEqual(auth["file_ids"], ["mock-file-id"])
        self.assertEqual(auth["code_challenge_method"], ["S256"])
