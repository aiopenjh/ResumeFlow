from dataclasses import dataclass
from typing import Awaitable, Callable, Literal
from langgraph.graph import END, START, StateGraph

from integrations.notion import build_card_preview
from .state import Evidence, Opinion, ScreeningState
from .verification import verify_pdf

MAX_RECONCILIATIONS = 2
ROLE = Literal["tech", "hr"]

@dataclass(frozen=True)
class ReviewInputs:
    verify: Callable[[str], Evidence]
    review: Callable[[ROLE, Evidence], Opinion]
    respond: Callable[[ROLE, Evidence, Opinion, Opinion, int], Opinion]
    verify_document: Callable[[ScreeningState], Awaitable[ScreeningState]] | None = None
    summarize: Callable[[ScreeningState], str] | None = None
    prompt_versions: dict[str, int] | None = None

def build_verification_graph(inputs: ReviewInputs):
    def verify(state: ScreeningState):
        if "pdf_path" in state:
            resume_facts = verify_pdf(state["pdf_path"])
            return {"resume_facts": resume_facts, "history": ["verify"]}

        return {"facts": inputs.verify(state["candidate_id"]), "history": ["verify"]}

    async def verify_document(state: ScreeningState):
        result = await inputs.verify_document(state)
        result["history"] = ["verify"]
        return result

    verification = StateGraph(ScreeningState)
    if inputs.verify_document is None:
        verification.add_node("verify", verify)
    else:
        verification.add_node("verify", verify_document)
    verification.add_edge(START, "verify")
    verification.add_edge("verify", END)
    return verification.compile()


def build_graph(inputs: ReviewInputs, *, checkpointer=None):
    verifier = build_verification_graph(inputs)

    def verification_node(state: ScreeningState):
        result = verifier.invoke({"candidate_id": state["candidate_id"]})
        return {"facts": result["facts"], "history": ["verify"]}

    async def document_verification_node(state: ScreeningState):
        result = await verifier.ainvoke(state)
        return {
            "facts": result["facts"],
            "resume_facts": result["resume_facts"],
            "salary_evidence": result["salary_evidence"],
            "history": ["verify"],
        }

    def chair(state: ScreeningState):
        if "facts" not in state:
            result = {"reconciliation_attempts": 0, "history": ["chair"]}
            if inputs.prompt_versions is not None:
                result["prompt_versions"] = inputs.prompt_versions
            return result
        return {
            "tech_review": state["tech_reply"],
            "hr_review": state["hr_reply"],
            "history": ["chair"],
        }

    def tech(state: ScreeningState):
        return {"tech_review": inputs.review("tech", state["facts"]), "history": ["tech"]}

    def hr(state: ScreeningState):
        return {"hr_review": inputs.review("hr", state["facts"]), "history": ["hr"]}

    def tech_reply(state: ScreeningState):
        return {
            "tech_reply": inputs.respond("tech", state["facts"], state["tech_review"],
                                         state["hr_review"], state["reconciliation_attempts"]),
            "history": ["tech_reply"],
        }

    def hr_reply(state: ScreeningState):
        return {
            "hr_reply": inputs.respond("hr", state["facts"], state["hr_review"],
                                       state["tech_review"], state["reconciliation_attempts"]),
            "history": ["hr_reply"],
        }

    def compare(state: ScreeningState):
        tech = state["tech_reply"]
        hr = state["hr_reply"]
        consensus = tech["position"] == hr["position"]
        result = {"is_consensus": consensus, "history": ["compare"]}
        if not consensus:
            reason = f"실무: {tech['reason']} / HR: {hr['reason']}"
            if reason not in state.get("conflict_reasons", []):
                result["conflict_reasons"] = [reason]
        return result

    def reconcile(state: ScreeningState):
        return {"reconciliation_attempts": state["reconciliation_attempts"] + 1,
                "history": ["reconcile"]}

    def finish(state: ScreeningState):
        outcome = state["tech_reply"]["position"] if state["is_consensus"] else "human_review"
        result = {"outcome": outcome, "history": ["finish"]}
        decisions = {"advance": "합격", "conditional": "조건부합격", "reject": "불합격"}
        if outcome in decisions:
            result["final_decision"] = decisions[outcome]
        if inputs.summarize is not None:
            result["chair_summary"] = inputs.summarize(state)
        result["interview_questions"] = [
            "주문 API에서 직접 맡은 설계 결정과 그 근거는 무엇인가요?",
            "통합 테스트로 확인한 실패 시나리오와 재현 방법은 무엇인가요?",
            "지원 직무의 역할과 희망 처우에서 추가로 확인할 조건은 무엇인가요?",
        ]
        return result

    def publish_preview(state: ScreeningState):
        return {"notion_preview": build_card_preview(state), "history": ["publish_preview"]}

    def from_chair(state: ScreeningState):
        return ["tech_reply", "hr_reply"] if "facts" in state else "verification"

    def from_compare(state: ScreeningState):
        if state["is_consensus"] or state["reconciliation_attempts"] >= MAX_RECONCILIATIONS:
            return "finish"
        return "reconcile"

    builder = StateGraph(ScreeningState)
    verification_step = verification_node
    if inputs.verify_document is not None:
        verification_step = document_verification_node
    for name, node in (
        ("chair", chair), ("verification", verification_step), ("tech", tech), ("hr", hr),
        ("tech_reply", tech_reply), ("hr_reply", hr_reply), ("compare", compare),
        ("reconcile", reconcile), ("finish", finish), ("publish_preview", publish_preview),
    ):
        builder.add_node(name, node)

    builder.add_edge(START, "chair")
    builder.add_conditional_edges("chair", from_chair, {
        "verification": "verification", "tech_reply": "tech_reply", "hr_reply": "hr_reply",
    })
    builder.add_edge("verification", "tech")
    builder.add_edge("verification", "hr")
    builder.add_edge(["tech", "hr"], "tech_reply")
    builder.add_edge(["tech", "hr"], "hr_reply")
    builder.add_edge(["tech_reply", "hr_reply"], "compare")
    builder.add_conditional_edges("compare", from_compare, {"finish": "finish", "reconcile": "reconcile"})
    builder.add_edge("reconcile", "chair")
    builder.add_edge("finish", "publish_preview")
    builder.add_edge("publish_preview", END)
    return builder.compile(checkpointer=checkpointer)
