import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from functools import partial
import os
from pathlib import Path
import sys

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
import uvicorn

from api.screening import read_dossier, router
from db.checkpoints import open_checkpointer
from review.demos import DEMO_INPUTS
from review.graph import ReviewInputs, build_graph
from review.verification import verify_screening_document


templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")


def create_app(
    database_url: str | None = None,
    *,
    salary_port: int = 8765,
    review_inputs: ReviewInputs = DEMO_INPUTS,
    authorized_drive_id: str | None = None,
    drive_download=None,
) -> FastAPI:
    if (authorized_drive_id is None) != (drive_download is None):
        raise ValueError("Drive는 승인된 파일 ID와 다운로더를 함께 설정해야 합니다.")

    @asynccontextmanager
    async def lifespan(application):
        async with open_checkpointer(database_url) as checkpointer:
            verify_document = partial(verify_screening_document, salary_port=salary_port, drive_download=drive_download)
            inputs = replace(review_inputs, verify_document=verify_document)
            application.state.graph = build_graph(inputs, checkpointer=checkpointer)
            application.state.checkpointer = checkpointer
            yield

    application = FastAPI(title="ResumeFlow 가상 이력서 심사", lifespan=lifespan)
    application.state.authorized_drive_id = authorized_drive_id
    application.include_router(router)

    @application.get("/health")
    async def health():
        storage = "memory"
        if database_url is not None:
            storage = "postgresql"
        return {"status": "ok", "checkpoint_storage": storage}

    @application.get("/", include_in_schema=False)
    async def dashboard(request: Request, job_id: str | None = None):
        jobs = []
        seen = set()
        async for saved in request.app.state.checkpointer.alist(None, limit=250):
            saved_id = saved.config["configurable"]["thread_id"]
            if saved_id in seen:
                continue
            seen.add(saved_id)
            values = saved.checkpoint["channel_values"]
            if "notion_preview" in values:
                jobs.append(values["notion_preview"])
            if len(jobs) == 20:
                break

        selected = None
        if job_id:
            selected = await read_dossier(request.app.state.graph, job_id)
        context = {"jobs": jobs, "dossier": selected, "not_found": bool(job_id and selected is None)}
        return templates.TemplateResponse(request=request, name="dashboard.html", context=context)

    return application


app = create_app(
    os.environ.get("RESUMEFLOW_DATABASE_URL"),
    salary_port=int(os.environ.get("RESUMEFLOW_SALARY_MCP_PORT", "8765")),
)


if __name__ == "__main__":
    port = int(os.environ.get("RESUMEFLOW_API_PORT", "8000"))
    config = uvicorn.Config(app, host="127.0.0.1", port=port)
    server = uvicorn.Server(config)
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(server.serve())
