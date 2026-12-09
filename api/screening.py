from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEMO_PDF = PROJECT_ROOT / "tests" / "fixtures" / "synthetic-resume.pdf"
DEMO_SALARIES = {"in_band": 45_000_000, "negotiable": 55_000_000, "unresolved": None}
router = APIRouter(prefix="/v1/candidate")


class ScreeningRequest(BaseModel):
    scenario: Literal["in_band", "negotiable", "unresolved"] = "in_band"
    pdf_path: str = "tests/fixtures/synthetic-resume.pdf"
    drive_file_id: str | None = None


def job_config(job_id: str):
    return {"configurable": {"thread_id": job_id}}


async def read_dossier(graph, job_id: str):
    snapshot = await graph.aget_state(job_config(job_id))
    if not snapshot.values:
        return None
    result = snapshot.values.copy()
    result.pop("pdf_path", None)
    result.pop("drive_file_id", None)
    return result


@router.post("/screen", status_code=status.HTTP_201_CREATED)
async def screen(payload: ScreeningRequest, request: Request):
    job_id = uuid4().hex
    graph = request.app.state.graph
    initial_state = {
        "job_id": job_id,
        "candidate_id": payload.scenario,
        "target_role": "백엔드 개발자",
        "years_of_exp": 3,
        "desired_salary_krw": DEMO_SALARIES[payload.scenario],
    }
    if payload.drive_file_id is not None:
        if payload.drive_file_id != request.app.state.authorized_drive_id:
            raise HTTPException(status_code=422, detail="사전에 승인된 가상 Drive PDF만 사용할 수 있습니다.")
        initial_state["drive_file_id"] = payload.drive_file_id
    else:
        requested_pdf = PROJECT_ROOT / payload.pdf_path
        if requested_pdf.resolve() != DEMO_PDF.resolve():
            raise HTTPException(status_code=422, detail="과제 데모에는 지정된 가상 PDF만 사용할 수 있습니다.")
        initial_state["pdf_path"] = str(DEMO_PDF)

    result = await graph.ainvoke(initial_state, job_config(job_id))
    return {"job_id": job_id, "outcome": result["outcome"], "is_consensus": result["is_consensus"]}


@router.get("/{thread_id}/dossier")
async def dossier(thread_id: str, request: Request):
    result = await read_dossier(request.app.state.graph, thread_id)
    if result is None:
        raise HTTPException(status_code=404, detail="해당 심사 기록을 찾을 수 없습니다.")
    return result
