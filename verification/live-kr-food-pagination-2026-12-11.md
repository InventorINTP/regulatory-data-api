# 한국 식약처 3종 — `page > 1` 빈 배열 버그: 원인과 수정 (2026-12-11)

발견 경로: `work/b2b-market/gtm-live/API-ISSUE-pagination.md` (2026-12-11 10:05 KST 실서버 재현).

## 1. 증상

```
POST /v1/kr/food/recalls      {"page":1,"pageSize":50} -> total 398, returned 50
POST /v1/kr/food/recalls      {"page":2,"pageSize":50} -> total 398, returned  0   ← 버그
POST /v1/kr/food/test-failures{"page":2,"pageSize":50} -> total 467, returned  0
POST /v1/kr/food/enforcement  {"page":2,"pageSize":50} -> total  84, returned 34   (정상)
```

## 2. 원인 — 포털의 `start_idx`는 행 오프셋이 아니라 **페이지 번호**

포털 목록 페이지(`suspension.do`)의 자체 스크립트가 페이지를 넘길 때 `start_idx`에 **클릭한 페이지 번호**를
넣습니다(`$('.pagination').click → $('#start_idx').val(page)`). 즉 `start_idx=2`는 "2페이지"이고,
`show_cnt`가 페이지당 행 수입니다. 우리 코드는 `start_idx = (page-1)*pageSize + 1`(행 오프셋)을 보냈기 때문에
`page=2, pageSize=50` → `start_idx=51` = "51페이지" → 전체 8페이지(398/50)를 넘어 **빈 배열**이었습니다.
`enforcement`만 정상이던 것은 "창(window) 방식으로 1페이지부터 잘라 쓰는" 별도 경로였기 때문입니다.

### 실측 (원본 포털 직접 호출, 2026-12-11 11:0x KST)

| 데이터셋 | start_idx | show_cnt | total | rows | 첫 행 |
|---|---|---|---|---|---|
| recalls | 1 | 50 | 398 | 50 | 3000238495 |
| recalls | 2 | 50 | 398 | 50 | 3000236314 |
| recalls | 9 | 50 | 398 | 0 (마지막 페이지 초과) | — |
| recalls | 2 | 100 | 398 | 100 | 3000232257 |
| test_failures | 2 | 50 | 467 | 50 | 3000237712 |
| test_failures | 9 | 50 | 467 | 50 | 3000230774 |
| enforcement | 2 | 50 | 84 | 34 | 4692459 |
| enforcement | 2 | 100 | 84 | 0 (1페이지뿐) | — |

→ 모든 데이터셋이 `start_idx`를 페이지 번호로 해석합니다. `show_cnt` 상한은 실측상 500(=500 요청 시 398/467 전량 반환)으로,
우리 `MAX_KR_ITEMS=200` 상한 안에서는 잘림이 없습니다.

## 3. 수정 (`app/services/kr_food.py`)

1. `start_idx`에 **페이지 번호 그대로**를 보냅니다: 단일 조회는 `start_idx=page`, `since` 스캔은 `start_idx=upstream_page`.
2. 데이터셋별 `paging` 구분(`offset`/`window`)을 없앴습니다 — 세 데이터셋의 페이징 방식이 동일합니다.
   기존 `enforcement`의 "1페이지부터 500행 창을 잘라 쓰기" 경로도 제거되어, 3종 모두 같은 방식으로 페이지를 넘습니다.
3. `since` 스캔이 실제로 2페이지 이후로 진행합니다(기존에는 오프셋 때문에 1페이지에서 멈춤).
4. `enforcement`는 행 목록만 돌려주고(총계는 각 행의 `total_count`), 범위를 넘는 페이지는 **빈 배열**이라 총계를 알 수
   없습니다. 이때 1페이지 1행을 한 번 더 읽어 `paging.total`을 실제값(84)으로 채웁니다.

## 4. 테스트 (`pytest -q` 65 passed)

* `tests/conftest.py`의 포털 스텁을 실서버 의미(페이지 번호)로 교체 — 기존 스텁이 행 오프셋으로 해석해 버그를 가리고 있었습니다.
* 회귀 테스트 추가: `test_page_2_is_not_empty_and_continues_page_1`, `test_test_failures_page_3_at_one_row_per_page`,
  `test_page_past_the_end_is_empty_but_reports_the_total`, `test_since_walks_more_than_one_page`,
  `test_enforcement_page_past_the_end_reports_the_total`.

## 5. 로컬 실서버 연동 확인 (모의 전송 없이 실제 포털 호출)

| 요청 | 결과 |
|---|---|
| recalls page1/50 | total 398, returned 50, 첫 3000238495 |
| recalls page2/50 | total 398, returned 50, 첫 3000236314, **page1과 ID 중복 0** |
| recalls page2/100 | total 398, returned 100 |
| test-failures page2/50 | total 467, returned 50 |
| test-failures page3/50 | total 467, returned 50 |
| enforcement page2/50 | total 84, returned 34 |
| enforcement page2/100 | returned 0, total 84 (1페이지뿐) |
| recalls since=2026-01-01, pageSize 20 | returned 200, scannedPages 10 (수정 전에는 1페이지에서 멈춤) |

배포 후 실서버(`https://regulatory-data-api.onrender.com`) 결과는 `LIVE.md` §9에 기록.
