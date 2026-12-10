# b2b-api-mcp-wrapper — 규제 데이터 API + MCP 서버

세 개의 Apify 액터(`mfds-compliance`, `fda-aesthetic-maude`, `sec-edgar-form-d`)를
**하나의 FastAPI 서비스**로 감싸 REST와 MCP 양쪽에서 호출할 수 있게 한 패키지입니다.
RapidAPI / Render / Fly.io 배포를 전제로 만들었고, 액터 코어는 `app/vendor/`에 내장되어 있어
**Apify 런타임 없이, 네트워크 없이(MFDS) 단독 실행**됩니다.

## 엔드포인트

| 메서드 · 경로 | 무엇 | 과금 단위 |
|---|---|---|
| `POST /v1/mfds/compliance-check` | 화장품 성분 규제 판정 (오프라인·결정적) | `products_checked` |
| `POST /v1/fda/aesthetic-radar` | 510(k)·PMA·MAUDE·리콜 (openFDA 실시간) | `records` |
| `POST /v1/sec/edgar` | Form D · 공시 · XBRL (SEC 실시간) | `filings` |
| `POST /mcp` | 위 3개를 MCP JSON-RPC 2.0으로 | `tools/call` 응답에 동일 |
| `GET /mcp` | MCP SSE 세션(구형 클라이언트) | — |
| `GET /healthz` · `GET /` · `GET /openapi.json` | 인증 없이 열림(게이트웨이 프로브용) | — |
| `GET /.well-known/mcp/server-card.json` | MCP 서버 카드(정적 메타데이터, 스캔 없이 등재용) | — |
| `GET /v1/actors` · `GET /v1/meta/mfds-table` | 도구 카탈로그 · 규정 테이블 출처 | — |

모든 응답은 같은 봉투를 씁니다:

```json
{"ok": true, "tool": "mfds.compliance_check", "data": {...},
 "meta": {"request_id": "…", "elapsed_ms": 12.4, "units": 5,
          "units_label": "products_checked", "tool": "…", "version": "1.0.0"}}
```

오류는 `{"ok": false, "error": {"code": "invalid_input", "message": "…", "request_id": "…"}}`.

## 인증

* `X-API-Key: <key>` 또는 `Authorization: Bearer <key>` (MCP 클라이언트는 보통 Bearer).
* 키는 `API_SECRET_KEY`에 쉼표로 여러 개. 상수시간 비교, 로그에 남기지 않음.
* **키 미설정 시 503으로 닫힘** — 데이터 엔드포인트가 실수로 열리는 경로를 만들지 않습니다.
* MCP **탐색 메서드**(`initialize`, `tools/list`, `ping`, `resources/list`, `prompts/list`)는 키 없이 열려 있습니다(디렉터리·인스펙터·클라이언트가 카탈로그를 먼저 읽도록). 데이터를 읽는 `tools/call`과 SSE 세션은 키가 필요합니다.
* `tablePath` 같은 내부 경로 파라미터는 받지 않습니다(`extra="forbid"`).

## MCP

지원 메서드: `initialize`, `notifications/*`, `ping`, `tools/list`, `tools/call`,
`resources/list` · `prompts/list`(빈 배열). 배치 요청과 JSON-RPC 표준 오류코드(-32700/600/601/602/603)를 처리합니다.
`tools/call` 결과는 `content[0].text`(JSON 문자열) + `structuredContent`(객체) 두 형태로 주므로
텍스트만 읽는 클라이언트와 구조화 출력을 쓰는 클라이언트 모두 동작합니다.

```bash
curl -s https://<host>/mcp -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call",
       "params":{"name":"mfds.compliance_check","arguments":{"inciText":"Water, Phenoxyethanol"}}}'
```

## 구조

```
app/main.py          앱 팩토리, 라우트, 오류 봉투, 미들웨어
app/auth.py          API 키 (헤더 2종 + 상수시간 비교)
app/tools.py         도구 정의 1곳 → REST 라우트·/v1/actors·MCP tools/list가 같은 스키마 사용
app/mcp.py           JSON-RPC 2.0 + SSE 세션 매니저
app/services/        액터별 어댑터 (오류 → ApiError 변환)
app/vendor/          액터 코어 (mfds / fda / sec) + MANIFEST.json
tools/vendor_actors.py  코어 동기화(3개 패치만 적용, 앵커 불일치 시 실패)
scripts/export_openapi.py, scripts/smoke.sh
tests/               41개, 전부 오프라인(MockTransport)
```

## 실행

```bash
pip install -r requirements-dev.txt
python3 tools/vendor_actors.py --check
pytest -q
API_SECRET_KEY=dev-key-0123456789 APP_ENV=dev uvicorn app.main:app --reload
```

## 설계 메모

* **액터 코어를 라이브러리로** 사용합니다(서브프로세스·컨테이너 기동 없음). 어댑터는 오류만 번역하고
  로직은 복제하지 않아, 액터를 고치면 `tools/vendor_actors.py`로 그대로 따라옵니다.
* MFDS는 CPU 작업이라 `anyio` 스레드로 보내 이벤트 루프를 막지 않습니다.
* openFDA/SEC 클라이언트는 원본 그대로라 스로틀·재시도·페이지네이션이 액터와 동일합니다.
  테스트는 `httpx.MockTransport`로 주입해 네트워크를 쓰지 않습니다.
* 한 요청의 상류 호출 예산은 `MAX_*` 상한으로 고정 — API 과금과 상류 쿼터를 예측 가능하게.
* 출처 고지: openFDA(공개 API, 키 선택), SEC EDGAR(공개, 연락처 UA 필수), MFDS 고시(법령 원문).

## 배포·등재

* **라이브**: <https://regulatory-data-api.onrender.com> (Render, `/healthz` · `/docs` · `/openapi.json`)
* **Postman Public API Network**: [Regulatory Data API 워크스페이스](https://www.postman.com/myyoon4-9511581/regulatory-data-api/overview) ·
  [Quickstart 컬렉션](https://www.postman.com/myyoon4-9511581/regulatory-data-api/collection/uz5csg9/regulatory-data-api-quickstart) — `apiKey` 변수만 넣으면 바로 호출됩니다.
* **MCP 디렉터리**: Glama에 호스팅 커넥터(`/mcp`)로 제출(검토 대기). 서버 카드는 `/.well-known/mcp/server-card.json`.

## 다음에 붙일 것

1. `API_KEYS_FILE`/DB 기반 키·티어 조회(현재는 env 허용목록) — `app/auth.py` 한 곳만 교체.
2. 호출 로그(키·units·상태) → 사용량 청구·대시보드.
3. Cloudflare/RapidAPI 단에서 레이트리밋. 코드에는 의도적으로 없음(게이트웨이가 정답).
