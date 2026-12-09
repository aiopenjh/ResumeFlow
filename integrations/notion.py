def build_card_preview(state):
    """검증된 심사 결과로 외부 발행 전 확인할 카드 데이터를 만든다."""
    return {
        "job_id": state.get("job_id", state["candidate_id"]),
        "title": f"ResumeFlow 가상 심사 · {state['candidate_id']}",
        "decision": state.get("final_decision", "검토 필요"),
        "consensus": state["is_consensus"],
        "tech_opinion": state["tech_reply"]["reason"],
        "hr_opinion": state["hr_reply"]["reason"],
        "interview_questions": state["interview_questions"],
    }


async def publish_card(preview, gateway):
    """발행 전에 작업 ID를 확인한다. 조회 실패는 그대로 반환되어 재발행을 막는다."""
    existing_url = await gateway.find_by_job_id(preview["job_id"])
    if existing_url:
        return existing_url
    return await gateway.create_card(preview)
