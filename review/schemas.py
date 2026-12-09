from pydantic import BaseModel, Field

from .state import Position


class StructuredOpinion(BaseModel):
    position: Position
    reason: str = Field(min_length=1)


class StructuredChairSummary(BaseModel):
    summary: str = Field(min_length=1)
