# MCP and n8n examples — copy, paste, run

Two ways to put this API in front of an agent or a workflow:

1. **MCP** — this server speaks MCP natively at `/mcp`, and the same data is also sold as Apify Actors that the official Apify MCP server can run per record.
2. **n8n** — one HTTP Request node, or the ready-made workflows in [`examples/n8n/`](n8n/).

Everything below was run against the live deployment on **2026-12-12 (KST)**. The verification log is at the end.

---

## 0. What you are connecting to

| Route | Base URL | Auth | Billing |
|---|---|---|---|
| RapidAPI (REST) | `https://regulatory-data-api.p.rapidapi.com` | `x-rapidapi-key` + `x-rapidapi-host` | BASIC $0 / 100 calls, PRO $19 / 1,000, ULTRA $79 / 10,000 per month |
| Render origin (REST) | `https://regulatory-data-api.onrender.com` | `X-API-Key: <key>` or `Authorization: Bearer <key>` | direct key from the publisher |
| Render origin (MCP) | `https://regulatory-data-api.onrender.com/mcp` | same two headers | same |
| Apify Actors (MCP or plain runs) | `https://mcp.apify.com`, `https://api.apify.com/v2/acts/...` | `APIFY_TOKEN` | pay per event (table in §3) |

Every tool is one endpoint and one metering unit:

| MCP tool / REST path | What it returns | Unit |
|---|---|---|
| `mfds.compliance_check` · `POST /v1/mfds/compliance-check` | Korean cosmetic ingredient verdicts with legal basis (offline, deterministic) | `products_checked` |
| `fda.aesthetic_radar` · `POST /v1/fda/aesthetic-radar` | openFDA 510(k)/PMA, MAUDE and recalls for aesthetic presets | `records` |
| `sec.edgar` · `POST /v1/sec/edgar` | Form D deals, company filings, XBRL financials | `filings` |
| `kr.food_recalls` · `POST /v1/kr/food/recalls` | MFDS 회수·판매중지 (live, keyless upstream) | `records` |
| `kr.food_test_failures` · `POST /v1/kr/food/test-failures` | MFDS 검사부적합 (domestic) | `records` |
| `kr.food_enforcement` · `POST /v1/kr/food/enforcement` | MFDS 행정처분 | `records` |

All responses share one envelope:

```json
{"ok": true, "tool": "kr.food_recalls", "data": { "...": "...", "sourceErrors": [] },
 "meta": {"request_id": "…", "elapsed_ms": 14093.6, "units": 33,
          "units_label": "records", "tool": "kr.food_recalls", "version": "1.0.0"}}
```

---

## 1. MCP — this server's own endpoint

Transport: **streamable HTTP** at `POST /mcp` (an SSE session is still available at `GET /mcp` for older clients).
Discovery methods (`initialize`, `ping`, `tools/list`, `resources/list`, `prompts/list`) are **open without a key**, so an agent can inspect the catalogue before you hand it credentials. `tools/call` needs the key.

### 1.1 Cursor — `.cursor/mcp.json`

```json
{
  "mcpServers": {
    "regulatory-data-api": {
      "url": "https://regulatory-data-api.onrender.com/mcp",
      "headers": {
        "X-API-Key": "YOUR_API_KEY"
      }
    }
  }
}
```

Subscribed on RapidAPI instead of holding a direct key? RapidAPI proxies **every** path, `/mcp` included, and RapidAPI stamps `X-RapidAPI-Proxy-Secret` on the request, which this service accepts (verified — see §5):

```json
{
  "mcpServers": {
    "regulatory-data-api": {
      "url": "https://regulatory-data-api.p.rapidapi.com/mcp",
      "headers": {
        "x-rapidapi-key": "YOUR_RAPIDAPI_KEY",
        "x-rapidapi-host": "regulatory-data-api.p.rapidapi.com"
      }
    }
  }
}
```

If your client needs long-lived SSE streaming and the gateway cuts it, use the Render origin with a direct key.

### 1.2 Claude Desktop

Header auth needs an explicit header, and Claude Desktop's config file only launches local (stdio) servers, so bridge the remote server with `mcp-remote`. In `claude_desktop_config.json` (Settings → Developer → Edit Config):

```json
{
  "mcpServers": {
    "regulatory-data-api": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://regulatory-data-api.onrender.com/mcp",
        "--header",
        "X-API-Key:${REG_API_KEY}"
      ],
      "env": {
        "REG_API_KEY": "YOUR_API_KEY"
      }
    }
  }
}
```

Keep the header as `Name:${VAR}` with **no space after the colon** — `mcp-remote` splits its arguments on spaces. Requires Node.js 18+. Fully quit and reopen Claude Desktop; the six tools appear in the tool picker.

### 1.3 Claude Code / CLI clients

```bash
claude mcp add --transport http regulatory-data-api \
  https://regulatory-data-api.onrender.com/mcp \
  --header "X-API-Key: YOUR_API_KEY"
```

### 1.4 One `tools/call` by hand

```bash
curl -s https://regulatory-data-api.onrender.com/mcp \
  -H "X-API-Key: $REG_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call",
       "params":{"name":"mfds.compliance_check",
                 "arguments":{"productName":"Brightening serum",
                              "inciText":"Water, Glycerin, Hydroquinone, Phenoxyethanol, Limonene"}}}'
```

The result carries the envelope twice — as a JSON string in `result.content[0].text` and as an object in `result.structuredContent` — so text-only and structured-output clients both work. Trimmed live answer:

```json
{"ok": true, "tool": "mfds.compliance_check",
 "data": {"report": {"products_checked": 1, "verdict_counts": {"prohibited": 1},
                     "regulation_reference": "화장품 안전기준 등에 관한 규정 (식약처 고시 제2026-19호, 시행 2026-03-18)"},
          "results": [{"product_name": "Brightening serum", "verdict": "prohibited",
                       "prohibited_ingredients": [{"ingredient": "Hydroquinone", "matched_inci": "HYDROQUINONE",
                         "legal_basis": {"provision": "별표 1", "parent_act": "화장품법 제8조제1항",
                                         "effect": "prohibited"}}],
                       "restricted_ingredients": [{"ingredient": "Phenoxyethanol", "limit": "1.0%"}],
                       "fragrance_allergens": [{"ingredient": "Limonene"}]}],
          "sourceErrors": []}}
```

Other tools take the same arguments as their REST bodies — `kr.food_*` take `query` / `searchField` / `page` / `pageSize` / `since` / `includeRaw`, `fda.aesthetic_radar` takes `mode` / `aestheticPresets` / `daysBack` / `maxItems` / `onlySignals`, `sec.edgar` takes `mode` / `query` / `cikOrTicker`.

---

## 2. MCP — Apify Actors through the official Apify MCP server

For an agent that should pay per record instead of holding a monthly plan, expose the Actors as MCP tools. No key juggling beyond one `APIFY_TOKEN`, and each run is charged per record.

### 2.1 Hosted server (recommended)

Add this URL as a custom connector (Claude Desktop: Settings → Connectors → Add custom connector; also works on claude.ai) and sign in with Apify — OAuth, no token in the config:

```
https://mcp.apify.com?tools=inventorintp/korea-corporate-kyb-radar,inventorintp/korea-trade-hs-radar,inventorintp/korea-mfds-cosmetics-compliance-check
```

Cursor, with a Bearer token instead of OAuth:

```json
{
  "mcpServers": {
    "apify-korea": {
      "url": "https://mcp.apify.com?tools=inventorintp/korea-corporate-kyb-radar,inventorintp/korea-trade-hs-radar,inventorintp/korea-mfds-cosmetics-compliance-check",
      "headers": {
        "Authorization": "Bearer YOUR_APIFY_TOKEN"
      }
    }
  }
}
```

### 2.2 Local stdio server

```json
{
  "mcpServers": {
    "apify-korea": {
      "command": "npx",
      "args": [
        "-y",
        "@apify/actors-mcp-server",
        "--tools",
        "inventorintp/korea-corporate-kyb-radar,inventorintp/korea-trade-hs-radar,inventorintp/korea-mfds-cosmetics-compliance-check"
      ],
      "env": {
        "APIFY_TOKEN": "YOUR_APIFY_TOKEN"
      }
    }
  }
}
```

Node.js 22+ and `APIFY_TOKEN` from Apify Console → Settings → API tokens.

### 2.3 Tool names, and how results come back

Each selected Actor becomes a tool named `{user}--{actor}`, e.g. **`inventorintp--korea-corporate-kyb-radar`**. The server also loads the ⚡ run/storage tools, so a run's rows are read with `get-dataset-items`:

```json
{"tool": "call-actor",
 "arguments": {
   "actor": "inventorintp/korea-corporate-kyb-radar",
   "input": {"companies": ["삼성전자"], "mode": "company_profile"},
   "callOptions": {"maxTotalChargeUsd": 0.05}}}
```

`call-actor` returns the run status and dataset ID (it waits 30 s by default, up to 45). Then:

```json
{"tool": "get-dataset-items",
 "arguments": {"datasetId": "THE_DATASET_ID_FROM_THE_RUN", "limit": 10}}
```

Or skip `call-actor` and call the Actor tool directly with the same input object — the input schema is already attached to the tool, so the agent knows the fields.

### 2.4 Which Actor for which job

| Actor ID | Ask it | Input (minimum) | Price |
|---|---|---|---|
| `inventorintp/korea-mfds-cosmetics-compliance-check` | Korean MFDS annex screen for an INCI list | `{"inciText": "Water, Hydroquinone"}` or `{"products": [{"name": "...", "inci": "..."}]}` | $2.90 / 1,000 products checked |
| `inventorintp/korea-corporate-kyb-radar` | Korean company registration profile, affiliates, consolidated subsidiaries | `{"companies": ["삼성전자"], "mode": "company_profile"}` (`affiliates`, `consolidated_subsidiaries`, `full_kyb`) | $4.90 / 1,000 company records |
| `inventorintp/korea-trade-hs-radar` | Korean exports/imports by HS code and partner country | `{"hsCode": "330499", "countries": ["US", "JP"]}` | $3.90 / 1,000 trade records |
| `inventorintp/fda-aesthetic-device-maude-radar` | openFDA 510(k)/PMA, MAUDE and device recalls for aesthetic devices | `{"aestheticPresets": ["laser_devices"], "daysBack": 30}` | $4.90 / 1,000 device records |
| `inventorintp/sec-edgar-form-d-radar` | SEC Form D private placements, filings, XBRL | `{"query": "biotech", "sinceDate": "2026-12-01"}` | $5.00 / 1,000 rows |

Every Actor is also callable over plain REST (no MCP): see §3.4.

---

## 3. n8n

### 3.1 HTTP Request node — RapidAPI

| Field | Value |
|---|---|
| Method | `POST` |
| URL | `https://regulatory-data-api.p.rapidapi.com/v1/mfds/compliance-check` |
| Authentication | none; send headers below (or store them in a **Header Auth** credential) |
| Header | `x-rapidapi-key` = your RapidAPI key |
| Header | `x-rapidapi-host` = `regulatory-data-api.p.rapidapi.com` |
| Send Body | on, JSON |

```json
{"productName": "Brightening serum",
 "inciText": "Water, Glycerin, Hydroquinone, Phenoxyethanol, Limonene"}
```

Node JSON to paste into a workflow canvas (or copy from the workflow files):

```json
{
  "parameters": {
    "method": "POST",
    "url": "https://regulatory-data-api.p.rapidapi.com/v1/mfds/compliance-check",
    "sendHeaders": true,
    "headerParameters": {
      "parameters": [
        {"name": "x-rapidapi-key", "value": "YOUR_RAPIDAPI_KEY"},
        {"name": "x-rapidapi-host", "value": "regulatory-data-api.p.rapidapi.com"}
      ]
    },
    "sendBody": true,
    "specifyBody": "json",
    "jsonBody": "{\"productName\": \"Brightening serum\", \"inciText\": \"Water, Glycerin, Hydroquinone, Phenoxyethanol, Limonene\"}",
    "options": {}
  },
  "name": "MFDS compliance check",
  "type": "n8n-nodes-base.httpRequest",
  "typeVersion": 4.2,
  "position": [260, 300]
}
```

### 3.2 HTTP Request node — Render origin, direct key

Same node, `X-API-Key` header, URL `https://regulatory-data-api.onrender.com/v1/mfds/compliance-check`. Use this when you hold a direct key (and for the `/v1/kr/food/*` daily watches, which are the cheapest to poll).

### 3.3 Importable workflows

Import with **Workflows → ⋯ → Import from File**:

| File | What it does | Nodes |
|---|---|---|
| [`n8n/01-korea-food-recalls-daily-watch.json`](n8n/01-korea-food-recalls-daily-watch.json) | Every day at 08:00, pull MFDS recalls published since 8 days ago, shape them into one summary item (count + first 10 lines), and post it to Slack | Schedule → HTTP Request (RapidAPI) → Code → Slack *(disabled until you pick a channel)* |
| [`n8n/02-mfds-ingredient-screen.json`](n8n/02-mfds-ingredient-screen.json) | Screen a batch of products against the MFDS annexes and list every prohibited/restricted/allergen hit with its legal provision | Manual Trigger → HTTP Request (RapidAPI) → Code |
| [`n8n/03-apify-korea-kyb-radar.json`](n8n/03-apify-korea-kyb-radar.json) | Run the KYB Actor for a list of Korean companies and flatten the dataset rows | Manual Trigger → HTTP Request (Apify run-sync) → Code |

After importing, replace `YOUR_RAPIDAPI_KEY` / `YOUR_APIFY_TOKEN`, and on `01` enable the Slack node and pick a credential + channel.

### 3.4 Run an Apify Actor from one HTTP Request node

`run-sync-get-dataset-items` runs the Actor and returns its dataset rows in the same response — no polling:

| Field | Value |
|---|---|
| Method | `POST` |
| URL | `https://api.apify.com/v2/acts/inventorintp~korea-corporate-kyb-radar/run-sync-get-dataset-items` |
| Query | `token` = your Apify token (or `Authorization: Bearer` header) |
| Send Body | on, JSON: the Actor input, e.g. `{"companies": ["삼성전자"], "mode": "company_profile"}` |

The node output is the array of dataset items. Add `&clean=true` if you want only the fields the Actor declares.

---

## 4. Gotchas that cost people an afternoon

- **401 / 403** — `401` is a missing key, `403` a wrong one. An unconfigured deployment answers `503` instead of opening up; that is deliberate.
- **`sourceErrors` is not decoration.** Empty means every source answered and the input could be evaluated. Non-empty means the verdict is partial — route it to a human, don't treat it as "clean".
- **English-only ingredient lists miss part of Annex 1.** 635 of 1,077 prohibited entries carry an English name (304 a real INCI name). Send the Korean 전성분 too for a full screen; unmatched names are listed in `unmatched_ingredients`.
- **`pageSize` on `/v1/kr/food/*` is the portal's page size**, not a cap on returned rows: with `since`, the scan walks pages until the date and returns everything it found (`paging.returned` can exceed `pageSize`).
- **Basic plan is 100 calls/month.** Batch 1–200 products per compliance call and use `since` so one call covers a week of recalls.
- **RapidAPI does not meter MCP `tools/list`** — discovery is free and unauthenticated on the origin, so agents can look before they buy.

---

## 5. What was verified (2026-12-12, KST)

| Check | Result |
|---|---|
| `GET /healthz` on the Render origin | `200 {"status":"ok","version":"1.0.0","auth_required":true}` |
| `POST /mcp` `initialize` / `tools/list` without a key | `200`, six tools returned |
| `POST /mcp` `tools/call` without a key | `401` `unauthorized` (as designed) |
| `POST /mcp` `tools/call mfds.compliance_check` with `X-API-Key` | `200`, verdict `prohibited` for Hydroquinone |
| `POST /v1/kr/food/recalls` and `POST /mcp` with RapidAPI's `X-RapidAPI-Proxy-Secret` (the header the gateway adds) | `200` on both — the RapidAPI route authenticates at the origin |
| `POST /v1/mfds/compliance-check` with a 2-product batch | `200`, `verdict_counts {"prohibited":1,"no_restriction_found":1}` |
| `*.p.rapidapi.com` hosts (all three listings) | `401 Invalid API key` without a key — gateway live |
| Actor IDs, prices, charge events | read from the Apify API for the publisher account |

Not executed here, because each would bill a real run: `call-actor` / `run-sync-get-dataset-items` against the Actors. The URLs, Actor IDs and input schemas above come from the Actors' own `input_schema.json` and the Apify MCP server README, not from a test run.
