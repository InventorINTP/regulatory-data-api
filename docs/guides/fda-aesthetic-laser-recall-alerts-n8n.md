# An FDA recall covered 1,525 units of a Korean aesthetic laser this year. Here's a 15-minute n8n alert for the next one

*By Yuna K. · 2026-12-11*

If you build software for clinics, med-spas, or device distributors, there is one question your users ask and almost nobody automates: "Has the FDA said anything about the machines we use?"

The data is public. openFDA publishes device recalls and adverse event reports (MAUDE) as a free JSON API. The problem is timing and noise. In this post I'll show you what that data looked like for aesthetic lasers in 2026, then build a daily alert in n8n in about 15 minutes.

## What the data shows for aesthetic lasers in 2026

I queried openFDA for FDA product code **GEX** ("Powered Laser Surgical Instrument"), which is the code most aesthetic lasers are cleared under. All numbers were retrieved on 2026-12-11.

**Recalls** (`device/recall` endpoint, database last updated 2026-12-05):

- 6 recall events for GEX devices were initiated in the 12 months to 2026-12-11.
- Lutronic Corporation, a Korean laser maker, initiated a recall of its CLARITY II Laser System on 2026-01-27, covering 1,525 units. The stated reason: "Reports of devices sparking/popping and potentially burning patients." Root cause: Device Design. Status: Open, Classified.
- That recall was posted to the FDA database on 2026-03-12 — 44 days after the firm initiated it.
- Lutronic initiated a second GEX recall on 2026-08-06 for its DermaV Laser System, also with root cause Device Design, citing a spark or loud noise at higher fluences at 1064 nm. It was posted on 2026-09-04.
- Not every recall is dramatic. A recall initiated on 2025-12-15 for the LEASEIR MHR XCELL was because "The console label for affected devices is missing the 'DANGER' symbol." Status: Completed.

**Adverse event reports** (`device/event` endpoint, MAUDE, database last updated 2026-11-25), GEX devices, received 2026-01-01 to 2026-12-11:

| Event type | Reports |
|---|---|
| Malfunction | 1,979 |
| Injury | 455 |
| Other | 12 |
| Death | 3 |
| No answer provided | 3 |

Two lessons for anyone building alerts on this:

1. **Recalls show up weeks after they start.** Polling daily is enough. Polling every minute buys you nothing.
2. **MAUDE is noisy.** 2,453 reports in under a year for one product code means you need filters (brand, manufacturer, event type) or your users will mute the alert by Friday. And a MAUDE report is not proof that a device caused the event. openFDA itself says: "Do not rely on openFDA to make decisions regarding medical care."

## Step 1: The free version, straight from openFDA

This Python script lists GEX recalls initiated in the last 365 days. It uses only the standard library and needs no key (openFDA allows keyless use at lower rate limits).

```python
import json, urllib.request, urllib.error, datetime as dt

today = dt.date.today()
since = (today - dt.timedelta(days=365)).strftime("%Y%m%d")
url = (
    "https://api.fda.gov/device/recall.json"
    f"?search=product_code:GEX+AND+event_date_initiated:[{since}+TO+{today:%Y%m%d}]"
    "&limit=100"
)

try:
    with urllib.request.urlopen(url) as r:
        data = json.load(r)
except urllib.error.HTTPError as e:
    if e.code == 404:  # openFDA returns 404 when nothing matches
        print("No recalls in range")
        raise SystemExit
    raise

print("total:", data["meta"]["results"]["total"])
for rec in data["results"]:
    print(rec["event_date_initiated"], rec.get("recalling_firm"), "|",
          rec.get("reason_for_recall", "")[:90])
```

Run on 2026-12-11, it printed `total: 6` and the six rows summarized above.

This works, but you'll quickly hit the real work: mapping "lasers, fillers, RF, HIFU, hair removal" to the right product codes, merging recalls with 510(k) clearances and MAUDE, and grouping MAUDE by brand so it's readable.

## Step 2: The one-call version

I packaged that work into the [Regulatory Data API](https://rapidapi.com/inventorintp/api/regulatory-data-api), which runs on Render and is also listed in the official MCP Registry as `io.github.InventorINTP/regulatory-data-api`. The FDA endpoint takes aesthetic presets instead of product codes:

```bash
curl -s https://regulatory-data-api.onrender.com/v1/fda/aesthetic-radar \
  -H "X-API-Key: $REG_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "device_recalls",
    "aestheticPresets": ["laser_devices", "hair_removal"],
    "daysBack": 30,
    "maxItems": 50
  }'
```

Available presets: `dermal_fillers`, `skin_boosters_injectors`, `laser_devices`, `rf_devices`, `hifu_ultrasound`, `body_contouring`, `hair_removal`, `general_plastic_surgery_all`. Other modes: `aesthetic_radar` (clearances, MAUDE and recalls merged), `maude_adverse_events`, `new_510k_clearances`. For MAUDE you can set `maudeOutput` to `"aggregated"` (one row per watch or brand) and `onlySignals` to `true` to drop rows whose signal is `NORMAL`.

Every response uses the same envelope, so your automation can branch on it without knowing each dataset's fields:

```json
{"ok": true, "tool": "...", "data": {...},
 "meta": {"request_id": "...", "elapsed_ms": 12.4, "units": 5,
          "units_label": "...", "version": "1.0.0"}}
```

Here is a real response from the live server, saved on 2026-12-11 in the public [Postman collection](https://www.postman.com/myyoon4-9511581/regulatory-data-api/collection/xujdvi9/regulatory-data-api). The request asked for a 180-day radar on dermal fillers:

```json
{"mode": "aesthetic_radar", "aestheticPresets": ["dermal_fillers"], "daysBack": 180, "maxItems": 3}
```

The response, trimmed to the fields discussed below (the full example is in the Postman collection):

```json
{
  "ok": true,
  "tool": "fda.aesthetic_radar",
  "data": {
    "summary": {
      "mode": "aesthetic_radar",
      "window": {"start": "2026-06-14", "end": "2026-12-11"},
      "watches": ["dermal_fillers"],
      "found": 1,
      "emitted": 1,
      "openfda_requests": 9,
      "days_covered": 180
    },
    "items": [{
      "record_type": "maude_summary",
      "risk_or_catalyst_signal": "NORMAL",
      "group_key": "dermal_fillers",
      "total_reports": 947,
      "deaths": 1,
      "injuries": 940,
      "malfunctions": 1,
      "serious_events": 941,
      "recent_window_start": "2026-09-13",
      "recent_window_end": "2026-12-11",
      "recent_serious_events": 295,
      "prior_window_start": "2026-06-15",
      "prior_window_end": "2026-09-12",
      "prior_serious_events": 646,
      "serious_trend_ratio": 0.46,
      "top_patient_problems": [
        {"term": "Inflammation", "count": 189},
        {"term": "Nodule", "count": 185},
        {"term": "Subcutaneous Nodule", "count": 181}
      ],
      "latest_report_date": "2026-10-30"
    }]
  },
  "meta": {"elapsed_ms": 2496.7, "units": 1, "units_label": "records",
           "tool": "fda.aesthetic_radar", "version": "1.0.0"}
}
```

This is the kind of reading your alert should do for you. 947 adverse event reports in 180 days sounds alarming on its own. But the response also splits the window in two: serious reports in the latest 90 days (295) were less than half of the 90 days before (646), which is the 0.46 trend ratio. One API call did 9 openFDA requests to get there. If you only want rows that need attention, send `"onlySignals": true` and rows marked `NORMAL`, like this one, are dropped.

## Step 3: Wire it into n8n (about 15 minutes)

1. **Schedule Trigger**: every day at 08:00.
2. **HTTP Request node**: Method POST, URL `https://regulatory-data-api.onrender.com/v1/fda/aesthetic-radar`. Add a header `X-API-Key` with your key (store it as an n8n credential, not inline). Body type JSON, same body as the curl above, with `daysBack` set to 1.
3. **IF node**: continue only when `{{$json.ok}}` is true and `{{$json.meta.units}}` is greater than 0.
4. **Slack or Gmail node**: post a short message with the count and a link to the FDA recall database entry.
5. **Optional**: append each run to Google Sheets so you have an audit trail for your compliance team.

If you'd rather not build it, [Regulatory Screen](https://yooniverse418.gumroad.com/l/regulatory-screen) ($19) ships two importable n8n workflows: one screens cosmetic ingredient lists against Korea's MFDS annexes, the other monitors FDA aesthetic-device records. It comes with an install manual, sample data and a verification script.

## Bonus: use it from an AI agent

The same six tools are exposed over MCP at `/mcp`. Discovery calls (`initialize`, `tools/list`) need no key, so an agent can see what's available before you hand it a key. Besides the FDA radar, the tools cover Korea MFDS cosmetic ingredient checks, SEC EDGAR Form D filings, and three new Korea food-safety feeds: recalls and sales suspensions, domestic test failures, and administrative actions (English field names, values kept in Korean). If you import Korean food, [Korea Food Radar](https://yooniverse418.gumroad.com/l/korea-food-radar) ($19) turns those feeds into a daily watch-list alert and a supplier screen in n8n.

## Pricing and links

- **API on RapidAPI**: [Regulatory Data API](https://rapidapi.com/inventorintp/api/regulatory-data-api) (paid plans at $19 and $79 per month)
- **Try every endpoint with saved live responses**: [Postman collection](https://www.postman.com/myyoon4-9511581/regulatory-data-api/collection/xujdvi9/regulatory-data-api)
- **n8n + Make templates**: [Regulatory Screen](https://yooniverse418.gumroad.com/l/regulatory-screen) ($19) and [Korea Food Radar](https://yooniverse418.gumroad.com/l/korea-food-radar) ($19)
- **Pay-per-result alternative on Apify**: [FDA Drug Supply & Recall Radar (openFDA)](https://apify.com/inventorintp/fda-drug-supply-recall-radar), $3.90 per 1,000 results
- **Source and docs**: [github.com/InventorINTP/regulatory-data-api](https://github.com/InventorINTP/regulatory-data-api)

## Sources

- openFDA device recalls: [api.fda.gov/device/recall.json](https://api.fda.gov/device/recall.json), queried 2026-12-11
- openFDA device adverse events (MAUDE): [api.fda.gov/device/event.json](https://api.fda.gov/device/event.json), queried 2026-12-11
- Regulatory Data API response sample: [public Postman collection](https://www.postman.com/myyoon4-9511581/regulatory-data-api/collection/xujdvi9/regulatory-data-api), example "200 OK — live sample: 180-day dermal filler radar", saved 2026-12-11
- Regulatory Data API OpenAPI spec: [regulatory-data-api.onrender.com/openapi.json](https://regulatory-data-api.onrender.com/openapi.json)

---

*openFDA counts move every day. The figures above were pulled on 2026-12-11; re-run the queries before you quote them.*
