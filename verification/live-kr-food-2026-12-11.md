# 한국 특화 소스 실측 — 2026-12-11

목표: 해외 개발자가 한글·공공포털 벽 때문에 못 쓰는 **한국 규제 데이터** 중, **유료 키·긴 승인 없이
즉시 실데이터**를 주는 소스를 찾아 `regulatory-data-api`에 영문 엔드포인트로 붙인다.

환경: 이 작업 환경(AWS us-west-2, Python 3.12), 2026-12-11 02:00~02:40 KST. 모든 호출은 실제
네트워크로 나갔고, 아래 결과는 그때 받은 응답 그대로다.

## 1. 불가로 확인된 후보 (실측)

| 후보 | 요청 | 결과 |
|---|---|---|
| 식약처 식품안전나라 OpenAPI | `GET openapi.foodsafetykorea.go.kr/api/sample/I0490/json/1/10` | **200이지만 `sample` 키는 고정 5건만** 반환. `start_idx`·필터를 완전히 무시(`total=398`인데 `n=5`). 실데이터 불가 |
| 〃 파일 | `GET .../api/sample/I0490/file` | **403** `INFO-100 인증키가 유효하지 않습니다` |
| 같은 포털 실키 없이 | `GET .../api/BADKEY123/I2570/json/1/2` | 200 + `INFO-100`, 데이터 없음 |
| data.go.kr 식약처 의약품 허가 | `.../DrugPrdtPrmsnInfoService07/...?serviceKey=test` | **403** `SERVICE_KEY_IS_NOT_REGISTERED_ERROR` (returnReasonCode 30) |
| data.go.kr 관세청·심평원 | 동일 | 위와 동일 계열 오류(등록 키 필요) |
| 심평원 보건의료빅데이터 | `POST opendata.hira.or.kr/op/opc/olapHifrqSickInfo.do` | 200이지만 **Any-ID 통합로그인 HTML(219KB)** 로 리다이렉트 — 세션 없이 불가 |
| 법제처 국가법령정보 DRF | `GET law.go.kr/DRF/lawSearch.do?OC=test&target=law&type=JSON` | `사용자 정보 검증에 실패… IP주소 및 도메인주소를 등록해 주세요` (OC + IP/도메인 등록 필요) |
| 관세청 수출입무역통계 | `tradedata.go.kr/cts/index.do` | 200이지만 JS 전용 화면. 공개 JSON 없음, `cts/hmpg/retrieveTradStat*.do` 404 |
| KRX 정보데이터시스템 | `POST data.krx.co.kr/comm/bldAttendant/getJsonData.cmd` | 400 `LOGOUT` (세션 쿠키 필요) + 시세 재배포는 KRX 라이선스 이슈 → 제외 |
| 의약품안전나라(nedrug) | `GET nedrug.mfds.go.kr/robots.txt` | `User-agent: * / Disallow: /` → 스크레이핑 배제 |

## 2. 채택: 식약처 식품안전나라 포털의 자체 JSON 목록 (키 불필요)

`robots.txt`: `www.foodsafetykorea.go.kr`는 한 개 게시판 경로만 막고 나머지는 허용.
아래 3개는 사이트가 목록 표를 그릴 때 쓰는 엔드포인트로, **Referer/헤더만 맞추면 로그인 없이 JSON**을 준다.

| 엔드포인트 | 원본 응답(2026-12-11 실측) | 필드 수 |
|---|---|---|
| `POST /portal/fooddanger/searchSuspensionList.do` | `{"total_cnt":398,"list":[...]}` 첫 건 `에이밸런스 / 포항바이오파크 / 기준 규격 초과 / 2026-12-09` | 146 |
| `POST /portal/fooddanger/searchTestUnfitDomList.do` | `{"total_cnt":467,"list":[...]}` 첫 건 `2026-744 당근 / (주)삼정뿌리 / 에토프로포스·카두사포스 / 2026-12-10` | 75 |
| `POST /portal/fooddanger/searchAdministMeasureList.do` | `[{"dspsdtls_seq":"4753492","dsps_dcsndt":"20261209",...}]` (총 84) | 8 |

동작 확인:
- **페이징**: `start_idx`/`show_cnt`. `show_cnt`는 500까지 실수용(recalls 398건·unfit 467건 한 번에 수신 확인).
  단 **행정처분은 `start_idx`를 무시**한다 → 상위 N개를 받아 서버에서 잘라 쓴다.
- **정렬**: 최신순(recalls `cret_dtm` 2026-12-09 → 12-07 → 12-03…).
- **검색**: `search_type`(01~06) + `search_keyword` 조합에서만 실제 필터가 걸린다.
  recalls `product/김치` → total 1, `reason/대장균` → 해당 건, unfit `product/당근` → 14,
  unfit `test_item/금속성` → 12, enforcement `measure/정지` → 20. (search_type 없이 keyword만 주면 무시됨)
- **파라미터 누락 시**: recalls는 `show_cnt`가 없으면 `{}` 를 준다 → 서버가 위생적으로 502로 처리.

## 3. 서비스 반영 후 라이브 호출 (로컬 uvicorn, 실제 upstream)

```
POST /v1/kr/food/recalls        {"query":"비타민","searchField":"product","pageSize":3}
  → 200, total=2, items: 멀티비타민 올인원(요오드 부적합), 액체비타민

POST /v1/kr/food/test-failures  {"query":"당근","searchField":"product","pageSize":3}
  → 200, total=14, items: 2026-744 당근(에토프로포스 카두사포스), 흙당근(메트코나졸 이프로디온)

POST /v1/kr/food/enforcement    {"pageSize":3}
  → 200, total=84, items: 강산명주(품목제조정지 15일, 2026-12-09), 모리빌(영업정지 9일), (주)우농

POST /v1/kr/food/recalls        {"since":"2026-12-01","pageSize":50}
  → 200, returned=9 (스캔 1페이지에서 기준일 도달)
```

응답 원본은 `verification/live-{recalls,testfail,enforcement,since}.json`.

## 4. 남은 선택지 (사용자 결정 사항)

- 무료 **data.go.kr 서비스키**(본인인증으로 즉시 발급)를 넣으면 관세청 수출입통계·심평원 지표도
  같은 방식으로 붙일 수 있다. 지금은 키가 없어 제외.
- 법제처 국가법령정보는 `OC` + **도메인/IP 등록**만 하면 법령·고시 전문 JSON이 열린다. 운영 도메인
  (`regulatory-data-api.onrender.com`)으로 신청하면 되는지 확인 필요.
