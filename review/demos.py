import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re

from integrations.google_drive_mcp import DriveMcpError, download_pdf
from integrations.google_drive_oauth import GoogleOAuthError, authorize_drive_file
from .graph import build_graph, build_verification_graph, ReviewInputs
from .verification import verify_pdf

CASES = {
    "in_band": {"technical": "가상 PDF 1쪽: API 구축 사례", "compensation": "within"},
    "negotiable": {"technical": "가상 PDF 1쪽: 테스트 자동화 사례", "compensation": "discuss"},
    "unresolved": {"technical": "가상 PDF 1쪽: 데이터 처리 사례", "compensation": "no_evidence"},
}

def verify(candidate_id):
    return CASES[candidate_id].copy()

def review(role, facts):
    if role == "tech":
        if facts["technical"].startswith("확인 필요"):
            return {"position": "hold", "reason": facts["technical"]}
        return {"position": "advance", "reason": facts["technical"]}
    position = "advance" if facts["compensation"] == "within" else "hold"
    return {"position": position, "reason": "처우 근거: " + facts["compensation"]}

def respond(role, facts, own, peer, attempts):
    # Scripted outcomes exercise graph routing; they do not model hiring policy.
    position = own["position"]
    if facts["compensation"] == "discuss" and attempts >= 1:
        position = "conditional"
    return {"position": position,
            "reason": f"{role} 응답 | 자기 의견: {own['position']} | 상대 근거 검토: {peer['reason']} | 현재 의견: {position}"}

DEMO_INPUTS = ReviewInputs(verify, review, respond)


def compare_drive_pdf(file_id: str, local_path: str) -> dict[str, bool]:
    local_bytes = Path(local_path).read_bytes()
    local_result = verify_pdf(BytesIO(local_bytes))
    if local_result["status"] != "읽음" or len(local_result["pages"]) != 2:
        raise DriveMcpError("비교하려면 텍스트를 읽을 수 있는 두 쪽짜리 로컬 가상 PDF가 필요합니다.")

    token = authorize_drive_file(file_id)
    drive_bytes = download_pdf(token, file_id)
    drive_result = verify_pdf(BytesIO(drive_bytes))

    same_hash = sha256(local_bytes).digest() == sha256(drive_bytes).digest()
    same_pages = drive_result["status"] == "읽음" and local_result["pages"] == drive_result["pages"]
    return {"sha256_matches": same_hash, "page_text_and_numbers_match": same_pages}


def main(argv=None):
    parser = argparse.ArgumentParser(description="ResumeFlow 가상 심사 데모")
    parser.add_argument("--pdf", help="검증할 로컬 가상 PDF 경로")
    parser.add_argument("--drive-pdf-id", help="공식 Drive MCP에서 비교할 가상 PDF 한 건의 ID")
    args = parser.parse_args(argv)

    if args.drive_pdf_id is not None:
        if args.pdf is None or re.fullmatch(r"[A-Za-z0-9_-]+", args.drive_pdf_id) is None:
            parser.error("Drive 검증에는 --pdf 경로와 올바른 --drive-pdf-id가 필요합니다.")
        try:
            comparison = compare_drive_pdf(args.drive_pdf_id, args.pdf)
        except ModuleNotFoundError as error:
            if error.name == "pypdf":
                parser.exit(2, "PDF 검증에는 pypdf가 필요합니다.\n")
            raise
        except OSError:
            parser.exit(2, "로컬 가상 PDF를 읽을 수 없습니다.\n")
        except (DriveMcpError, GoogleOAuthError) as error:
            parser.exit(2, str(error) + "\n")

        print(json.dumps(comparison, ensure_ascii=False, indent=2))
        if not all(comparison.values()):
            parser.exit(1)
        return

    if args.pdf is not None:
        verifier = build_verification_graph(DEMO_INPUTS)
        try:
            result = verifier.invoke({"pdf_path": args.pdf})
        except ModuleNotFoundError as error:
            if error.name == "pypdf":
                parser.exit(2, "PDF 검증에는 pypdf가 필요합니다.\n")
            raise

        print(json.dumps(result["resume_facts"], ensure_ascii=False, indent=2))
        return

    graph = build_graph(DEMO_INPUTS)
    for candidate_id in CASES:
        result = graph.invoke({"candidate_id": candidate_id})
        print(f"{candidate_id}: {result['outcome']} / 조율 {result['reconciliation_attempts']}회"
              f" / 합의={result['is_consensus']}")

if __name__ == "__main__":
    main()
