window.__TEXT = "Water, Glycerin, Butylene Glycol, Caprylic/Capric Triglyceride, Cetearyl Alcohol, Titanium Dioxide, Phenoxyethanol, Hydroquinone, Linalool, Limonene, Tocopherol, Xanthan Gum";
window.__ENVELOPE = {
 "ok": true,
 "tool": "mfds.compliance_check",
 "data": {
  "report": {
   "products_checked": 1,
   "verdict_counts": {
    "prohibited": 1
   },
   "checked_at": "2026-12-11T22:59:45+00:00",
   "regulation_reference": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)",
   "table_coverage": {
    "prohibited_annex1": 1077,
    "restricted_annex2": 248,
    "allergens": 26,
    "annex1_with_english_name": 635,
    "annex1_with_inci_name": 304,
    "annex2_with_english_name": 230,
    "annex2_with_inci_name": 230,
    "english_names_note": "영문명은 CAS 번호가 일치하는 경우에만 붙였습니다(EU CosIng INCI 사전명, EU 1223/2009 별표 II 영문 원문). 한글명을 영문으로 옮겨 적은 값은 없습니다. 별표 1의 나머지 항목은 의약품 성분·식물 추출물 분류처럼 INCI 표시명 자체가 없는 원료입니다.",
    "edition_check": "표의 별표 1·2 항목(CAS 집합)을 식약처 고시 제2026-19호 원문(PDF)과 대조해 동일함을 확인했습니다(2026-12-11). verification/mfds-2026-19-annex-check.md 참고."
   },
   "licence": "공공데이터/법령 정보. 별표 항목 자체는 법령 원문이며 별도 이용허락 제한이 없다.",
   "source_urls": {
    "rule_page": "https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201",
    "annex1_prohibited": "https://www.law.go.kr/LSW/flDownload.do?flSeq=163026857",
    "annex2_restricted": "https://www.law.go.kr/LSW/flDownload.do?flSeq=163026949"
   },
   "limits_note": "limit 은 '한국에서 이 성분을 이 농도까지만 쓸 수 있다'는 규정값입니다. 제품의 실제 배합 농도는 공개되지 않으므로 초과 여부는 판정하지 않습니다.",
   "matching_note": "정규화 후 정확히 일치하는 항목만 플래그합니다(부분·유사 매칭 없음). 별표에 영문 INCI가 없어 매칭되지 않은 성분은 unmatched_ingredients에 남습니다."
  },
  "results": [
   {
    "product_name": null,
    "brand": null,
    "url": null,
    "reference_id": null,
    "verdict": "prohibited",
    "ingredients_count": 12,
    "matched_count": 6,
    "coverage_pct": 50.0,
    "prohibited_count": 1,
    "restricted_count": 3,
    "allergen_count": 2,
    "prohibited_ingredients": [
     {
      "ingredient": "Hydroquinone",
      "matched_inci": "HYDROQUINONE",
      "name_ko": "히드로퀴논",
      "type": "prohibited",
      "section": null,
      "limit": "",
      "note": "",
      "cas": [
       "123-31-9"
      ],
      "reference": "MFDS 고시 제2026-19호 별표 1",
      "legal_basis": {
       "instrument": "화장품 안전기준 등에 관한 규정",
       "provision": "별표 1",
       "parent_act": "화장품법 제8조제1항",
       "effect": "prohibited",
       "table_edition": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)",
       "url": "https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201"
      }
     }
    ],
    "restricted_ingredients": [
     {
      "ingredient": "Titanium Dioxide",
      "matched_inci": "Titanium Dioxide",
      "name_ko": "티타늄디옥사이드",
      "type": "restricted",
      "section": "자외선 차단성분",
      "limit": "25%",
      "note": "",
      "cas": [
       "13463-67-7"
      ],
      "reference": "MFDS 고시 제2026-19호 별표 2",
      "legal_basis": {
       "instrument": "화장품 안전기준 등에 관한 규정",
       "provision": "별표 2",
       "parent_act": "화장품법 제8조제2항",
       "effect": "restricted",
       "table_edition": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)",
       "url": "https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201"
      }
     },
     {
      "ingredient": "Phenoxyethanol",
      "matched_inci": "Phenoxyethanol",
      "name_ko": "페녹시에탄올",
      "type": "restricted",
      "section": "보존제 성분",
      "limit": "1.0%",
      "note": "",
      "cas": [
       "122-99-6"
      ],
      "reference": "MFDS 고시 제2026-19호 별표 2",
      "legal_basis": {
       "instrument": "화장품 안전기준 등에 관한 규정",
       "provision": "별표 2",
       "parent_act": "화장품법 제8조제2항",
       "effect": "restricted",
       "table_edition": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)",
       "url": "https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201"
      }
     },
     {
      "ingredient": "Tocopherol",
      "matched_inci": "TOCOPHEROL",
      "name_ko": "비타민E(토코페롤)",
      "type": "restricted",
      "section": "기타",
      "limit": "20%",
      "note": "",
      "cas": [
       "58-28-4",
       "16698-35-4",
       "10191-41-0",
       "119-13-1",
       "1406-18-4",
       "59-02-9",
       "2074-53-5",
       "7616-22-0",
       "1406-66-2"
      ],
      "reference": "MFDS 고시 제2026-19호 별표 2",
      "legal_basis": {
       "instrument": "화장품 안전기준 등에 관한 규정",
       "provision": "별표 2",
       "parent_act": "화장품법 제8조제2항",
       "effect": "restricted",
       "table_edition": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)",
       "url": "https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201"
      }
     }
    ],
    "fragrance_allergens": [
     {
      "ingredient": "Linalool",
      "matched_inci": "Linalool",
      "name_ko": "리날룰",
      "type": "allergen",
      "section": "알레르기 유발 성분 (향료 26종)",
      "limit": "",
      "note": "EU 화장품규정 1223/2009 별표 III 표시 대상 향료 알레르기 성분. 국내 표시기준도 착향제 구성성분 중 알레르기 유발물질의 명칭 표시를 권장한다.",
      "cas": [],
      "reference": "화장품 사용할 때의 주의사항 및 알레르기 유발성분 표시에 관한 규정 (표시 의무)",
      "legal_basis": {
       "instrument": "화장품 사용할 때의 주의사항 및 알레르기 유발성분 표시에 관한 규정",
       "provision": "알레르기 유발성분",
       "effect": "labelling_required",
       "note": "Name must be declared on the label above the rule's concentration thresholds; this is not a use ban.",
       "current_notice": "제2026-56호",
       "url": "https://www.mfds.go.kr/brd/m_211/view.do?seq=14985"
      }
     },
     {
      "ingredient": "Limonene",
      "matched_inci": "Limonene",
      "name_ko": "리모넨",
      "type": "allergen",
      "section": "알레르기 유발 성분 (향료 26종)",
      "limit": "",
      "note": "EU 화장품규정 1223/2009 별표 III 표시 대상 향료 알레르기 성분. 국내 표시기준도 착향제 구성성분 중 알레르기 유발물질의 명칭 표시를 권장한다.",
      "cas": [],
      "reference": "화장품 사용할 때의 주의사항 및 알레르기 유발성분 표시에 관한 규정 (표시 의무)",
      "legal_basis": {
       "instrument": "화장품 사용할 때의 주의사항 및 알레르기 유발성분 표시에 관한 규정",
       "provision": "알레르기 유발성분",
       "effect": "labelling_required",
       "note": "Name must be declared on the label above the rule's concentration thresholds; this is not a use ban.",
       "current_notice": "제2026-56호",
       "url": "https://www.mfds.go.kr/brd/m_211/view.do?seq=14985"
      }
     }
    ],
    "by_section": {
     "자외선 차단성분": 1,
     "보존제 성분": 1,
     "기타": 1
    },
    "unmatched_count": 6,
    "unmatched_ingredients": [
     "Water",
     "Glycerin",
     "Butylene Glycol",
     "Caprylic/Capric Triglyceride",
     "Cetearyl Alcohol",
     "Xanthan Gum"
    ],
    "regulation_reference": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)",
    "checked_at": "2026-12-11T22:59:45+00:00",
    "ingredient_list": [
     "Water",
     "Glycerin",
     "Butylene Glycol",
     "Caprylic/Capric Triglyceride",
     "Cetearyl Alcohol",
     "Titanium Dioxide",
     "Phenoxyethanol",
     "Hydroquinone",
     "Linalool",
     "Limonene",
     "Tocopherol",
     "Xanthan Gum"
    ]
   }
  ],
  "legal_basis": [
   {
    "key": "cosmetic_safety_standard",
    "instrument": "화장품 안전기준 등에 관한 규정",
    "instrument_en": "Regulation on Safety Standards, etc. for Cosmetics",
    "issuer": "식품의약품안전처",
    "parent_act": "화장품법 제8조",
    "provisions": {
     "별표 1": "사용할 수 없는 원료",
     "별표 2": "사용상의 제한이 필요한 원료"
    },
    "table_edition": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)",
    "current_notice": {
     "notice": "제2026-19호",
     "date": "2026-03-18",
     "url": "https://www.mfds.go.kr/brd/m_211/view.do?seq=14956"
    },
    "table_is_current": true,
    "source_urls": {
     "rule_page": "https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201",
     "annex1_prohibited": "https://www.law.go.kr/LSW/flDownload.do?flSeq=163026857",
     "annex2_restricted": "https://www.law.go.kr/LSW/flDownload.do?flSeq=163026949"
    }
   },
   {
    "key": "allergen_labelling",
    "instrument": "화장품 사용할 때의 주의사항 및 알레르기 유발성분 표시에 관한 규정",
    "issuer": "식품의약품안전처",
    "provisions": {
     "알레르기 유발성분": "표시 의무(사용 금지 아님)"
    },
    "current_notice": {
     "notice": "제2026-56호",
     "date": "2026-08-05",
     "url": "https://www.mfds.go.kr/brd/m_211/view.do?seq=14985"
    },
    "table_edition": null,
    "table_is_current": null,
    "source_urls": {}
   }
  ],
  "sourceErrors": []
 },
 "meta": {
  "request_id": "a5a4d55587c74acd",
  "elapsed_ms": 142.6,
  "units": 1,
  "units_label": "products_checked",
  "tool": "mfds.compliance_check",
  "version": "1.0.0"
 }
};
