import argparse
import asyncio
import json

from httpx2 import AsyncClient, HTTPError
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError


async def call_salary_band(
    target_role: str | None,
    years_of_exp: int | None,
    desired_salary_krw: int | None,
    *,
    port: int = 8765,
) -> dict[str, str | int]:
    """로컬 연봉 MCP 도구를 호출하고 결과를 반환한다."""
    server_url = f"http://127.0.0.1:{port}/mcp"
    tool_name = "check_salary_band"
    arguments = {
        "target_role": target_role,
        "years_of_exp": years_of_exp,
        "desired_salary_krw": desired_salary_krw,
    }

    try:
        async with asyncio.timeout(5):
            async with AsyncClient(trust_env=False, timeout=5) as http_client:
                async with streamable_http_client(server_url, http_client=http_client) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        tools = await session.list_tools()

                        tool_available = False
                        for tool in tools.tools:
                            if tool.name == tool_name:
                                tool_available = True
                                break
                        if not tool_available:
                            return {"status": "확인 필요", "reason": "mcp_tool_not_found"}

                        result = await session.call_tool(tool_name, arguments=arguments)
                        evidence = result.structured_content
                        if result.is_error or not isinstance(evidence, dict) or "status" not in evidence:
                            return {"status": "확인 필요", "reason": "mcp_tool_error"}
                        return evidence
    except (OSError, TimeoutError, HTTPError, MCPError, ExceptionGroup):
        return {"status": "확인 필요", "reason": "mcp_unavailable"}


def main():
    parser = argparse.ArgumentParser(description="ResumeFlow 가상 연봉 MCP 호출")
    parser.add_argument("--target-role")
    parser.add_argument("--years-of-exp", type=int)
    parser.add_argument("--desired-salary-krw", type=int, help="희망 연봉(연간 원 단위)")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    result = asyncio.run(call_salary_band(
        target_role=args.target_role,
        years_of_exp=args.years_of_exp,
        desired_salary_krw=args.desired_salary_krw,
        port=args.port,
    ))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
