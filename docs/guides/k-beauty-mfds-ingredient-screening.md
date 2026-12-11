<!--
BEFORE PUBLISHING (internal note, delete this block):
1. Dev.to draft: `published: false` on purpose. Flip it yourself after review.
2. The sample output below includes the `rule_table_superseded` warning because the bundled table
   still follows 고시 제2025-63호. If you refresh the table to 제2026-19호 first, re-run the script and
   update the "What the API told me about itself" section; that warning will be gone.
3. While the table trails the current notice, `needs_review()` in the CI-gate example is True for EVERY input
   (the superseded warning is always present), so that gate exits non-zero on everything. Refresh first.
4. Cover image and canonical_url are left unset.
-->
---
title: "How to Auto-Screen K-Beauty Formulas Against Korea's MFDS Banned and Restricted Ingredient Lists"
published: false
description: "A short Python script that checks a Korean cosmetic ingredient list against the MFDS annexes, keeps the legal basis with every flag, and refuses to call a result 'clean' when it could not check."
tags: api, python, compliance, ecommerce
---

If you import, distribute or list Korean cosmetics for the Korean market, one question comes before registration, customs paperwork or a marketplace listing: **does any ingredient in this formula appear on Korea's banned or restricted lists?**

The answer lives in the annexes of a Korean-language notice from the Ministry of Food and Drug Safety (MFDS), the 「화장품 안전기준 등에 관한 규정」. [Annex 1 lists ingredients that cannot be used at all; Annex 2 lists those that need limits](https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000276068&chrClsCd=010201), such as preservatives and UV filters. Checking a supplier's spreadsheet against that by hand does not scale past a few SKUs.

This post builds a small checker, and, more usefully, shows two traps that make naive checkers dangerous.

## Scope: what this check is for

Korea's standard applies to cosmetics sold in Korea. [Products made solely for export may follow the importing country's rules instead](https://www.easylaw.go.kr/CSA/template/hwp/csm/1301/3-1-1-17/parsed/content.view.html), so for an export to the EU or US you still need those markets' lists. Use this check for Korea-bound or Korea-sold products, or to vet a Korean manufacturer's formula against Korean standards.

## The call

I'm using the [Regulatory Data API on RapidAPI](https://rapidapi.com/inventorintp/api/regulatory-data-api). The rule table is bundled, so there is no upstream service to fail. A single call accepts one INCI list or a batch of up to 200 products.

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
    for i, row in enumerate(data["results"]):
        print(f"{row['product_name']}: {row['verdict']}")
        for key in ("prohibited_ingredients", "restricted_ingredients", "fragrance_allergens"):
            for hit in row[key]:
                basis = hit["legal_basis"]
                limit = f" (limit {hit['limit']})" if hit.get("limit") else ""
                print(f"  - {hit['ingredient']}{limit}: {basis['provision']} / {basis['effect']}")
    for err in data["sourceErrors"]:
        print(f"  ! [{err['severity']}] {err['kind']}")


def needs_review(data):
    """A clean verdict only counts when nothing was left unchecked."""
    return bool(data["sourceErrors"]) or any(
        r["verdict"] == "prohibited" for r in data["results"])
```

## Trap 1: the same formula, two answers

The Korean annex text names ingredients in Korean. So I sent the *same* serum twice, once with an English INCI list and once with Korean names:

```python
data = screen([
    {"name": "Serum (English list)", "inci": "Water, Glycerin, Hydroquinone, Phenoxyethanol, Limonene"},
    {"name": "Serum (Korean list)",  "inci": "정제수, 글리세린, 히드로퀴논, 페녹시에탄올, 리모넨"},
])
report(data)
```

Real output (2026-12-11):

```text
Serum (English list): restricted
  - Phenoxyethanol (limit 1.0%): 별표 2 / restricted
  - Limonene: 알레르기 유발성분 / labelling_required
Serum (Korean list): prohibited
  - 히드로퀴논: 별표 1 / prohibited
  - 페녹시에탄올 (limit 1.0%): 별표 2 / restricted
  - 리모넨: 알레르기 유발성분 / labelling_required
  ! [warning] rule_table_superseded
  ! [warning] english_names_unavailable_annex1
```

Hydroquinone is on Annex 1. The English list **missed it**, because in this table Annex 1 has Korean names only (all 1,077 entries; English names exist for part of Annex 2). A checker that printed `restricted` and stopped would have waved through a banned ingredient.

That is what the `english_names_unavailable_annex1` entry is for: it says which results it affects (`affected_results: [0]`) and why. The practical rule: **always send Korean ingredient names** (ask the manufacturer for the Korean full-ingredient list, 전성분), and send English too if you have it.

## Trap 2: "clean" must mean "I could check"

Every response has a `sourceErrors` array, and it is empty only when the check could really evaluate the input. In the run above it also carried:

```text
rule_table_superseded: The bundled rule table follows '... 고시 제2025-63호 ...', but MFDS lists
고시 제2026-19호 (2026-03-18) as the current full text. Annex rows may differ; confirm against
the official text before relying on a clean result.
```

I'd rather get that warning than silent confidence. If the rule table can't be read at all, you get an HTTP 503 instead of an empty list that looks like a pass.

The same pattern is worth copying in your own code: a result is only "clean" if `verdict` is not prohibited **and** `sourceErrors` is empty.

## Where to put it

A CI-style gate for a catalogue import:

```python
import sys

data = screen(products)          # products: your supplier sheet, as a list of dicts
report(data)
sys.exit(1 if needs_review(data) else 0)
```

Anything that exits non-zero goes to a human, which is the right outcome for a compliance gate. If you'd rather not write code, [Regulatory Screen](https://yooniverse418.gumroad.com/l/regulatory-screen) packages the same screening as importable n8n workflows.

## What this does not do

- **It matches names, not concentrations.** Annex 2 limits are returned (for example 1.0% for phenoxyethanol), but a formula's actual percentages aren't public, so it never says a limit is exceeded.
- **Matching is exact after normalising case and punctuation.** No fuzzy matching: a flag firing on a look-alike name is worse than no flag.
- **It isn't legal advice**, and it doesn't cover claims, labelling text or advertising review.
- **Allergens are a labelling duty, not a ban**, and come from a separate notice. The response says so in `legal_basis.effect`.

The API (with a free tier) is on [RapidAPI](https://rapidapi.com/inventorintp/api/regulatory-data-api). If you hit a case where the answer looks wrong, I'd like to see the ingredient list.
