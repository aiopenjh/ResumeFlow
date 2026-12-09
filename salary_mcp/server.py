import argparse

from mcp.server.mcpserver import MCPServer
from pydantic import StrictInt


mcp = MCPServer("ResumeFlow Salary Demo")

DEMO_TARGET_ROLE = "백엔드 개발자"
DEMO_MIN_YEARS = 3
DEMO_MAX_YEARS = 5
DEMO_MIN_SALARY_KRW = 40_000_000
DEMO_MAX_SALARY_KRW = 50_000_000
DEMO_RULE_ID = "DEMO-BACKEND-3-5"


@mcp.tool()
def check_salary_band(
    target_role: str | None = None,
    years_of_exp: StrictInt | None = None,
    desired_salary_krw: StrictInt | None = None,
) -> dict[str, str | int]:
    """가상 연봉표와 희망 연봉(연간 원)을 비교해 근거만 반환한다."""
    if not target_role or not target_role.strip() or years_of_exp is None or desired_salary_krw is None:
        return {"status": "확인 필요", "reason": "missing_input"}

    if years_of_exp < 0 or desired_salary_krw <= 0:
        return {"status": "확인 필요", "reason": "invalid_input"}

    if target_role.strip() != DEMO_TARGET_ROLE or not DEMO_MIN_YEARS <= years_of_exp <= DEMO_MAX_YEARS:
        return {"status": "확인 필요", "reason": "no_matching_demo_rule"}

    if desired_salary_krw < DEMO_MIN_SALARY_KRW:
        status = "범위 미만"
    elif desired_salary_krw > DEMO_MAX_SALARY_KRW:
        status = "범위 초과"
    else:
        status = "범위 내"

    return {
        "status": status,
        "rule_id": DEMO_RULE_ID,
        "target_role": DEMO_TARGET_ROLE,
        "years_of_exp": years_of_exp,
        "desired_salary_krw": desired_salary_krw,
        "band_min_krw": DEMO_MIN_SALARY_KRW,
        "band_max_krw": DEMO_MAX_SALARY_KRW,
    }


def main():
    parser = argparse.ArgumentParser(description="ResumeFlow 가상 연봉 MCP 서버")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    mcp.run(transport="streamable-http", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
