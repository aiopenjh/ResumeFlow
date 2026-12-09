# ResumeFlow | 이력서 검토·면접 가이드 자동화

과제 1차 제출용 가상 심사 앱입니다. PDF 근거와 로컬 연봉 MCP를 확인한 뒤 실무·HR 의견을 교환하고, 판정과 면접 질문을 Notion 카드 미리보기로 보여 줍니다. 실제 채용에는 가상 자료와 정해 둔 평가 응답을 사용하지 않습니다.

```sh
python -m pip install -r requirements.txt
```

별도 터미널 두 개에서 다음 명령을 하나씩 실행합니다. 브라우저에서 [가상 심사 화면](http://127.0.0.1:8000/)을 열고 시나리오를 선택합니다.

```sh
python -m salary_mcp.server
python -m main
```

기본 화면은 메모리 저장을 사용합니다. PostgreSQL 체크포인트를 쓰려면 웹 서버 실행 프로세스에 `RESUMEFLOW_DATABASE_URL`을 설정합니다. 재시작 검증 스크립트는 로컬 `postgres:17-alpine` 이미지로 테스트 전용 컨테이너를 실행하고 종료합니다.

```sh
python -m unittest discover -s tests -v
python tests/phase_1_http_smoke.py --postgres
```

모델 설정은 `gpt-6-luna`이며 기본 데모는 가상 응답으로 실행됩니다. 공개 저장소에는 가상 자료만 포함합니다. 실제·모의 검증 범위는 [1차 결과 보고서](docs/phase-1-report.md)에서 확인할 수 있습니다.
