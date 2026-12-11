# 별표 영문명 데이터 (`tools/data/mfds_annex_en_map.json`)

`/v1/mfds/compliance-check`가 영문 INCI 목록도 대조할 수 있도록, 식약처 별표 1·2의 각 행에
영문명을 붙인 데이터입니다. **한글명을 영문으로 옮겨 적은 값은 한 건도 없습니다.** 영문명은
아래 두 출처가 그 행의 **CAS 번호에 대해 직접 적어 둔 이름**만 붙였습니다.

| source | 무엇 | 어디서 |
|---|---|---|
| `cosing_inci` | EU CosIng의 INCI 표시명 (예: `HYDROQUINONE`, `PHENOXYETHANOL`) | EU Search API(`GROWTH_COSING`) — CosIng 공개 웹앱이 쓰는 그 API, 2026-12-11 수집 |
| `eu_annex_ii` | EU 화장품규정 1223/2009 별표 II의 영문 원료명을 단일 물질명으로 정리한 값 (예: `Naphthalene`, `Nickel sulphate`) | CosIng 별표 II CSV 내보내기 |

한국 별표 1은 EU 별표 II를 거의 그대로 옮긴 목록이라, CAS로 이어 붙이면 같은 물질에
대한 영문 표기가 나옵니다.

## 붙이는 규칙

1. **CAS 일치만 인정.** 출처가 그 CAS에 대해 적어 둔 이름만. 발음·번역 추정 없음.
2. **조건부 금지는 영문명을 붙이지 않음.** 예: "과산화물가가 10mmol/L을 초과하는 Abies alba의
   오일", "셀렌 및 그 화합물(셀레늄아스파테이트는 제외)". 영문명을 붙이면 조건을 만족하는
   합법 제품까지 금지로 뜨기 때문. 이 행들은 지금도 한글명으로만 매칭됩니다.
3. **계열 표기는 확장 허용.** "X 및 그 염류"처럼 그 계열 전체가 금지인 행은 출처가 그 CAS에
   연결한 염·화합물 이름을 모두 붙입니다(모두 금지 대상이므로 오탐이 아님).
4. **여러 원료로 번지는 EU 문구는 버림.** "Selenium and its compounds", "oils of Abies alba ..."
   같은 문구는 추출물·오일 수십 개로 이어지므로 채택하지 않았습니다(`build_precise.py`가 363건
   제외).

## 커버리지 (2026-12-11)

| 별표 | 행 | 영문명 있음 | 그중 INCI 표시명 |
|---|---|---|---|
| 별표 1 (사용금지) | 1,077 | **635 (59.0%)** | 304 (28.2%) |
| 별표 2 (제한) | 248 | **230 (92.7%)** | 230 (92.7%) |

별표 1의 나머지 442행은 의약품 성분(갈란타민·니코틴·날로르핀 등), 호르몬, 식물 추출물 분류처럼
**INCI 표시명 자체가 존재하지 않는** 원료입니다. 영문 전성분표에는 나올 수 없는 이름이라
영문명을 만들어 넣으면 오히려 오탐이 됩니다. 그래서 응답은
`sourceErrors.english_names_partial_annex1`로 "영문 커버리지는 부분적"이라고 밝히고,
한글 전성분(전성분 표시)을 함께 보내라고 안내합니다.

## 재생성

```bash
python tools/apply_mfds_en_names.py           # 표에 반영
python tools/apply_mfds_en_names.py --check   # CI: 표가 매핑과 어긋나면 1
```

매핑 자체를 다시 만들 때 쓰는 수집 스크립트는 작업 당시 워크스페이스에만 두었습니다
(`cas_raw.json` → `annex_en_map.json`). 다시 만들려면 같은 경로로 CosIng를 조회하면 됩니다:
`itemType=ingredient`의 `casNo` 와일드카드 검색, 그리고 Annex II `substance` 행의
`identifiedIngredient` ID를 `substanceId`로 해석하는 2단계.
