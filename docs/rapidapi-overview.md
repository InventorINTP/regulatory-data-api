<!--
RapidAPI Hub listing copy (Studio -> Hub Listing -> Overview / Short description).
Written 2026-12-11. Items marked [CONFIRM] depend on settings only the listing owner can see.
-->

## Short description (paste into the short-description field)

Check cosmetic ingredient lists against Korea's MFDS banned/restricted lists before you import, register or launch — with the legal basis on every flag.

*(148 characters. If the field is shorter, cut after "restricted lists".)*

---

## Overview (long description)

**Check a cosmetic ingredient list against Korea's MFDS banned and restricted ingredient annexes before you import it, register it or launch it — one call, one verdict per product, the legal basis attached to every flag.**

Korean cosmetics rules live in Korean-language annexes of an MFDS notice. This API turns them into a deterministic JSON answer your pipeline, marketplace back-office or n8n/Make workflow can act on.

### What one call returns

- **A verdict per product**: `prohibited`, `restricted` or `no_restriction_found`.
- **Every hit with its limit and its legal basis** (`legal_basis`): instrument, annex, parent article of the Cosmetics Act, and the edition of the rule table used.
- **Fragrance allergens**, reported as a *labelling duty* under the separate labelling notice — not as a ban.
- **A `sourceErrors` list** that is empty only when the check could really evaluate your input. It is how you tell *"nothing found"* from *"could not check"* (see below).
- **Batches**: send up to 200 products in one call (server cap), so a 100-call monthly plan can cover a large catalogue.
- Offline rule table, no upstream dependency: server time is reported in every response (`meta.elapsed_ms`; 35–55 ms in our local tests — network time is on top).

### Try it

```bash
curl -s -X POST https://regulatory-data-api.p.rapidapi.com/v1/mfds/compliance-check \
  -H "x-rapidapi-key: $RAPIDAPI_KEY" \
  -H "x-rapidapi-host: regulatory-data-api.p.rapidapi.com" \
  -H "Content-Type: application/json" \
  -d '{"productName":"Brightening serum","inciText":"정제수, 글리세린, 히드로퀴논, 페녹시에탄올, 리모넨"}'
```

Trimmed response (real output, 2026-12-11):

```json
{
  "ok": true,
  "tool": "mfds.compliance_check",
  "data": {
    "results": [{
      "product_name": "Brightening serum",
      "verdict": "prohibited",
      "prohibited_ingredients": [{
        "ingredient": "히드로퀴논",
        "legal_basis": {
          "instrument": "화장품 안전기준 등에 관한 규정",
          "provision": "별표 1",
          "parent_act": "화장품법 제8조제1항",
          "effect": "prohibited"
        }
      }],
      "restricted_ingredients": [{
        "ingredient": "페녹시에탄올", "limit": "1.0%",
        "legal_basis": { "provision": "별표 2", "parent_act": "화장품법 제8조제2항", "effect": "restricted" }
      }],
      "fragrance_allergens": [{
        "ingredient": "리모넨",
        "legal_basis": { "effect": "labelling_required" }
      }]
    }],
    "sourceErrors": [{
      "source": "mfds_rule_table",
      "kind": "rule_table_superseded",
      "severity": "warning",
      "message": "The bundled rule table follows '... 고시 제2025-63호 ...', but MFDS lists 고시 제2026-19호 (2026-03-18) as the current full text. ..."
    }]
  }
}
```

That `sourceErrors` entry is real and is exactly the point of the field; see below.

### Know when the answer is incomplete — `sourceErrors`

A compliance tool that says "clean" when it could not check is worse than no tool. So every response carries `data.sourceErrors`:

| `kind` | Meaning |
|---|---|
| `english_names_unavailable_annex1` | The banned-ingredient annex is matched by **Korean ingredient name**. An English-only INCI list cannot return `prohibited`. Send Korean names (or both). |
| `rule_table_superseded` | MFDS has published a newer full text than the table was built from. The response names both. |

If the rule table cannot be read at all you get `503 rule_table_unavailable`, never an empty "all clear".

Treat a non-empty `sourceErrors` as "needs a human look", not as a pass.

### Who it is for

- Importers, distributors and cross-border sellers bringing cosmetics **into or selling them in Korea**, who need a pre-check before registration or customs paperwork.
- Marketplaces and 3PLs that want to screen supplier ingredient lists automatically.
- Brands and sourcing teams vetting a Korean manufacturer's formula against Korean standards.

### Plans

| Plan | Price | Calls / month |
|---|---|---|
| BASIC | $0 | 100 [CONFIRM: currently 25 on the live listing] |
| PRO | $19 | 1,000 [CONFIRM] |
| ULTRA | $79 | 10,000 [CONFIRM] |

One call may contain a batch; usage metering is also reported per response (`meta.units`, labelled `products_checked`).

### What it does not do

- **It is not legal advice or a certification.** It matches ingredient *names* against the rule table; it cannot know concentrations in your formula, so it never decides whether a limit is exceeded.
- **Matching is exact after normalisation** (case, punctuation, spacing, a few INCI synonyms). There is no fuzzy matching, because a flag that fires on a similar-looking name is worse than none.
- **Export-only products are outside this standard.** Korean law lets products made only for export follow the importing country's rules; this API does not check EU, US or other destination-market lists.
- **Ingredient names only.** Claims, labelling text and advertising review are separate processes.

### More endpoints in the same key

Korea MFDS food recalls, inspection failures and administrative measures (live, English field names, Korean values) · openFDA aesthetic-device radar (510(k), PMA, MAUDE, recalls) · SEC EDGAR Form D and filings · the same tools over MCP.

*Public regulatory data; credit the publishers (MFDS, openFDA, SEC) where you republish.*
