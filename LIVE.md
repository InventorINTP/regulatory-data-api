# LIVE — 배포·상장 완료 기록 (2026-12-11)

이 문서는 실제로 돌아가고 있는 배포를 기준으로 씁니다. 앞의 DEPLOY.md는 "처음 올리는 사람"용 체크리스트이고, 여기는 **현재 상태**입니다.

## 1. 라이브 URL

| 항목 | 값 |
|---|---|
| Render 서비스 | `srv-dcdbmibm8hqs739ubul0` (무료 플랜, oregon, Docker, `render.yaml` 없이 API로 생성) |
| 오리진 | https://regulatory-data-api.onrender.com |
| RapidAPI 프록시 | https://regulatory-data-api.p.rapidapi.com |
| RapidAPI 목록 | https://rapidapi.com/inventorintp/api/regulatory-data-api (Public, v1.0.0, 카테고리 Data) |
| GitHub | https://github.com/InventorINTP/regulatory-data-api (Public, main) |

무료 플랜이라 15분 유휴 후 슬립 → 첫 호출 약 30초. 판매가 붙으면 Starter($7/월)로 올릴 것.

## 2. 인증 구조 (중요 — 이전 계획과 다름)

원래 계획은 RapidAPI 대시보드 **Secret Headers**에 우리 `API_SECRET_KEY`를 넣는 것이었지만,
RapidAPI 대시보드가 비밀값 입력을 지원하지 않아 아래처럼 바꿨다.

- **직접 판매/자체 호출용 키**: vault의 `B2B_API_SECRET_KEY` (Render 환경변수 `API_SECRET_KEY`). 값은 어디에도 노출되지 않는다.
- **RapidAPI 경유 호출**: RapidAPI가 모든 프록시 요청에 자동으로 붙이는 `X-RapidAPI-Proxy-Secret` 헤더를 백엔드가 검증한다.
  Render 환경변수 `GATEWAY_SECRETS`에 그 값을 넣으면 끝. **대시보드에 우리 키를 저장하지 않는다.**
  - 코드: `app/auth.py`의 `require_api_key`, 설정: `app/config.py`의 `gateway_secrets`.
  - 검증: 올바른 프록시 시크릿 200 / 틀린 값 401 / vault 키 200 (2026-12-11 실서버 확인).

## 3. 환경변수 (Render)

| 키 | 값 |
|---|---|
| `API_SECRET_KEY` | vault `B2B_API_SECRET_KEY` |
| `GATEWAY_SECRETS` | RapidAPI Gateway의 `X-RapidAPI-Proxy-Secret` 값 |
| `SEC_USER_AGENT_EMAIL` | myyoon4@gmail.com |
| `APP_ENV` | production |
| `PUBLIC_BASE_URL` | https://regulatory-data-api.onrender.com |
| `MAX_MFDS_PRODUCTS` / `MAX_FDA_ITEMS` / `MAX_SEC_ITEMS` | 200 / 200 / 200 |
| `MAX_KR_ITEMS` | (기본 200) 식약처 식품안전 3종의 `pageSize` 상한 |

`OPENFDA_API_KEY`는 비어 있음(IP당 1,000 req/day). 트래픽이 붙으면 무료 키 발급해 넣을 것.

## 4. 배포 자동화

public GitHub 레포라 GitHub App webhook이 없어 **push만으로는 자동 배포되지 않는다**(`autoDeploy: yes`여도 webhook 부재).
배포는 Render API로 트리거한다:

```bash
# vault의 RENDER_API_KEY 사용 (권한 All, 이름 pickle-agent)
curl -sS -X POST -H "Authorization: Bearer $RENDER_API_KEY" \
  -H "Content-Type: application/json" -d '{"clearCache":"do_not_clear"}' \
  https://api.render.com/v1/services/srv-dcdbmibm8hqs739ubul0/deploys
```

환경변수 갱신은 `PUT /v1/services/{id}/env-vars` (전체 목록을 보내는 방식이라 기존 키를 다 포함해야 한다).

## 5. RapidAPI 상장 상태

- 엔드포인트 6개 **Active 1.0.0에 등록 완료** (2026-12-11 08:50 KST 확인):
  `POST /v1/mfds/compliance-check`, `POST /v1/fda/aesthetic-radar`, `POST /v1/sec/edgar`,
  `POST /v1/kr/food/recalls`, `POST /v1/kr/food/test-failures`, `POST /v1/kr/food/enforcement`
  (Definitions → CI/CD 탭에서 `rapidapi-openapi.json` 업로드. 전체 `openapi.json`은 3.1.0 + `$ref`가 많아 목록 렌더링이 깨졌음)
- Base URL·health check `/healthz` 설정, Health check 상태 SUCCESS.
- README(문서) 등록 완료 — Hub 공개 페이지에 표시됨.
- 요금제: **BASIC $0 / 25콜/월**, **PRO $19**, **ULTRA $79** 까지 Hub 공개 페이지에 노출됨(2026-12-11 09:00 확인).
  끝에 "BASIC Deprecated" 카드가 하나 더 보이는데, 프로젝트 생성 시 자동으로 붙은 레거시 플랜이라 UI에서 지우는 메뉴가 없다.
- Payout(PayPal) 연결은 아직 안 됨 — 대시보드 기록상 "PayPal 정산 추후 연결". 유료 구독이 들어오면 수금은 RapidAPI에 쌓이고
  출금은 Payout 연결 후에 가능하므로, 계정 메뉴 → Personal Payouts 연결이 남아 있다.

## 6. 남은 일 (수익화)

1. RapidAPI 계정 메뉴 → **Personal Payouts** → `Link PayPal account` → PayPal 로그인(myyoon4@gmail.com). 로그인·2단계 인증은 본인 폰에서.
2. PayPal 연결 후 PRO $19 / 1,000콜, ULTRA $79 / 10,000콜 활성화.
3. (선택) `OPENFDA_API_KEY` 발급 → Render env 추가.
4. (선택) Render API 키 정리: 더 이상 자동 배포에 안 쓰면 계정 설정에서 `pickle-agent` 삭제.

## 7. 검증 명령

```bash
# 오리진 직접 (vault 키)
curl -sS -X POST https://regulatory-data-api.onrender.com/v1/mfds/compliance-check \
  -H "X-API-Key: $B2B_API_SECRET_KEY" -H 'Content-Type: application/json' \
  -d '{"inciText":"Water, Glycerin, Phenoxyethanol"}'

# RapidAPI 경유 (구독자 키)
curl -sS -X POST https://regulatory-data-api.p.rapidapi.com/v1/mfds/compliance-check \
  -H "x-rapidapi-key: <내 RapidAPI 키>" -H "x-rapidapi-host: regulatory-data-api.p.rapidapi.com" \
  -H 'Content-Type: application/json' -d '{"inciText":"Water, Phenoxyethanol"}'
```

## 8. 2026-12-11 추가 — 한국 식약처 식품안전 3종

- 소스: `www.foodsafetykorea.go.kr` 포털의 자체 JSON 목록(키·로그인 불필요). 근거와 실측 로그는
  `verification/live-kr-food-2026-12-11.md`.
- 배포: commit `e40444b`(1차) → `535b92a`(발행일 fallback), Render `srv-dcdbmibm8hqs739ubul0` 재배포 완료.
- 라이브 검증(오리진, 2026-12-11): `/healthz` → `kr_items: 200`,
  `/v1/kr/food/recalls` total 398, `/v1/kr/food/test-failures` total 467(당근 14건),
  `/v1/kr/food/enforcement` total 84, `since=2026-12-01` → 9건, MCP `tools/list` 6개.
  응답 원본 `verification/render-*.json`.
- RapidAPI: `rapidapi-openapi.json` 6개 경로가 **Active 1.0.0에 그대로 반영됨**(2026-12-11 08:50 KST 확인).
  업로드 직후에는 504/중복 작업 오류로 화면이 멈췄지만 provisioning이 백그라운드에서 완료됐다(§8.2).

### 8.1 RapidAPI — 막힌 지점 (2026-12-11 02:30~03:00 KST)

`rapidapi-openapi.json`(6개 경로)을 Studio → Hub Listing → Definitions → CI/CD 에 업로드해 Save 세 번 시도:

1. 1차: `Response not successful: Received status code 504`
2. 2차·3차: `There is already a provisioning job running for apiVersionID apiversion_027f0afd-… Try again later.`
3. **진단**: 새 버전을 만들어(1.2.0) **이전에 정상 등록됐던 3개짜리 스펙**(`git show 870b398:rapidapi-openapi.json`)을
   Import OpenAPI로 넣어도 결과가 같다 — 버전은 생기지만 endpoints가 `No Data`, 가져오기 UI는 `Loading...`에서 멈춘다.
   → 우리 스펙 문제가 아니라 **RapidAPI 쪽 OpenAPI import/provisioning이 현재 실패**하는 상태.
4. 부수 효과: 빈 Draft 버전 두 개가 생겼다(1.1.0 `apiversion_e3b989f0…`, 1.2.0 `apiversion_a89d79fb…`).
   Studio → Definitions → Manage Versions 에서 지우면 된다. Active 1.0.0은 그대로이고 공개 Hub도 정상.
5. 당시 상태: RapidAPI 경유로 새 3개 경로가 정의되지 않아 호출 불가로 보였다(프록시는 정의된 경로만 통과).

### 8.2 해소 — 6개 경로 라이브 (2026-12-11 08:50 KST 재확인)

다음 날 아침 다시 열어 보니 별도 재업로드 없이 **Active 1.0.0에 6개 엔드포인트가 모두 등록**돼 있었다.
어젯밤의 504는 요청이 실패한 것이 아니라 응답만 유실된 것이고, provisioning job이 뒤에서 완료된 것으로 보인다.

- Hub 좌측 Endpoints 목록: `krFoodEnforcement`, `krFoodRecalls`, `fdaAestheticRadar`, `secEdgar`,
  `krFoodTestFailures`, `mfdsComplianceCheck` — 6개 모두 노출.
- 게이트웨이(`regulatory-data-api.p.rapidapi.com`) 실호출 3건 모두 **200 OK**:
  `/v1/kr/food/recalls`(김치, 회수일 2026-12-08, 4,375ms), `/v1/kr/food/test-failures`(당근 total 14 · 5건,
  최신 2026-12-10), `/v1/kr/food/enforcement`(total 84 · 5건, 최신 2026-12-09). `meta.version` 1.0.0.
- 구독 게이트: 키 없음/가짜 키 → `401 {"message":"You are not subscribed to this API."}` → 구독자 키만 오리진 통과.
- README(Docs 탭)수정: 6개 엔드포인트 표 + `/v1/kr/food/*` 3줄 + 한국 식품 예제 curl + `all six endpoints` (2026-12-11 08:53 저장).
- General 탭 Short/Long Description에 식약처 식품안전 데이터 추가(2026-12-11 09:0x 저장).
- 남은 정리(선택): Studio → Definitions → Manage Versions 의 빈 Draft 1.1.0·1.2.0 삭제.
  Studio Endpoints 탭은 여전히 `No Data`로 보이지만 이는 해당 화면(iframe) 렌더링 문제이며 실제 정의·프록시는 정상.
