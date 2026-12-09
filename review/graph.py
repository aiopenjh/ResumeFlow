from dataclasses import dataclass
from typing import Callable, Literal
from langgraph.graph import END, START, StateGraph

from .state import Evidence, Opinion, ScreeningState

MAX_RECONCILIATIONS = 2
ROLE = Literal["tech", "hr"]

@dataclass(frozen=True)
class ReviewInputs:
    verify: Callable[[str], Evidence]
    review: Callable[[ROLE, Evidence], Opinion]
    respond: Callable[[ROLE, Evidence, Opinion, Opinion, int], Opinion]

def build_graph(inputs: ReviewInputs, *, checkpointer=None):
    def verify(state: ScreeningState):
        return {"facts": inputs.verify(state["candidate_id"]), "history": ["verify"]}

    verification = StateGraph(ScreeningState)
    verification.add_node("verify", verify)
    verification.add_edge(START, "verify")
    verification.add_edge("verify", END)
    verifier = verification.compile()

    def verification_node(state: ScreeningState):
        result = verifier.invoke({"candidate_id": state["candidate_id"]})
        return {"facts": result["facts"], "history": ["verify"]}

    def chair(state: ScreeningState):
        if "facts" not in state:
            return {"reconciliation_attempts": 0, "history": ["chair"]}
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
        return {"is_consensus": state["tech_reply"]["position"] == state["hr_reply"]["position"],
                "history": ["compare"]}

    def reconcile(state: ScreeningState):
        return {"reconciliation_attempts": state["reconciliation_attempts"] + 1,
                "history": ["reconcile"]}

    def finish(state: ScreeningState):
        outcome = state["tech_reply"]["position"] if state["is_consensus"] else "human_review"
        return {"outcome": outcome, "history": ["finish"]}

    def from_chair(state: ScreeningState):
        return ["tech_reply", "hr_reply"] if "facts" in state else "verification"

    def from_compare(state: ScreeningState):
        if state["is_consensus"] or state["reconciliation_attempts"] >= MAX_RECONCILIATIONS:
            return "finish"
        return "reconcile"

    builder = StateGraph(ScreeningState)
    for name, node in (
        ("chair", chair), ("verification", verification_node), ("tech", tech), ("hr", hr),
        ("tech_reply", tech_reply), ("hr_reply", hr_reply), ("compare", compare),
        ("reconcile", reconcile), ("finish", finish),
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
    builder.add_edge("finish", END)
    return builder.compile(checkpointer=checkpointer)
