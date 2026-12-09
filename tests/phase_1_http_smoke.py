"""ResumeFlow 서버의 실제 loopback HTTP와 일회용 PostgreSQL을 검증한다."""

import argparse
from contextlib import contextmanager
import json
import os
import secrets
import socket
import subprocess
import sys
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


opener = build_opener(ProxyHandler({}))


def available_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request(url, body=None):
    data = None
    if body is not None:
        data = json.dumps(body).encode()
    req = Request(url, data=data, headers={"Content-Type": "application/json"})
    with opener.open(req, timeout=15) as response:
        text = response.read().decode("utf-8")
        if response.headers.get_content_type() == "application/json":
            return json.loads(text)
        return text


@contextmanager
def start_module(module, args, port, *, env=None):
    command = [sys.executable, "-X", "utf8", "-B", "-m", module, *args]
    with subprocess.Popen(command, env=env) as process:
        try:
            deadline = monotonic() + 20
            while monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"{module} 서버 시작 실패")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                        break
                except OSError:
                    sleep(0.1)
            else:
                raise RuntimeError(f"{module} 서버 시작 시간 초과")
            yield
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=10)


@contextmanager
def start_postgres(enabled):
    if not enabled:
        yield None
        return

    name = f"resumeflow-phase1-{secrets.token_hex(6)}"
    password = secrets.token_hex(24)
    env = dict(os.environ, POSTGRES_PASSWORD=password)
    subprocess.run([
        "docker", "run", "-d", "--rm", "--pull", "never", "--name", name,
        "-e", "POSTGRES_PASSWORD", "-e", "POSTGRES_DB=resumeflow_demo",
        "-p", "127.0.0.1::5432", "postgres:17-alpine",
    ], env=env, check=True, stdout=subprocess.DEVNULL)

    try:
        binding = subprocess.check_output(["docker", "port", name, "5432/tcp"], text=True).strip()
        port = int(binding.rsplit(":", 1)[1])
        deadline = monotonic() + 30
        while monotonic() < deadline:
            readiness = subprocess.run([
                "docker", "exec", name, "pg_isready", "-h", "127.0.0.1", "-U", "postgres", "-d", "resumeflow_demo",
            ], stdout=subprocess.DEVNULL)
            if readiness.returncode == 0:
                break
            sleep(0.3)
        else:
            raise RuntimeError("일회용 PostgreSQL 시작 시간 초과")

        yield f"postgresql://postgres:{password}@127.0.0.1:{port}/resumeflow_demo"
    finally:
        subprocess.run(["docker", "stop", "--time", "5", name], check=True, stdout=subprocess.DEVNULL)


def salary_cli(port, *args):
    command = [
        sys.executable, "-X", "utf8", "-B", "-m", "integrations.mcp", "--port", str(port),
        "--target-role", "백엔드 개발자", "--years-of-exp", "3", *args,
    ]
    output = subprocess.check_output(command, encoding="utf-8", timeout=12)
    return json.loads(output)


def check_screening(url, scenario, outcome, attempts, salary_status, consensus):
    started = request(url + "/v1/candidate/screen", {"scenario": scenario})
    job_id = started["job_id"]
    dossier = request(f"{url}/v1/candidate/{job_id}/dossier")
    assert dossier["outcome"] == outcome
    assert dossier["reconciliation_attempts"] == attempts
    assert dossier["is_consensus"] is consensus
    assert dossier["history"].count("verify") == 1
    assert dossier["history"].count("reconcile") == attempts
    assert len(dossier["conflict_reasons"]) == len(set(dossier["conflict_reasons"]))
    assert dossier["resume_facts"]["evidence"] == [{"page_number": 1, "excerpt": "Order API design"}]
    assert dossier["salary_evidence"]["status"] == salary_status
    card = dossier["notion_preview"]
    assert len(card["interview_questions"]) == 3
    assert "상대 근거 검토" in card["tech_opinion"] and "상대 근거 검토" in card["hr_opinion"]
    assert "pdf_path" not in dossier and "notion_url" not in dossier
    if not consensus:
        assert card["decision"] == "검토 필요" and "final_decision" not in dossier
    html = request(f"{url}/?job_id={job_id}")
    assert all(text in html for text in (job_id, "심사 상세", "심사 이력", "Notion 카드 미리보기", card["decision"]))
    return job_id, dossier


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--postgres", action="store_true", help="일회용 Docker PostgreSQL까지 사용")
    args = parser.parse_args()
    api_port = available_port()
    salary_port = available_port()
    while salary_port == api_port:
        salary_port = available_port()
    url = f"http://127.0.0.1:{api_port}"
    env = dict(os.environ, RESUMEFLOW_API_PORT=str(api_port), RESUMEFLOW_SALARY_MCP_PORT=str(salary_port))
    env.pop("RESUMEFLOW_DATABASE_URL", None)

    with start_postgres(args.postgres) as database_url:
        if database_url:
            env["RESUMEFLOW_DATABASE_URL"] = database_url

        with start_module("salary_mcp.server", ["--port", str(salary_port)], salary_port):
            for amount, expected in (("45000000", "범위 내"), ("55000000", "범위 초과"), ("35000000", "범위 미만")):
                result = salary_cli(salary_port, "--desired-salary-krw", amount)
                assert result["status"] == expected and result["rule_id"] == "DEMO-BACKEND-3-5", result
                print(f"연봉 {amount}원 → {expected}", flush=True)
            assert salary_cli(salary_port) == {"status": "확인 필요", "reason": "missing_input"}

            with start_module("main", [], api_port, env=env):
                cases = (
                    ("in_band", "advance", 0, "범위 내", True),
                    ("negotiable", "conditional", 1, "범위 초과", True),
                    ("unresolved", "human_review", 2, "확인 필요", False),
                )
                saved = {}
                for case in cases:
                    job_id, dossier = check_screening(url, *case)
                    saved[job_id] = dossier
                    print(f"심사 {case[0]} → {dossier['notion_preview']['decision']} / 조율 {case[2]}회", flush=True)

                try:
                    request(url + "/v1/candidate/not-found/dossier")
                    raise AssertionError("없는 작업을 조회했습니다.")
                except HTTPError as error:
                    assert error.code == 404

            if args.postgres:
                with start_module("main", [], api_port, env=env):
                    assert request(url + "/health")["checkpoint_storage"] == "postgresql"
                    for job_id, dossier in saved.items():
                        assert request(f"{url}/v1/candidate/{job_id}/dossier") == dossier
                    print(f"웹 서버 재시작 뒤 PostgreSQL 작업 {len(saved)}건 일치", flush=True)

        stopped = salary_cli(salary_port, "--desired-salary-krw", "45000000")
        assert stopped == {"status": "확인 필요", "reason": "mcp_unavailable"}
        print("연봉 MCP 중지 → 확인 필요", flush=True)
        with start_module("main", [], api_port, env=env):
            _, dossier = check_screening(url, "in_band", "human_review", 2, "확인 필요", False)
            assert dossier["salary_evidence"]["reason"] == "mcp_unavailable"
            print("연봉 MCP 중지 상태의 웹 심사 → 검토 필요", flush=True)


if __name__ == "__main__":
    main()
