---
title: "How to Auto-Screen K-Beauty Formulas Against Korea's MFDS Banned and Restricted Ingredient Lists"
published: true
description: "A short Python script that checks a Korean cosmetic ingredient list against the MFDS annexes, keeps the legal basis with every flag, and refuses to call a result 'clean' when it could only partly check."
tags: api, python, compliance, ecommerce
---

If you import, distribute or list Korean cosmetics for the Korean market, one question comes before registration, customs paperwork or a marketplace listing: **does any ingredient in this formula appear on Korea's banned or restricted lists?**

The answer lives in the annexes of a Korean-language notice from the Ministry of Food and Drug Safety (MFDS), the 「화장품 안전기준 등에 관한 규정」. [Annex 1 lists ingredients that cannot be used at all; Annex 2 lists those that need limits](https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201), such as preservatives and UV filters. The current full text is 고시 제2026-19호 (in force 2026-03-18). Checking a supplier's spreadsheet against that by hand does not scale past a few SKUs.

This post builds a small checker, and, more usefully, shows two traps that make naive checkers dangerous — including one I had to fix in the API itself.

## Scope: what this check is for

Korea's standard applies to cosmetics sold in Korea. [Products made solely for export may follow the importing country's rules instead](https://www.easylaw.go.kr/CSA/template/hwp/csm/1301/3-1-1-17/parsed/content.view.html), so for an export to the EU or US you still need those markets' lists. Use this check for Korea-bound or Korea-sold products, or to vet a Korean manufacturer's formula against Korean standards.

## The call

I'm using the [Regulatory Data API on RapidAPI](https://rapidapi.com/inventorintp/api/regulatory-data-api). The rule table is bundled, so there is no upstream service to fail. A single call accepts one INCI list, in Korean or English, or a batch of up to 200 products.

```python
import os
import requests

URL = "https://regulatory-data-api.p.rapidapi.com/v1/mfds/compliance-check"
HEADERS = {
    "x-rapidapi-key": os.environ["RAPIDAPI_KEY"],
    "x-rapidapi-host": "regulatory-data-api.p.rapidapi.com",
    "Content-Type": "application/json",
}


def screen(products, post=requests.post):
    """products: [{"name": ..., "inci": "comma, separated, list"}]"""
    r = post(URL, headers=HEADERS, json={"products": products}, timeout=30)
    r.raise_for_status()
    return r.json()["data"]


def report(data):
    for row in data["results"]:
        print(f"{row['product_name']}: {row['verdict']}")
        for key in ("prohibited_ingredients", "restricted_ingredients", "fragrance_allergens"):
            for hit in row[key]:
                basis = hit["legal_basis"]
                limit = f" (limit {hit['limit']})" if hit.get("limit") else ""
                print(f"  - {hit['ingredient']}{limit}: {basis['provision']} / {basis['effect']}")
    for err in data["sourceErrors"]:
        print(f"  ! [{err['severity']}] {err['kind']}")
```

## Trap 1: the same formula, two answers

Korean cosmetics submissions use Korean ingredient names (전성분); the supplier sheets I get are usually English INCI. Ideally those two inputs give the same answer. Mine did not:

```python
data = screen([
    {"name": "Serum (English list)", "inci": "Water, Glycerin, Hydroquinone, Phenoxyethanol, Limonene"},
    {"name": "Serum (Korean list)",  "inci": "정제수, 글리세린, 히드로퀴논, 페녹시에탄올, 리모넨"},
])
report(data)
```

Real output (2026-12-11):

```text
Serum (English list): prohibited
  - Hydroquinone: 별표 1 / prohibited
  - Phenoxyethanol (limit 1.0%): 별표 2 / restricted
  - Limonene: 알레르기 유발성분 / labelling_required
Serum (Korean list): prohibited
  - 히드로퀴논: 별표 1 / prohibited
  - 페녹시에탄올 (limit 1.0%): 별표 2 / restricted
  - 리모넨: 알레르기 유발성분 / labelling_required
```

They agree now. They did **not** last week: the English list returned `restricted` and sailed past hydroquinone, a substance on Annex 1.

The annexes are Korean text. My first table carried Korean names for all 1,077 Annex 1 entries and English names for only part of Annex 2, so an English-only list could never produce `prohibited`. The fix was not to translate the Korean names — that is how you invent a name that matches nothing, or worse, matches the wrong thing. It was to join each annex row to English names **by CAS number** from sources that publish both:

- EU CosIng's INCI glossary names, and
- the English wording of the EU Cosmetics Regulation Annex II, which Korea's Annex 1 mirrors closely.

The result is honest rather than total: **635 of 1,077 Annex 1 rows now carry an English name** (304 of them a real INCI name), and 230 of 248 on Annex 2. The other 442 are drug substances and botanical categories — galantamine, nicotine, naphthylamines — that have no INCI name at all, because nobody puts them on a cosmetic label. Two rules keep that from turning into false alarms:

- **Conditional rows get no English name.** "Oils of *Abies alba* with a peroxide value above 10 mmol/L" is not a ban on every fir extract, so an English alias there would flag legal products.
- **Exact matches only.** No fuzzy matching: a flag that fires on a look-alike name is worse than no flag.

## Trap 2: "clean" must mean "I could check"

Every response has a `sourceErrors` array, and it is empty only when the check could really evaluate the input. Send an ordinary English list with nothing on the annexes and you get this:

```text
Simple moisturiser: no_restriction_found
  ! [warning] english_names_partial_annex1
```

```json
{
  "source": "mfds_rule_table",
  "kind": "english_names_partial_annex1",
  "severity": "warning",
  "message": "Annex 1 (prohibited) carries an English name for 635 of its 1077 entries (59.0%). The rest are drug substances and botanical categories with no INCI name, so an unmatched English ingredient may still be on Annex 1: send the Korean full-ingredient list (전성분) as well for a complete screen.",
  "affected_results": [0],
  "annex1_entries": 1077,
  "annex1_english_names": 635
}
```

It fires only on a clean verdict: if a product is already flagged, the warning adds nothing. If the rule table cannot be read at all you get an HTTP 503 instead of an empty list that looks like a pass.

The practical rule: **a clean result is only clean if `verdict` is not prohibited and `sourceErrors` is empty.** With an English-only list, that almost never holds, so treat a clean English pass as provisional and ask the manufacturer for the Korean full-ingredient list.

## Where to put it

A CI-style gate that tells the difference between "blocked" and "clean but provisional":

```python
def blocked(data):
    return any(e["severity"] == "error" for e in data["sourceErrors"]) or any(
        r["verdict"] in ("prohibited", "restricted") for r in data["results"])


def provisional_clean(data):
    return not blocked(data) and any(
        e["kind"] == "english_names_partial_annex1" for e in data["sourceErrors"])


data = screen(products)          # products: your supplier sheet, as a list of dicts
report(data)
if blocked(data):
    raise SystemExit(1)          # a human has to look at this product
if provisional_clean(data):
    print("clean, but the English list could not cover all of Annex 1")
```

Anything blocked goes to a human, which is the right outcome for a compliance gate. If you'd rather not write code, [Regulatory Screen](https://yooniverse418.gumroad.com/l/regulatory-screen) packages the same screening as importable n8n workflows.

## Reading a flag

One flag, as the API returns it — the legal basis travels with the answer, so a reviewer can check the row in the Korean text instead of trusting the verdict:

```json
{
  "ingredient": "Hydroquinone",
  "matched_inci": "HYDROQUINONE",
  "name_ko": "히드로퀴논",
  "legal_basis": {
    "instrument": "화장품 안전기준 등에 관한 규정",
    "provision": "별표 1",
    "parent_act": "화장품법 제8조제1항",
    "effect": "prohibited",
    "table_edition": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)"
  }
}
```

`table_edition` matters: the annexes change. The bundled table is checked against the MFDS notice list, and if a newer full text appears the response says so with a `rule_table_superseded` warning instead of quietly answering from a stale table.

## What this does not do

- **It matches names, not concentrations.** Annex 2 limits are returned (for example 1.0% for phenoxyethanol), but a formula's actual percentages aren't public, so it never says a limit is exceeded.
- **Matching is exact after normalising case and punctuation.** No fuzzy matching.
- **It isn't legal advice**, and it doesn't cover claims, labelling text or advertising review.
- **Allergens are a labelling duty, not a ban**, and come from a separate notice. The response says so in `legal_basis.effect`.
- **English coverage is partial**, by design, as described above.

The API (with a free tier) is on [RapidAPI](https://rapidapi.com/inventorintp/api/regulatory-data-api). If you hit a case where the answer looks wrong, I'd like to see the ingredient list.
