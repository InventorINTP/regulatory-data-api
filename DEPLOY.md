# DEPLOY — 배포 체크리스트 (1페이지)

대상: 이 래퍼를 Render/Fly에 올리고 RapidAPI·Gumroad/Lemon Squeezy로 판매하려는 사람.
모든 명령은 `work/b2b-market/b2b-api-mcp-wrapper/`에서 실행합니다.

---

## 0. 이 빌드에서 필요한 키 / 필요 없는 키

| 변수 | 필수 | 설명 |
|---|---|---|
| `API_SECRET_KEY` | **필수** | 고객이 보내는 키. 쉼표로 여러 개(티어별). 각 16자 이상. 없으면 서비스가 **일부러 뜨지 않습니다**(fail-closed). |
| `OPENFDA_API_KEY` | 권장 | 무료 키. 없으면 IP당 1,000 req/day → 있으면 120,000/day. |
| `SEC_USER_AGENT_EMAIL` | **필수(실사용)** | SEC가 요구하는 연락 가능한 주소. 플레이스홀더면 차단될 수 있음. |
| `PUBLIC_BASE_URL` | 선택 | openapi.json `servers[]`에 기록. |
| `APP_ENV`, `APP_VERSION`, `MAX_*` | 선택 | 기본값 사용 가능. |
| ~~`APIFY_TOKEN`~~ | **불필요** | 세 액터의 코어를 `app/vendor/`에 내장해 **Apify를 호출하지 않습니다.** Apify에서 호스팅된 액터를 그대로 호출하는 방식으로 바꿀 때만 필요(아래 §6). |

키 생성:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

---

## 1. 로컬 검증 (배포 전 반드시)

```bash
pip install -r requirements-dev.txt
python3 tools/vendor_actors.py --check     # 내장 코어가 원본 액터와 같은지 확인
pytest -q                                  # 41 passed (네트워크 불필요)
python3 scripts/export_openapi.py --base-url "" > /dev/null && echo spec ok

export APP_ENV=production API_SECRET_KEY="$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')"
export SEC_USER_AGENT_EMAIL="you@yourdomain.com"
uvicorn app.main:app --host 127.0.0.1 --port 8000 &
./scripts/smoke.sh http://127.0.0.1:8000 "$API_SECRET_KEY"          # 헬스·인증·MFDS·MCP
LIVE=1 ./scripts/smoke.sh http://127.0.0.1:8000 "$API_SECRET_KEY"   # + openFDA 실호출
kill %1
```

체크 항목: `/healthz` 200 · 키 없으면 401 · 틀린 키 403 · MFDS 판정 200 · `/mcp` initialize/tools/list 200.

## 2. 배포

**Render** (가장 빠름)
1. 저장소를 GitHub에 올리고 Render → New → Blueprint → `render.yaml` 선택 (`work/b2b-market/b2b-api-mcp-wrapper`를 기준으로 경로가 잡혀 있음).
2. 대시보드에서 `API_SECRET_KEY`, `OPENFDA_API_KEY` 입력(`sync: false` 항목).
3. `healthCheckPath: /healthz`가 초록이 되면 `https://<name>.onrender.com` 확보.
4. `PUBLIC_BASE_URL`을 그 주소로 넣고 재배포 → `python3 scripts/export_openapi.py`.

**Fly.io**
```bash
fly launch --copy-config --dockerfile Dockerfile
fly secrets set API_SECRET_KEY=... OPENFDA_API_KEY=... SEC_USER_AGENT_EMAIL=you@yourdomain.com
fly deploy && fly checks list
```

검증: `./scripts/smoke.sh https://<배포주소> "$API_SECRET_KEY"` (관리 PC에서).

## 3. RapidAPI 등록

1. rapidapi.com → **Provider** 계정 → *My APIs* → **Add API** → **Import from OpenAPI** → `openapi.json` 업로드.
   - Base URL은 배포 주소(`https://...onrender.com`), `servers[]` 값을 덮어써도 됨.
2. **Security**: `X-API-Key` 헤더 방식으로 백엔드 키를 주입합니다.
   - RapidAPI 구독자 키(`X-RapidAPI-Key`)는 RapidAPI가 검증하고, 백엔드에는 **우리 키 하나**를 고정 주입합니다.
   - 콘솔 위치: API 정의 → *Security / Proxy* 에서 헤더 추가 `X-API-Key: <백엔드 키>`. (메뉴 이름은 콘솔 버전에 따라 다름)
3. **Endpoints**: 3개 POST(`/v1/mfds/compliance-check`, `/v1/fda/aesthetic-radar`, `/v1/sec/edgar`)의
   `units` 필드를 과금 지표로 사용. RapidAPI는 호출 수 기준이므로 **플랜을 호출 수로 설계**:
   - Basic $0 / 25 calls/mo (맛보기) · Pro $19 / 1,000 calls · Ultra $79 / 10,000 calls
   - 묶음형(1,000 products)은 응답 `meta.units`로 별도 안내. 필요하면 MFDS는 "1 call = 최대 200 products"로 명시.
4. **Test** 탭에서 구독자 키로 3개 엔드포인트를 각각 호출해 200 확인 → **Publish** → 카테고리 `Data` / 태그 `regulatory, FDA, cosmetics`.
5. Code snippet(각 언어)이 자동 생성되므로 크몽·Fiverr 문안에 그대로 붙일 수 있습니다.

## 4. Gumroad / Lemon Squeezy 직판 (RapidAPI 수수료 회피)

`API_SECRET_KEY`는 **정적 허용목록**입니다. 소규모(≤20명)에서는 이렇게 운영합니다.

1. **결제 상품 생성**: Gumroad → New product → *License keys* 켜기(또는 Lemon Squeezy → Product → *Generate license keys*).
2. **키 발급 → 우리 키로 등록**: 고객에게는 우리 `API_SECRET_KEY` 중 하나를 전달합니다.
   - 티어별 키를 미리 만들어 둡니다: `TIER-PRO-<random>`, `TIER-ULTRA-<random>`.
   - env 갱신: `API_SECRET_KEY="k1,k2,k3"` → 재배포(무중단 롤아웃). 회전 시 새 키를 먼저 넣고, 안내 후 옛 키 제거.
3. **구매 검증(선택)**: 결제 플랫폼의 라이선스 API로 키 유효성을 확인하고 싶다면
   - Gumroad: `POST https://api.gumroad.com/v2/licenses/verify` (`product_id`, `license_key`)
   - Lemon Squeezy: `POST https://api.lemonsqueezy.com/v1/licenses/validate`
   이 검증은 **키 발급 시점**에만 하면 됩니다(런타임 프록시 불필요).
4. **한계(정직하게)**: 20명을 넘기면 env 목록은 관리가 안 됩니다. 다음 단계는
   `API_KEYS_FILE`(JSON: key → tier, expires) 또는 KV/DB 조회로 바꾸는 것이고,
   `app/auth.py`의 `require_api_key` 한 곳만 교체하면 됩니다.

## 5. 운영

- **모니터링**: `/healthz`(게이트웨이) + 응답 헤더 `X-Request-Id`, `X-Response-Time-Ms`. 로그에서 `request_id`로 추적.
- **레이트리밋**: 코드에는 없음 → 게이트웨이(RapidAPI/Cloudflare)에서 건다. openFDA는 키 기준 240 req/min이 상한이고 클라이언트가 스스로 스로틀.
- **비용 상한**: `MAX_FDA_ITEMS`, `MAX_SEC_ITEMS`가 곧 상류 호출 예산. 한 호출이 100건 넘게 필요하면 값을 올리지 말고 창을 좁히게 안내.
- **키 회전**: 새 키 추가 → 배포 → 고객 공지 → 옛 키 제거. 항상 이 순서.
- **장애 시**: `upstream_error`(502)는 openFDA/SEC 문제, `not_configured`(503)는 env 누락. 대시보드에서 구분 가능.

## 6. (선택) Apify 호스팅 액터로 전환

내장 코어 대신 Apify에서 도는 액터를 호출하려면:

1. `APIFY_TOKEN` 발급(Apify Console → Settings → Integrations).
2. `app/services/mfds.py`의 `build_rows` 호출을 Apify `run-sync-get-dataset-items` 호출로 교체:
   `POST https://api.apify.com/v2/acts/<actor>/run-sync-get-dataset-items?token=$APIFY_TOKEN`
3. env에 `APIFY_TOKEN` 추가, `API_SECRET_KEY`는 그대로.
4. 주의: 호출당 과금(Pay-Per-Event)이 발생하므로 `meta.units` 과금과 이중 청구가 되지 않게 가격을 다시 계산할 것. 지금 빌드는 **자체 실행이라 호출당 원가가 0에 가깝습니다**(서버 비용만).

## 2026-12-11 — 한국 식약처 식품안전 3종 추가

환경변수 추가는 필요 없다(키 없는 소스). 선택 항목:

| 키 | 기본값 | 의미 |
|---|---|---|
| `MAX_KR_ITEMS` | 200 | 한 번에 돌려줄 최대 레코드 수(`pageSize` 상한) |
| `KR_FOOD_MIN_INTERVAL` | 0.3 | 식품안전나라 호출 사이 최소 간격(초) |
