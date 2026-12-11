<!--
RapidAPI Hub listing copy (Studio -> Hub Listing -> Overview / Docs).
Pasted into the listing on 2026-12-11 along with the 100-call BASIC plan; the plan table here
matches the live listing (BASIC $0/100, PRO $19/1,000, ULTRA $79/10,000).
-->

**Check a cosmetic ingredient list against Korea's MFDS banned and restricted ingredient annexes before you import it, register it or launch it — one call, one verdict per product, the legal basis attached to every flag.**

Korean cosmetics rules live in Korean-language annexes of an MFDS notice. This API turns them into a deterministic JSON answer your pipeline, marketplace back-office or n8n/Make workflow can act on. The rule table follows the current full text, **고시 제2026-19호 (시행 2026-03-18)**.

### What one call returns

- **A verdict per product**: `prohibited`, `restricted` or `no_restriction_found`.
- **Every hit with its limit and its legal basis** (`legal_basis`): instrument, annex, parent article of the Cosmetics Act, and the edition of the rule table used.
- **Fragrance allergens**, reported as a *labelling duty* under the separate labelling notice — not as a ban.
- **Korean and English ingredient names**, both matched. English names are tied to each annex row by CAS number, never by transliteration (see the coverage note below).
- **A `sourceErrors` list** that is empty only when the check could really evaluate your input. It is how you tell *"nothing found"* from *"could not check"* (see below).
- **Batches**: send up to 200 products in one call (server cap), so a 100-call monthly plan can cover a large catalogue.
- Offline rule table, no upstream dependency: server time is reported in every response (`meta.elapsed_ms`; 35–55 ms in our local tests — network time is on top).

### Try it

```bash
curl -s -X POST https://regulatory-data-api.p.rapidapi.com/v1/mfds/compliance-check \
  -H "x-rapidapi-key: $RAPIDAPI_KEY" \
  -H "x-rapidapi-host: regulatory-data-api.p.rapidapi.com" \
  -H "Content-Type: application/json" \
  -d '{"productName":"Brightening serum","inciText":"Water, Glycerin, Hydroquinone, Phenoxyethanol, Limonene"}'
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
        "ingredient": "Hydroquinone",
        "matched_inci": "HYDROQUINONE",
        "legal_basis": {
          "instrument": "화장품 안전기준 등에 관한 규정",
          "provision": "별표 1",
          "parent_act": "화장품법 제8조제1항",
          "effect": "prohibited",
          "table_edition": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)"
        }
      }],
      "restricted_ingredients": [{
        "ingredient": "Phenoxyethanol", "limit": "1.0%",
        "legal_basis": { "provision": "별표 2", "parent_act": "화장품법 제8조제2항", "effect": "restricted" }
      }],
      "fragrance_allergens": [{
        "ingredient": "Limonene",
        "legal_basis": { "effect": "labelling_required" }
      }]
    }],
    "sourceErrors": []
  }
}
```

`sourceErrors` is empty here because every source answered and the input could be evaluated. Send a Korean only list, or a product whose English ingredients do not match anything, and the field tells you what that clean verdict is worth (below).

### Know when the answer is incomplete — `sourceErrors`

A compliance tool that says "clean" when it could not check is worse than no tool. So every response carries `data.sourceErrors`:

| `kind` | Meaning |
|---|---|
| `english_names_partial_annex1` | Annex 1 (prohibited) carries an English name for 635 of its 1,077 entries (304 of them a real INCI glossary name). The rest are drug substances and botanical categories with no INCI name at all, so an **unmatched English ingredient may still be banned** in Korea. Send the Korean full-ingredient list (전성분) as well for a complete Annex 1 screen. Raised only when a clean verdict was produced. |
| `rule_table_superseded` | MFDS has published a newer full text than the table was built from. The response names both. |

If the rule table cannot be read at all you get `503 rule_table_unavailable`, never an empty "all clear".

Treat a non-empty `sourceErrors` as "needs a human look", not as a pass.

### Where the English names come from

The annexes are Korean. English names are joined on **exact CAS number** to two sources: EU CosIng INCI glossary names, and the English wording of the EU Cosmetics Regulation Annex II (Korea's Annex 1 mirrors it closely). No name is transliterated from Korean, and rows whose ban is conditional (a peroxide value, an excluded salt) get no English name at all — a false `prohibited` is worse than a miss. Annex 2 (restricted) is at 230 of 248 entries in English.

### Who it is for

- Importers, distributors and cross-border sellers bringing cosmetics **into or selling them in Korea**, who need a pre-check before registration or customs paperwork.
- Marketplaces and 3PLs that want to screen supplier ingredient lists automatically.
- Brands and sourcing teams vetting a Korean manufacturer's formula against Korean standards.

### Plans

| Plan | Price | Calls / month |
|---|---|---|
| BASIC | $0 | 100 |
| PRO | $19 | 1,000 |
| ULTRA | $79 | 10,000 |

One call may contain a batch; usage metering is also reported per response (`meta.units`, labelled `products_checked`).

### What it does not do

- **It is not legal advice or a certification.** It matches ingredient *names* against the rule table; it cannot know concentrations in your formula, so it never decides whether a limit is exceeded.
- **Matching is exact after normalisation** (case, punctuation, spacing, a few INCI synonyms). There is no fuzzy matching, because a flag that fires on a similar-looking name is worse than none.
- **Export-only products are outside this standard.** Korean law lets products made only for export follow the importing country's rules; this API does not check EU, US or other destination-market lists.
- **Ingredient names only.** Claims, labelling text and advertising review are separate processes.

### More endpoints in the same key

Korea MFDS food recalls, inspection failures and administrative measures (live, English field names, Korean values) · openFDA aesthetic-device radar (510(k), PMA, MAUDE, recalls) · SEC EDGAR Form D and filings · the same tools over MCP.

*Public regulatory data; credit the publishers (MFDS, openFDA, SEC) where you republish.*

