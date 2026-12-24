# Regulatory Data API — Korea MFDS · FDA · SEC (REST + MCP)

[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/inventorintp/regulatory-data-api)
[![Regulatory Data API MCP connector](https://glama.ai/mcp/connectors/io.github.InventorINTP/regulatory-data-api/badges/score.svg)](https://glama.ai/mcp/connectors/io.github.InventorINTP/regulatory-data-api)
[![M8ven Score](https://m8ven.ai/badge/mcp/inventorintp/regulatory-data-api)](https://m8ven.ai/mcp/inventorintp/regulatory-data-api?s=readme)

[![RapidAPI — free tier 100 requests/month](https://img.shields.io/badge/RapidAPI-Try%20free%20%C2%B7%20100%20req%2Fmo-0072FF?logo=rapid&logoColor=white)](https://rapidapi.com/inventorintp/api/regulatory-data-api)

**▶ Try it on RapidAPI — free tier 100 requests/month, hosted and key-managed by RapidAPI:** <https://rapidapi.com/inventorintp/api/regulatory-data-api>

### 30-second quickstart (RapidAPI — no deploy)

Subscribe to the free BASIC plan on [RapidAPI](https://rapidapi.com/inventorintp/api/regulatory-data-api), copy your `x-rapidapi-key`, then run:

```bash
curl -s -X POST "https://regulatory-data-api.p.rapidapi.com/v1/mfds/compliance-check" \
  -H "content-type: application/json" \
  -H "x-rapidapi-host": "regulatory-data-api.p.rapidapi.com" \
  -H "x-rapidapi-key": "YOUR_RAPIDAPI_KEY" \
  -d '{"productName":"Brightening serum","inciText":"Water, Glycerin, Hydroquinone, Phenoxyethanol, Limonene"}'
```

```python
import requests

response = requests.post(
    "https://regulatory-data-api.p.rapidapi.com/v1/mfds/compliance-check",
    headers={
        "content-type": "application/json",
        "x-rapidapi-host": "regulatory-data-api.p.rapidapi.com",
        "x-rapidapi-key": "YOUR_RAPIDAPI_KEY",
    },
    json={
        "productName": "Brightening serum",
        "inciText": "Water, Glycerin, Hydroquinone, Phenoxyethanol, Limonene",
    },
    timeout=60,
)
print(response.json()["data"]["results"][0]["verdict"])   # "prohibited"
# → "prohibited"
```

**Plans**

| Plan | Price | Requests / month |
|---|---|---|
| BASIC | $0 | 100 |
| PRO | $19 | 1,000 |
| ULTRA | $79 | 10,000 |

Quotas are enforced per month with no overage fee: a request beyond the quota is refused until the next period. The free-tier backend runs on a Render instance that may sleep when idle, so the first call after a quiet period can take ~15–30 s; later calls are fast.


**Other endpoints on the same RapidAPI key:** `POST /v1/kr/food/recalls`, `/v1/kr/food/test-failures`, `/v1/kr/food/enforcement` (Korea MFDS food safety, no upstream key) · `POST /v1/fda/aesthetic-radar` (510(k) · PMA · MAUDE · recalls) · `POST /v1/sec/edgar` (Form D · filings · XBRL) · `POST /mcp` (MCP JSON-RPC 2.0).

세 개의 Apify 액터(`mfds-compliance`, `fda-aesthetic-maude`, `sec-edgar-form-d`)를
**하나의 FastAPI 서비스**로 감싸 REST와 MCP 양쪽에서 호출할 수 있게 한 패키지입니다.
여기에 **한국 식약처 식품안전 집행 데이터 3종**(키 없이 라이브)이 더해졌습니다.
RapidAPI / Render / Fly.io 배포를 전제로 만들었고, 액터 코어는 `app/vendor/`에 내장되어 있어
**Apify 런타임 없이, 네트워크 없이(MFDS) 단독 실행**됩니다.

## Guides (English)

- [MCP · n8n copy-paste examples](examples/mcp-n8n.md) — Claude Desktop / Cursor `mcpServers` JSON for this server's `/mcp` and for the official Apify MCP server (`@apify/actors-mcp-server`, real Actor IDs), n8n HTTP Request settings, and three importable workflows under [`examples/n8n/`](examples/n8n/).
- [FDA aesthetic laser recall alerts with n8n](docs/guides/fda-aesthetic-laser-recall-alerts-n8n.md) — what the 2026 openFDA data shows for product code `GEX`, a free Python script, the one-call `/v1/fda/aesthetic-radar` version, and a daily n8n alert in about 15 minutes.

## 엔드포인트

| 메서드 · 경로 | 무엇 | 과금 단위 |
|---|---|---|
| `POST /v1/mfds/compliance-check` | 화장품 성분 규제 판정 (오프라인·결정적) | `products_checked` |
| `POST /v1/fda/aesthetic-radar` | 510(k)·PMA·MAUDE·리콜 (openFDA 실시간) | `records` |
| `POST /v1/sec/edgar` | Form D · 공시 · XBRL (SEC 실시간) | `filings` |
| `POST /v1/kr/food/recalls` | 식약처 **회수·판매중지** (실시간, 키 불필요) | `records` |
| `POST /v1/kr/food/test-failures` | 식약처 **검사부적합(국내)** (실시간, 키 불필요) | `records` |
| `POST /v1/kr/food/enforcement` | 식약처 **행정처분** (실시간, 키 불필요) | `records` |
| `POST /mcp` | 위 6개를 MCP JSON-RPC 2.0으로 | `tools/call` 응답에 동일 |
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

### 근거 법령과 소스 상태 — `legal_basis` · `sourceErrors`

* `legal_basis` — `/v1/mfds/compliance-check`의 모든 플래그(`prohibited_ingredients` 등)에 붙고(고시명·별표·상위 조문·효과),
  `data.legal_basis`에는 **아무것도 걸리지 않은 경우에도** 대조한 법령 목록과 규칙표 판(版)이 들어갑니다.
  `/v1/kr/food/enforcement` 항목의 `legal_basis`는 식약처 포털이 적은 위반 법령을 그대로 넘긴 값입니다(추정 아님).
* `sourceErrors` — 모든 도구의 `data`에 들어가는 배열. **비어 있을 때만** "모든 소스가 응답했고 입력을 평가할 수 있었다"는 뜻입니다.
  항목: `{source, kind, severity, message, retryable, …}`. `severity: "error"`는 응답 일부가 빠졌다는 뜻,
  `"warning"`은 응답은 완전하지만 "걸린 것 없음"을 그대로 믿기 어렵다는 뜻입니다.

| kind | 도구 | 의미 |
|---|---|---|
| `english_names_partial_annex1` | mfds | 별표 1(사용금지) 1,077개 중 영문명이 있는 항목은 635개(INCI 표시명 304개). 매칭되지 않은 영문 성분이 있어 '걸린 것 없음'을 그대로 믿기 어려움 — 한글 전성분을 함께 보내야 완전 대조 |
| `english_names_unavailable_annex1` | mfds | (예전 상태) 별표 1에 영문명이 하나도 없을 때. 지금 표에는 해당 없음 |
| `rule_table_superseded` | mfds | 내장 규칙표가 식약처 최신 고시 번호(`app/provenance.py`의 `CURRENT_NOTICES`)보다 오래됨 |
| `partial_scan` / `total_unavailable` | kr/food | `since` 스캔이 중간에 끊겼거나 총건수를 못 읽음 — 짧은 목록이 "더 없음"이 아님 |
| `query_failed` | fda | openFDA 일부 쿼리 실패(전부 실패하면 기존대로 502) |
| `data_gap` | sec | EDGAR에서 일부 필드를 못 채움 |

규칙표를 읽지 못하면 200 + 빈 결과가 아니라 **503 `rule_table_unavailable`** 입니다.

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
app/services/        액터별 어댑터 (오류 → ApiError 변환) + `kr_food.py`(식약처 식품안전 3종)
app/vendor/          액터 코어 (mfds / fda / sec) + MANIFEST.json
tools/vendor_actors.py  코어 동기화(3개 패치만 적용, 앵커 불일치 시 실패)
scripts/export_openapi.py, scripts/smoke.sh
tests/               60개, 전부 오프라인(MockTransport)
```

## 실행

```bash
pip install -r requirements-dev.txt
python3 tools/vendor_actors.py --check
pytest -q
API_SECRET_KEY=dev-key-0123456789 APP_ENV=dev uvicorn app.main:app --reload
```

## 한국 식품안전 집행 데이터 (키 없이 동작)

`/v1/kr/food/*` 3종은 식약처 식품안전나라 포털이 화면을 그릴 때 쓰는 자체 JSON 목록
엔드포인트를 그대로 읽습니다. **로그인·API 키·가입이 필요 없고**, `robots.txt`도 크롤링을
허용합니다. 값은 식약처가 공개한 그대로 **한글**이고, 필드 이름만 영문으로 정규화했습니다.

| 데이터셋 | 원본 경로 | 규모(2026-12-11) | 검색 필드 |
|---|---|---|---|
| 회수·판매중지 | `/portal/fooddanger/searchSuspensionList.do` | 398건 | product, company, reason, food_type |
| 검사부적합(국내) | `/portal/fooddanger/searchTestUnfitDomList.do` | 467건 | company, address, product, institution, test_item, food_type |
| 행정처분 | `/portal/fooddanger/searchAdministMeasureList.do` | 84건 | company, representative, measure |

공통 파라미터: `query` + `searchField`, `page` / `pageSize`(≤200), `since`(YYYY-MM-DD,
최신순으로 훑다가 기준일을 지나면 멈춤), `includeRaw`.

`page`는 포털의 `start_idx`와 1:1로 대응합니다. 포털은 `start_idx`를 **1부터 세는 페이지 번호**로 읽으므로
(행 번호 오프셋이 아님) 페이지를 넘겨도 같은 행이 겹치지 않고, `since` 스캔도 페이지를 넘어 계속 진행합니다.
자세한 실측과 수정 내역은 `verification/live-kr-food-pagination-2026-12-11.md`.

**왜 공식 OpenAPI가 아닌가**: `openapi.foodsafetykorea.go.kr`는 인증키가 없으면 데이터를 주지 않고,
공개된 `sample` 키는 **호출당 고정 5건**만 돌려줍니다(필터·페이징 무시). `apis.data.go.kr`의
식약처·관세청·심평원 API는 모두 등록된 서비스키를 요구합니다(`SERVICE_KEY_IS_NOT_REGISTERED_ERROR`).
근거와 실측 로그는 `verification/live-kr-food-2026-12-11.md` 에 있습니다.

**유의**: 포털 화면용 엔드포인트이므로 식약처가 목록 구조를 바꾸면 깨질 수 있습니다. 그 경우
definition은 502 `upstream_error`로 실패하고, 테스트가 잡도록 payload 형태 가드를 두었습니다.
상대 서버가 공공 사이트이므로 호출 간 최소 간격(`KR_FOOD_MIN_INTERVAL`, 기본 0.3초)을 둡니다.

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
* **MCP 디렉터리**: Glama 호스팅 커넥터로 등재(Healthy · uptime 100% · TDQS 3.5/5) — <https://glama.ai/mcp/connectors/io.github.InventorINTP/regulatory-data-api> · 공식 MCP Registry `io.github.InventorINTP/regulatory-data-api` · mcpservers.org 등재. 엔드포인트 `https://regulatory-data-api.onrender.com/mcp` · 서버 카드 `/.well-known/mcp/server-card.json`.

## 다음에 붙일 것

1. `API_KEYS_FILE`/DB 기반 키·티어 조회(현재는 env 허용목록) — `app/auth.py` 한 곳만 교체.
2. 호출 로그(키·units·상태) → 사용량 청구·대시보드.
3. Cloudflare/RapidAPI 단에서 레이트리밋. 코드에는 의도적으로 없음(게이트웨이가 정답).

---

## Templates and workbooks built on this API

- **[Regulatory Screen](https://yooniverse418.gumroad.com/l/regulatory-screen)** (n8n + Make): two importable workflows that call this API every morning. Korean MFDS ingredient screening across a product list (1,077 prohibited, 248 restricted, 26 allergens, 200 products per call) and an FDA aesthetic-device radar that emails only new signals on Monday. Import the JSON, paste one key, get a digest before 9 a.m. Starter $19, Pro $39. **20% off with code `LAUNCH20` at Gumroad checkout.**
- **[US ETF DCA & MDD Recovery Calculator](https://yooniverse418.gumroad.com/l/us-etf-dca-mdd-calculator)** (Google Sheets, $19): type a ticker, see the drawdown your monthly DCA would have survived, after-tax dividends and a FIRE target. Not this API's data, same studio. **20% off with `LAUNCH20`.**

<p align="center">
  <img src="docs/gumroad-regulatory-screen.png" alt="Regulatory Screen cover: two n8n workflows, 1,077 prohibited, 248 restricted, 26 allergens, 11 + 9 nodes" width="600">
</p>

Payment is by card at Gumroad checkout. PayPal is not connected yet, so a PayPal-only buyer should use another route or email first. Questions: medireply.team@gmail.com.

---

## More regulatory APIs from ClearLabel Labs

| API | What it screens | RapidAPI |
|---|---|---|
| **Regulatory Data API** | Korea MFDS cosmetics + food recalls / inspection failures / enforcement, openFDA aesthetic devices, SEC EDGAR — REST + MCP | [Try free](https://rapidapi.com/inventorintp/api/regulatory-data-api) |
| **Global Cosmetic Compliance API** | Cosmetic ingredients across US, EU CosIng and Korea MFDS Notice 2026-19 | [Try free](https://rapidapi.com/inventorintp/api/global-cosmetic-compliance-api) |
| **Global Supplement Compliance API** | Supplement ingredients and disease claims (US FDA / EU / Korea) | [Try free](https://rapidapi.com/inventorintp/api/global-supplement-compliance-api) |
| **FDA MedSpa Device Warning API** | 510(k) clearances, MAUDE adverse events, recalls, warning letters | [Try free](https://rapidapi.com/inventorintp/api/fda-medspa-device-warning-api) |
| **US Healthcare HIPAA FTC Guard** | HIPAA PHI and FTC 16 CFR 465 pre-publication check for review replies and promotions | [Try free](https://rapidapi.com/inventorintp/api/us-healthcare-hipaa-ftc-guard) |
| **Global Sanctions KYB Bridge** | OFAC SDN, EU list, GLEIF LEI, Korea NTS/FSC registry | [Try free](https://rapidapi.com/inventorintp/api/global-sanctions-kyb-bridge) |
| **Korea Supplement Verify API** | 46,807 MFDS health-functional-food products | [Try free](https://rapidapi.com/inventorintp/api/korea-supplement-verify-api1) |
| **Korea Business Verify API** | NTS business registration status, single + batch (100) | [Try free](https://rapidapi.com/inventorintp/api/korea-business-verify-api) |

All are free to try (100 requests / month) and live on RapidAPI.
