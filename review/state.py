from operator import add
from typing import Annotated, Literal, TypedDict

Position = Literal["advance", "conditional", "hold"]

class Opinion(TypedDict):
    position: Position
    reason: str

class Evidence(TypedDict):
    technical: str
    compensation: str

class ScreeningState(TypedDict, total=False):
    candidate_id: str
    applicant_name: str
    target_role: str
    years_of_exp: int
    facts: Evidence
    resume_facts: dict[str, object]
    tech_review: Opinion
    hr_review: Opinion
    tech_reply: Opinion
    hr_reply: Opinion
    conflict_reasons: Annotated[list[str], add]
    is_consensus: bool
    reconciliation_attempts: int
    history: Annotated[list[str], add]
    outcome: str
    final_decision: Literal["합격", "불합격", "조건부합격"]
    interview_questions: list[str]
    notion_url: str
