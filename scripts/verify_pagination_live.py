"""Live verification of the kr-food paging fix on the Render deployment."""
import json
import os
import urllib.request

BASE = "https://regulatory-data-api.onrender.com"
KEY = os.environ["B2B_API_SECRET_KEY"]
OUT = "/workspace/work/b2b-market/_repo/rda/verification"


def call(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"X-API-Key": KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.status, json.loads(r.read().decode())


def health():
    req = urllib.request.Request(BASE + "/healthz", headers={"X-API-Key": KEY})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.status, json.loads(r.read().decode())


print("healthz", health())

for name, path in [("recalls", "/v1/kr/food/recalls"),
                   ("test-failures", "/v1/kr/food/test-failures"),
                   ("enforcement", "/v1/kr/food/enforcement")]:
    for body in ({"page": 1, "pageSize": 50}, {"page": 2, "pageSize": 50},
                 {"page": 2, "pageSize": 100}, {"page": 3, "pageSize": 50},
                 {"page": 99, "pageSize": 50}):
        status, doc = call(path, body)
        d = doc["data"]
        ids = [i.get("recall_id") or i.get("record_id") for i in d["items"]]
        print(f"{name:<14}{status} {body} -> {d['paging']} first={ids[0] if ids else None} "
              f"last={ids[-1] if ids else None} n={len(ids)}")
        fn = f"render-pagination-{name}-p{body['page']}-{body['pageSize']}.json"
        with open(os.path.join(OUT, fn), "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=1)

# page 1 vs page 2 overlap on recalls
_, p1 = call("/v1/kr/food/recalls", {"page": 1, "pageSize": 50})
_, p2 = call("/v1/kr/food/recalls", {"page": 2, "pageSize": 50})
a = {i["recall_id"] for i in p1["data"]["items"]}
b = {i["recall_id"] for i in p2["data"]["items"]}
print("recalls page1/page2 overlap:", len(a & b), "| p1:", len(a), "| p2:", len(b))

# since across pages
status, since_doc = call("/v1/kr/food/recalls", {"since": "2026-01-01", "pageSize": 50})
d = since_doc["data"]
print("recalls since=2026-01-01 pageSize=50 ->", d["paging"])
with open(os.path.join(OUT, "render-pagination-recalls-since.json"), "w", encoding="utf-8") as fh:
    json.dump(since_doc, fh, ensure_ascii=False, indent=1)

# MCP tool call with page 2
req = urllib.request.Request(BASE + "/mcp", data=json.dumps({
    "jsonrpc": "2.0", "id": 1, "method": "tools/call",
    "params": {"name": "kr.food_recalls", "arguments": {"page": 2, "pageSize": 2}}}).encode(),
    method="POST", headers={"X-API-Key": KEY, "Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=120) as r:
    mcp = json.loads(r.read().decode())
payload = json.loads(mcp["result"]["content"][0]["text"])
print("mcp kr_food_recalls page2/2 ->", payload["data"]["paging"],
      [i["recall_id"] for i in payload["data"]["items"]])
