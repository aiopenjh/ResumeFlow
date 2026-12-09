from base64 import b64decode
from http.client import HTTPException, HTTPSConnection
import json


DRIVE_MCP_HOST = "drivemcp.googleapis.com"
# ResumeFlow의 CLI는 MCP 승인 폼을 표시하지 않으므로 Google의 Self-mode를 사용한다.
DRIVE_MCP_PATH = "/mcp/v1self"
MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class DriveMcpError(Exception):
    pass


def _read_response(response):
    content_type = response.getheader("Content-Type", "")
    if "text/event-stream" not in content_type.lower():
        body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise DriveMcpError("가상 PDF 검증의 응답 크기 한도를 초과했습니다.")
        return json.loads(body)

    event_lines = []
    bytes_read = 0
    while bytes_read <= MAX_RESPONSE_BYTES:
        line = response.readline(MAX_RESPONSE_BYTES - bytes_read + 1)
        if not line:
            break
        bytes_read += len(line)
        if bytes_read > MAX_RESPONSE_BYTES:
            break
        if line.startswith(b"data:"):
            event_lines.append(line[5:].strip())
        elif not line.strip() and event_lines:
            message = json.loads(b"\n".join(event_lines))
            if isinstance(message, dict) and message.get("id") == 1:
                return message
            event_lines = []

    raise DriveMcpError("Drive MCP에서 완전한 다운로드 응답을 받지 못했습니다.")


def _download_result(message: dict, file_id: str) -> bytes:
    result = message.get("result")
    if message.get("id") != 1 or not isinstance(result, dict) or result.get("isError"):
        raise DriveMcpError("Drive MCP 다운로드가 거부되었습니다. 등록된 앱의 파일 권한을 확인해 주세요.")

    file_content = result.get("structuredContent")
    if file_content is None:
        for item in result.get("content", []):
            if item.get("type") == "text":
                file_content = json.loads(item["text"])
                break

    if not isinstance(file_content, dict) or file_content.get("id") != file_id:
        raise DriveMcpError("Drive MCP 응답의 파일 ID가 요청한 파일과 일치하지 않습니다.")
    if file_content.get("mimeType") != "application/pdf":
        raise DriveMcpError("Drive MCP가 PDF 형식을 반환하지 않았습니다.")

    encoded = file_content.get("content")
    if not isinstance(encoded, str):
        raise DriveMcpError("Drive MCP가 PDF 원본 데이터를 반환하지 않았습니다.")
    pdf_bytes = b64decode(encoded, validate=True)
    if not pdf_bytes.startswith(b"%PDF-"):
        raise DriveMcpError("디코딩한 원본에서 PDF 헤더를 확인하지 못했습니다.")
    return pdf_bytes


def download_pdf(access_token: str, file_id: str) -> bytes:
    request_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "download_file_content", "arguments": {"fileId": file_id}},
    }
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    connection = HTTPSConnection(DRIVE_MCP_HOST, timeout=20)
    try:
        connection.request("POST", DRIVE_MCP_PATH, json.dumps(request_body), headers)
        response = connection.getresponse()
        if response.status in (403, 404):
            raise DriveMcpError(f"Drive MCP HTTP {response.status}. 이 앱에서 해당 파일을 열 수 있는지 확인해 주세요.")
        if response.status != 200:
            raise DriveMcpError(f"Drive MCP 요청에 실패했습니다 (HTTP {response.status}).")

        message = _read_response(response)
        return _download_result(message, file_id)
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        raise DriveMcpError("Drive MCP 다운로드 응답을 읽거나 Base64를 해석하지 못했습니다.") from None
    finally:
        connection.close()
