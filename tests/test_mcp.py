"""MCP transport: handshake, tool discovery, tool calls, errors and SSE sessions."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from tests.conftest import TOOL_NAMES


def _rpc(client: TestClient, method: str, params: dict | None = None, msg_id=1):
    body = {"jsonrpc": "2.0", "id": msg_id, "method": method}
    if params is not None:
        body["params"] = params
    return client.post("/mcp", json=body)


def test_initialize_negotiates_protocol(client: TestClient):
    r = _rpc(client, "initialize", {"protocolVersion": "2025-06-18",
                                    "capabilities": {}, "clientInfo": {"name": "pytest"}})
    assert r.status_code == 200
    result = r.json()["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["capabilities"]["tools"]["listChanged"] is False
    assert result["serverInfo"]["name"] == "regulatory-data-api"


def test_initialize_with_unknown_version_falls_back(client: TestClient):
    r = _rpc(client, "initialize", {"protocolVersion": "1999-01-01"})
    assert r.json()["result"]["protocolVersion"] == "2025-06-18"


def test_tools_list_exposes_every_schema(client: TestClient):
    tools = _rpc(client, "tools/list").json()["result"]["tools"]
    assert {t["name"] for t in tools} == TOOL_NAMES
    mfds = next(t for t in tools if t["name"] == "mfds.compliance_check")
    assert mfds["inputSchema"]["properties"]["products"]["type"] == "array"
    assert mfds["title"]


def test_tools_call_runs_the_mfds_tool(client: TestClient):
    r = _rpc(client, "tools/call", {"name": "mfds.compliance_check",
                                    "arguments": {"inciText": "Water, Phenoxyethanol"}})
    result = r.json()["result"]
    assert result["isError"] is False
    payload = json.loads(result["content"][0]["text"])
    row = payload["data"]["results"][0]
    assert row["restricted_ingredients"][0]["limit"] == "1.0%"
    assert result["structuredContent"]["units"] == 1


def test_tools_call_unknown_tool_is_invalid_params(client: TestClient):
    r = _rpc(client, "tools/call", {"name": "nope.nothing", "arguments": {}})
    assert r.json()["error"]["code"] == -32602


def test_tools_call_with_bad_arguments_is_invalid_params(client: TestClient):
    r = _rpc(client, "tools/call", {"name": "mfds.compliance_check",
                                    "arguments": {"products": "not-a-list"}})
    assert r.json()["error"]["code"] == -32602
    assert "products" in r.json()["error"]["message"]


def test_tool_execution_error_is_returned_as_iserror(client: TestClient):
    r = _rpc(client, "tools/call", {"name": "fda.aesthetic_radar",
                                    "arguments": {"aestheticPresets": ["nope"]}})
    result = r.json()["result"]
    assert result["isError"] is True
    assert "invalid_input" in result["content"][0]["text"]


def test_unknown_method(client: TestClient):
    r = _rpc(client, "does/not/exist")
    assert r.json()["error"]["code"] == -32601


def test_missing_method_is_invalid_request(client: TestClient):
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 3})
    assert r.json()["error"]["code"] == -32600


def test_notification_gets_202_and_no_body(client: TestClient):
    r = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert r.status_code == 202
    assert r.content == b""


def test_ping(client: TestClient):
    assert _rpc(client, "ping").json()["result"] == {}


def test_batch_is_answered_in_order(client: TestClient):
    r = client.post("/mcp", json=[
        {"jsonrpc": "2.0", "id": 1, "method": "ping"},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ])
    answers = r.json()
    assert [a["id"] for a in answers] == [1, 2]


def test_parse_error(client: TestClient):
    r = client.post("/mcp", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == -32700


def test_mcp_discovery_is_open_but_tool_calls_need_a_key(anon_client: TestClient):
    # Directories (Glama, Smithery) and MCP clients read the handshake and the tool
    # catalogue before they hold a key; the catalogue is public at `/` too.
    r = anon_client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert r.status_code == 200
    r = anon_client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert r.status_code == 200
    assert len(r.json()["result"]["tools"]) == len(TOOL_NAMES)
    r = anon_client.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "initialize",
                                        "params": {"protocolVersion": "2025-06-18",
                                                   "capabilities": {}, "clientInfo": {"name": "anon"}}})
    assert r.status_code == 200

    call = {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "mfds.compliance_check",
                       "arguments": {"inciText": "Water, Phenoxyethanol"}}}
    assert anon_client.post("/mcp", json=call).status_code == 401
    assert anon_client.get("/mcp").status_code == 401


def test_sse_session_endpoint_and_message_round_trip(client: TestClient):
    with client.stream("GET", "/mcp") as stream:
        assert stream.headers["content-type"].startswith("text/event-stream")
        lines = stream.iter_lines()
        assert next(lines) == "event: endpoint"
        endpoint = next(lines).removeprefix("data: ")
        session_id = endpoint.split("session_id=")[1]
        assert session_id

    # the stream is closed now, but the message endpoint still validates the session id
    r = client.post(f"/mcp/messages?session_id={session_id}",
                    json={"jsonrpc": "2.0", "id": 9, "method": "ping"})
    assert r.status_code in (202, 400)


def test_unknown_session_is_rejected(client: TestClient):
    r = client.post("/mcp/messages?session_id=deadbeef",
                    json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == -32600
