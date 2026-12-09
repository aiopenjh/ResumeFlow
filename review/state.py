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
    facts: Evidence
    tech_review: Opinion
    hr_review: Opinion
    tech_reply: Opinion
    hr_reply: Opinion
    is_consensus: bool
    reconciliation_attempts: int
    history: Annotated[list[str], add]
    outcome: str
