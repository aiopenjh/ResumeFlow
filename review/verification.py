import asyncio
from io import BytesIO

from integrations.google_drive_mcp import DriveMcpError
from integrations.mcp import call_salary_band


def verify_pdf(pdf_source: str | BytesIO) -> dict[str, object]:
    """로컬 PDF의 텍스트와 확인이 필요한 쪽을 기록한다."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    pages = []
    issues = []

    try:
        with PdfReader(pdf_source) as reader:
            for page_number, page in enumerate(reader.pages, start=1):
                try:
                    text = page.extract_text().strip()
                except (PdfReadError, OSError, ValueError, NotImplementedError):
                    issues.append({"page_number": page_number, "reason": "쪽을 읽을 수 없음"})
                    continue

                if not text:
                    issues.append({"page_number": page_number, "reason": "추출할 텍스트 없음"})
                    continue

                pages.append({"page_number": page_number, "text": text})
    except (PdfReadError, OSError, ValueError, NotImplementedError):
        issues.append({"page_number": None, "reason": "PDF를 읽을 수 없음"})

    if not pages and not issues:
        issues.append({"page_number": None, "reason": "PDF에 페이지 없음"})

    status = "읽음"
    if issues:
        status = "확인 필요"

    return {"status": status, "pages": pages, "issues": issues}


async def verify_screening_document(state, *, salary_port=8765, drive_download=None):
    """가상 PDF에서 확인한 쪽과 로컬 연봉 도구 응답을 상위 상태로 돌려준다."""
    if "drive_file_id" in state:
        source = "drive_mcp"
        try:
            if drive_download is None:
                raise DriveMcpError("Drive 검증에 승인된 다운로더가 필요합니다.")
            pdf_bytes = await asyncio.to_thread(drive_download, state["drive_file_id"])
            pdf = verify_pdf(BytesIO(pdf_bytes))
        except DriveMcpError:
            pdf = {"status": "확인 필요", "pages": [], "issues": [{"reason": "Drive 파일을 읽지 못함"}]}
    else:
        source = "local_pdf"
        pdf = verify_pdf(state["pdf_path"])

    technical = "확인 필요: 주문 API 설계의 원문 근거를 찾지 못했습니다."
    evidence = []
    for page in pdf["pages"]:
        if "Order API design" in page["text"]:
            page_number = page["page_number"]
            evidence.append({"page_number": page_number, "excerpt": "Order API design"})
            technical = f"{page_number}쪽: 주문 API 설계 근거 확인"
            break
    if pdf["status"] != "읽음":
        technical = "확인 필요: PDF에서 읽을 수 없는 부분이 있습니다."

    salary = await call_salary_band(
        state.get("target_role"), state.get("years_of_exp"), state.get("desired_salary_krw"), port=salary_port
    )
    compensation = "no_evidence"
    if salary["status"] == "범위 내":
        compensation = "within"
    elif salary["status"] in ("범위 미만", "범위 초과"):
        compensation = "discuss"

    return {
        "facts": {"technical": technical, "compensation": compensation},
        "resume_facts": {"status": pdf["status"], "source": source, "evidence": evidence, "issues": pdf["issues"]},
        "salary_evidence": salary,
    }
