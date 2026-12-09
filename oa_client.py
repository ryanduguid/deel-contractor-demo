"""Bundled examples and an experimental OpenAccountants JSON-RPC adapter.

Live authentication and response contracts remain unverified. Provider metadata
does not establish independent professional attestation.
"""

from __future__ import annotations

from contractor_check import RULES
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
import json
import os
import urllib.request
import urllib.error

from json_contract import reject_json_constant, unique_object

MCP_URL = os.environ.get("OA_MCP_URL", "https://www.openaccountants.com/api/mcp")
MCP_TOKEN = os.environ.get("OA_MCP_TOKEN")


def _decode(text: str | bytes):
    try:
        return json.loads(text, parse_float=Decimal, parse_constant=reject_json_constant,
                          object_pairs_hook=unique_object)
    except InvalidOperation as error:
        raise ValueError("invalid JSON decimal literal in OA response") from error


class OAClient:
    def __init__(self, token: str | None = MCP_TOKEN, url: str = MCP_URL):
        self.token, self.url, self._id = token, url, 0

    @property
    def live(self) -> bool:
        return bool(self.token)

    def start(self, intent: str, jurisdiction: str) -> dict:
        if not self.live:
            return deepcopy(_MOCK_START)
        return self._call("start", {"intent": intent, "jurisdiction": jurisdiction})

    def get_skill(self, slug: str) -> dict:
        if not self.live:
            result = deepcopy(_MOCK_SKILL.get(slug, _MOCK_SKILL["_DEFAULT"]))
            result["approval"] = {"status": "sample_fixture", "accountant": None}
        else:
            result = self._call("get_skill", {"slug": slug})
        if not isinstance(result, dict):
            raise ValueError("get_skill must return an object")
        return {**result, "provenance": "provider-reported" if self.live else "sample"}

    def _call(self, tool: str, arguments: dict) -> dict:
        self._id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": "tools/call",
                           "params": {"name": tool, "arguments": arguments}}).encode()
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"  # scheme TBD; swap if OA uses apikey
        req = urllib.request.Request(self.url, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = _decode(resp.read())
        except HTTPException as error:
            raise RuntimeError("OA MCP HTTP response was incomplete or invalid") from error
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"OA MCP HTTP {e.code}") from e
        if not isinstance(payload, dict):
            raise ValueError("OA MCP response must be an object")
        if payload.get("jsonrpc") != "2.0" or type(payload.get("id")) is not int or payload["id"] != self._id:
            raise ValueError("OA MCP response version or request ID does not match")
        if "error" in payload:
            raise RuntimeError("OA MCP returned an error")
        result = payload.get("result")
        if not isinstance(result, dict):
            raise ValueError("OA MCP result must be an object")
        if "isError" in result and not isinstance(result["isError"], bool):
            raise ValueError("OA MCP isError must be a Boolean")
        if result.get("isError"):
            raise RuntimeError("OA MCP tool returned an error")
        if "structuredContent" in result:
            if not isinstance(result["structuredContent"], dict):
                raise ValueError("OA MCP structuredContent must be an object")
            return result["structuredContent"]
        content = result.get("content")
        if not isinstance(content, list) or not content or not isinstance(content[0], dict):
            raise ValueError("OA MCP content must contain a text object")
        if content[0].get("type") != "text" or not isinstance(content[0].get("text"), str):
            raise ValueError("OA MCP content must contain a text string")
        return _decode(content[0]["text"])


def format_trust(meta: dict, *, live: bool) -> str:
    """Describe the source of the rules and any named approval the provider reports."""
    if not meta:
        return "no skill returned"
    if not live:
        return "unverified sample rules"
    tier = meta.get("tier")
    prefix = f"tier {tier}, " if type(tier) is int else ""
    approval = meta.get("approval")
    if isinstance(approval, dict) and approval.get("status") == "approved":
        accountant = approval.get("accountant")
        name = accountant.get("name") if isinstance(accountant, dict) else None
        if isinstance(name, str) and name.strip():
            return f"{prefix}provider reports skill approved by {name.strip()}"
    return f"{prefix}no named skill approval reported"


# Bundled illustrative rules have no professional attestation.

_MOCK_START = {"jurisdiction": "US", "skills_to_load": ["us-contractor-payments"],
               "next_action": "Load the illustrative payment screen, then inspect the supplied facts."}

_MOCK_SKILL = {
    "us-contractor-payments": {
        "slug": "us-contractor-payments",
        "name": "Illustrative contractor payment screen",
        "jurisdiction": "US", "tier": None, "verifier": None,
        "rules": RULES,
        "source": "https://www.openaccountants.com/skills/us-contractor-payments",
    },
    "_DEFAULT": {"slug": "us-contractor-payments", "name": "Contractor payments",
                 "jurisdiction": "US", "tier": None, "verifier": None, "rules": {},
                 "source": "https://www.openaccountants.com/skills"},
}
