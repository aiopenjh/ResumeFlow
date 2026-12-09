import base64
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit
import webbrowser


DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"
CLIENT_FILE = Path(__file__).resolve().parents[1] / ".env.google-drive.json"


class GoogleOAuthError(Exception):
    pass


def authorize_drive_file(file_id: str) -> str:
    """Google 데스크톱 OAuth를 통해 이번 실행에서만 쓸 토큰을 받는다."""
    try:
        client = json.loads(CLIENT_FILE.read_text(encoding="utf-8-sig"))["installed"]
        client_id = client["client_id"]
        client_secret = client["client_secret"]
        if not isinstance(client_id, str) or not client_id or not isinstance(client_secret, str) or not client_secret:
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise GoogleOAuthError("데스크톱 OAuth 설정 파일을 확인해 주세요.") from None

    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    digest = sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    callback = {}

    class CallbackHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            # 콜백 URL에는 인가 코드가 있으므로 요청 로그를 남기지 않는다.
            pass

        def do_GET(self):
            request_url = urlsplit(self.path)
            if request_url.path == "/start":
                self.send_response(302)
                self.send_header("Location", auth_url)
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return

            if request_url.path != "/callback":
                self.send_error(404)
                return

            params = parse_qs(request_url.query)
            if params.get("state") != [state]:
                self.send_error(400)
                return

            callback.update(params)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write("Google 응답을 받았습니다. ResumeFlow 터미널 결과를 확인해 주세요.".encode("utf-8"))

    class CallbackServer(HTTPServer):
        def handle_error(self, request, client_address):
            # 로컬 요청 내용이 예외 로그로 출력되지 않도록 한다.
            pass

    try:
        with CallbackServer(("127.0.0.1", 0), CallbackHandler) as server:
            loopback = f"http://127.0.0.1:{server.server_port}"
            redirect_uri = f"{loopback}/callback"
            auth_params = {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": DRIVE_FILE_SCOPE,
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "access_type": "online",
                "prompt": "select_account consent",
                "trigger_onepick": "true",
                "mimetypes": "application/pdf",
                "file_ids": file_id,
            }
            login_hint = os.environ.get("RESUMEFLOW_GOOGLE_LOGIN_HINT", "").strip()
            if login_hint:
                auth_params["login_hint"] = login_hint
                auth_params["prompt"] = "consent"
            auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(auth_params)
            start_url = f"{loopback}/start"
            print(f"Google 로그인·동의 대기 중: {start_url}", flush=True)
            webbrowser.open(start_url)

            server.timeout = 0.5
            deadline = monotonic() + 180
            while not callback and monotonic() < deadline:
                server.handle_request()
    except OSError:
        raise GoogleOAuthError("브라우저 또는 로컬 OAuth 콜백을 열 수 없습니다.") from None

    codes = callback.get("code", [])
    if not callback:
        raise GoogleOAuthError("제한 시간 안에 Google 승인 응답을 받지 못했습니다.")
    if "error" in callback or len(codes) != 1:
        raise GoogleOAuthError("Google에서 OAuth 승인이 완료되지 않았습니다.")
    if callback.get("picked_file_ids") != [file_id]:
        raise GoogleOAuthError("Google Picker에서 지정한 가상 PDF 한 건을 선택해야 합니다.")
    print("Google Picker에서 지정한 가상 PDF 한 건이 선택되었습니다.", file=sys.stderr, flush=True)

    token_fields = {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": codes[0],
        "code_verifier": verifier,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }
    connection = HTTPSConnection("oauth2.googleapis.com", timeout=15)
    try:
        connection.request(
            "POST", "/token", urlencode(token_fields),
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise GoogleOAuthError(f"Google 토큰 교환에 실패했습니다 (HTTP {response.status}).")
        token_data = json.loads(response.read(65536))
        token = token_data["access_token"]
        scopes = token_data["scope"].split()
        if not isinstance(token, str) or not token or scopes != [DRIVE_FILE_SCOPE]:
            raise GoogleOAuthError("Google이 반환한 토큰의 권한이 drive.file 단일 범위와 일치하지 않습니다.")
        return token
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        raise GoogleOAuthError("Google 토큰 응답을 확인하지 못했습니다.") from None
    finally:
        connection.close()
