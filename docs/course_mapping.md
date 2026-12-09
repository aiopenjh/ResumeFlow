# 1차 튜터 실습과 구현 대응표

튜터 실습 코드는 `ax_study`의 `2dcf90e`를 기준으로 읽었습니다.

| 발제 | 수업 패턴 | ResumeFlow | 검증 |
| --- | --- | --- | --- |
| 4.1 상태·프롬프트 | `02_05`의 누적 상태, `langfuse/01`의 이름·`staging` 조회와 ChatPromptTemplate | `review/state.py`, `review/prompts.py`, `integrations/langfuse.py` | 역할별 입력, 빈 기준, 가짜 버전·변수 렌더링 |
| 4.2 하위 검증·연봉 도구 | 계층형 서브그래프, `mcp_server.py`의 도구 등록, `mcp_client.py`의 초기화·목록·호출 | `review/graph.py`, `review/verification.py`, `salary_mcp/server.py`, `integrations/mcp.py` | 원본 PDF 근거 쪽, 로컬 Streamable HTTP 응답 |
| 4.2 교차 평가 | `04_05`의 의견 교환, LangChain 구조화 출력 | `review/graph.py`, `review/reviewers.py`, `review/schemas.py` | 서로의 근거에 회신하는 가상 실행, 구조화 출력 대역 |
| 4.3 조건 분기·발행 | `04_03`의 조건부 엣지와 상태별 종료 | `review/graph.py`, `integrations/notion.py` | 조율 0·1·2회, 사람 검토, 카드 미리보기와 중복 발행 방지 대역 |
| 4.4 체크포인터·서빙 | `03_02`의 체크포인터와 `thread_id` | `db/checkpoints.py`, `main.py`, `api/screening.py`, `templates/dashboard.html` | 실제 HTTP 201·200·404와 PostgreSQL 재시작 복원 |
