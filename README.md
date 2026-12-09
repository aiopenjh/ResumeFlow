# ResumeFlow | 이력서 검토·면접 가이드 자동화

과제 제출 흐름의 첫 단계. 실제 채용 판단에 사용할 수 없다. 가상 자료와 정해 둔 실무·HR 응답으로 위원장, 검증 서브그래프, 상호 검토, 최대 두 번 조율만 확인한다. 즉시 합의 / 1회 뒤 조건부 합의 / 2회 뒤 미합의 세 가지가 포함된다. 미합의는 검토 필요다.

```sh
python -m pip install -r requirements.txt
python -m review.demos
python -m unittest discover -s tests -v
```

모델 설정: 앱 API 모델은 `gpt-6-luna`로 지정하며, 모의 실행은 모델을 호출하지 않는다.

미구현: 실제 이력서 PDF, gpt-6-luna 연동, Langfuse, Streamable HTTP 연봉 MCP, Drive·Notion MCP, FastAPI/Uvicorn/Pydantic 웹/API, Jinja2, PostgreSQL. 저장 시험은 메모리 체크포인터만 사용한다. 규칙 우선 포트폴리오 기능은 이 데모에 넣지 않았다.

공개 저장소에는 가상 사례만 포함한다.
