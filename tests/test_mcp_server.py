import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from deepcloner_core.contracts import (  # noqa: E402
    HOT_TOOL_NAMES,
    TOOL_CONTRACTS,
    catalog_digest_sha256,
    render_mcp_tools_markdown,
)
import mcp_doctor  # noqa: E402


def _rpc(proc: subprocess.Popen[str], payload: dict) -> dict:
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    assert line, "MCP server closed stdout unexpectedly"
    return json.loads(line)


class McpServerAndCliTests(unittest.TestCase):
    def test_live_stdio_mcp_doctor_and_progressive_discovery(self) -> None:
        rep = mcp_doctor.run_stdio_doctor(profile="hot-cold")
        self.assertEqual(rep["status"], "PASS")
        self.assertTrue(rep["fullCatalogMatch"])
        self.assertTrue(rep["progressiveDiscoveryOk"])
        self.assertTrue(rep["liveRedactionOk"])
        self.assertTrue(rep["validationErrorContractOk"])
        self.assertEqual(rep["catalogDigestSha256"], catalog_digest_sha256())
        self.assertEqual(rep["liveExternalHostDiscovery"], "NOT_TESTED")
        self.assertGreaterEqual(len(TOOL_CONTRACTS), 14)
        self.assertIn("discover_tools", HOT_TOOL_NAMES)

    def test_mcp_protocol_compatibility_persistence_pagination_and_cancellation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            srv_cmd = [sys.executable, str(ROOT / "scripts" / "mcp_server.py"), "--stdio", "--workspace", str(ws), "--profile", "hot-cold"]

            # Process 1: test protocol negotiation, session create, pagination, and job create
            p1 = subprocess.Popen(srv_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            try:
                for ver in ("2024-11-05", "2025-03-26", "2025-06-18"):
                    init = _rpc(p1, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": ver}})
                    self.assertEqual(init["result"]["protocolVersion"], ver)
                fallback_init = _rpc(p1, {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "2099-01-01"}})
                self.assertEqual(fallback_init["result"]["protocolVersion"], "2025-03-26")

                # Discover and activate capture_browser
                disc = _rpc(p1, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "discover_tools", "arguments": {"query": "capture"}}})
                self.assertFalse(disc["result"]["isError"])

                # Create session + record 3 evidence entries + job create & progress
                s_res = _rpc(p1, {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "inspect_session", "arguments": {"action": "create", "target_url": "https://persist.example.com/"}}})
                sid = s_res["result"]["structuredContent"]["session"]["session_id"]

                for i in range(3):
                    cap = _rpc(p1, {
                        "jsonrpc": "2.0",
                        "id": 10 + i,
                        "method": "tools/call",
                        "params": {
                            "name": "capture_browser",
                            "arguments": {
                                "session_id": sid,
                                "capture_json": {
                                    "url": f"https://persist.example.com/p{i}",
                                    "route": f"/p{i}",
                                    "device": "desktop-chromium",
                                    "domHierarchy": {"totalElements": 1},
                                    "computedStyles": {"body": {"fontFamily": "sans-serif"}},
                                    "nodes": [{"id": f"node-{j}"} for j in range(15)],
                                },
                            },
                        },
                    })
                    self.assertFalse(cap["result"]["isError"])

                j_create = _rpc(p1, {"jsonrpc": "2.0", "id": 20, "method": "tools/call", "params": {"name": "inspect_session", "arguments": {"action": "job_create", "session_id": sid, "operation": "discover_routes"}}})
                jid = j_create["result"]["structuredContent"]["job"]["job_id"]
                _rpc(p1, {"jsonrpc": "2.0", "id": 21, "method": "tools/call", "params": {"name": "inspect_session", "arguments": {"action": "job_progress", "session_id": sid, "job_id": jid, "progress_pct": 40, "progress_message": "crawling"}}})
                _rpc(p1, {"jsonrpc": "2.0", "id": 22, "method": "tools/call", "params": {"name": "inspect_session", "arguments": {"action": "shutdown"}}}) if False else None
                _rpc(p1, {"jsonrpc": "2.0", "id": 23, "method": "shutdown", "params": {}})
            finally:
                if p1.stdin and not p1.stdin.closed:
                    p1.stdin.close()
                p1.wait(timeout=5)

            # Process 2: fresh server process verifies SQLite persistence, pagination, and cancellation
            p2 = subprocess.Popen(srv_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            try:
                _rpc(p2, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
                got = _rpc(p2, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "inspect_session", "arguments": {"action": "get", "session_id": sid}}})
                self.assertEqual(got["result"]["structuredContent"]["session"]["session_id"], sid)

                # Paginate search_evidence (limit=2, then offset=2)
                page1 = _rpc(p2, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_evidence", "arguments": {"session_id": sid, "offset": 0, "limit": 2}}})["result"]["structuredContent"]
                page2 = _rpc(p2, {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "search_evidence", "arguments": {"session_id": sid, "offset": 2, "limit": 2}}})["result"]["structuredContent"]
                self.assertEqual(page1["totalCount"], 3)
                self.assertEqual(len(page1["items"]), 2)
                self.assertEqual(page1["nextOffset"], 2)
                self.assertEqual(len(page2["items"]), 1)
                self.assertIsNone(page2["nextOffset"])

                # Cancel the persisted job & confirm progress rejects cleanly with CANCELLED
                cancelled = _rpc(p2, {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "inspect_session", "arguments": {"action": "job_cancel", "session_id": sid, "job_id": jid}}})["result"]["structuredContent"]
                self.assertEqual(cancelled["job"]["status"], "CANCELLED")
                after_cancel = _rpc(p2, {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "inspect_session", "arguments": {"action": "job_progress", "session_id": sid, "job_id": jid, "progress_pct": 80}}})
                self.assertTrue(after_cancel["result"]["isError"])
                self.assertEqual(after_cancel["result"]["structuredContent"]["tag"], "CANCELLED")
                _rpc(p2, {"jsonrpc": "2.0", "id": 7, "method": "shutdown", "params": {}})
            finally:
                if p2.stdin and not p2.stdin.closed:
                    p2.stdin.close()
                p2.wait(timeout=5)

    def test_unified_cli_end_to_end_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            cli = [sys.executable, str(ROOT / "scripts" / "deepcloner_cli.py"), "--workspace", str(ws)]

            r1 = subprocess.run(
                [*cli, "inspect-session", "--json", json.dumps({"action": "create", "target_url": "https://demo.example.com/"})],
                capture_output=True, text=True, check=True,
            )
            sid = json.loads(r1.stdout)["session"]["session_id"]

            r2 = subprocess.run(
                [
                    *cli,
                    "discover-routes",
                    "--json",
                    json.dumps({
                        "session_id": sid,
                        "base_url": "https://demo.example.com/",
                        "pages": [{"url": "https://demo.example.com/", "html": "<a href='/pricing'>Pricing</a>"}],
                    }),
                ],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("evidenceId", json.loads(r2.stdout))

            r3 = subprocess.run(
                [
                    *cli,
                    "analyze-javascript",
                    "--json",
                    json.dumps({
                        "session_id": sid,
                        "files": [
                            {
                                "path": "src/CheckoutButton.jsx",
                                "content": "import { postOrder } from './api'; export function CheckoutButton() { return <button onClick={postOrder}>Buy</button>; }",
                            },
                            {
                                "path": "src/api.js",
                                "content": "export async function postOrder() { return fetch('/api/orders', { method: 'POST' }); }",
                            },
                        ],
                    }),
                ],
                capture_output=True, text=True, check=True,
            )
            js_out = json.loads(r3.stdout)
            self.assertEqual(js_out["coverage"]["status"], "COMPLETE")

            r4 = subprocess.run(
                [*cli, "trace-feature", "--json", json.dumps({"session_id": sid, "feature_query": "postOrder"})],
                capture_output=True, text=True, check=True,
            )
            traced = json.loads(r4.stdout)
            self.assertEqual(traced["coverage"], "COMPLETE")
            self.assertGreater(traced["edgeCount"], 0)

            r5 = subprocess.run(
                [*cli, "compare-snapshots", "--json", json.dumps({"action": "create", "session_id": sid, "label": "v1"})],
                capture_output=True, text=True, check=True,
            )
            self.assertTrue(json.loads(r5.stdout)["snapshotId"].startswith("snap-"))

    def test_universal_installer_mcp_configs_and_real_codex_cli_registration(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "universal_installer.py"),
                    "install",
                    "--platform",
                    "codex,antigravity,claude,gemini",
                    "--project",
                    str(proj),
                    "--mcp",
                ],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("[MCP] claude: INSTALLED", proc.stdout)
            self.assertTrue((proj / ".agents" / "skills" / "deepcloner" / "SKILL.md").is_file())
            self.assertTrue((proj / ".agent" / "skills" / "deepcloner" / "SKILL.md").is_file())
            self.assertTrue((proj / ".claude" / "skills" / "deepcloner" / "SKILL.md").is_file())
            self.assertTrue((proj / ".gemini" / "skills" / "deepcloner" / "SKILL.md").is_file())
            self.assertTrue((proj / ".mcp.json").is_file())
            self.assertTrue((proj / ".gemini" / "settings.json").is_file())
            self.assertTrue((proj / ".codex" / "config.toml").is_file())

            doc = subprocess.run(
                [sys.executable, str(ROOT / "universal_installer.py"), "mcp-doctor", "--platform", "claude,codex,gemini", "--project", str(proj)],
                capture_output=True, text=True, check=True,
            )
            parsed = json.loads(doc.stdout)
            self.assertEqual(parsed["status"], "PASS")
            self.assertTrue(all(c["configured"] for c in parsed["clientConfigs"]))

            codex_exe = shutil.which("codex")
            if codex_exe:
                codex_home = proj / "isolated_codex_home"
                codex_home.mkdir()
                env = {**os.environ, "CODEX_HOME": str(codex_home)}
                subprocess.run(
                    [codex_exe, "mcp", "add", "deepcloner", "--", sys.executable, str(ROOT / "scripts" / "mcp_server.py"), "--stdio", "--workspace", str(proj), "--profile", "hot-cold"],
                    env=env, capture_output=True, text=True, check=True,
                )
                got = subprocess.run([codex_exe, "mcp", "get", "deepcloner", "--json"], env=env, capture_output=True, text=True, check=True)
                cfg = json.loads(got.stdout)
                self.assertEqual(cfg["name"], "deepcloner")
                self.assertTrue(cfg["enabled"])
                self.assertEqual(cfg["transport"]["type"], "stdio")

    def test_generated_mcp_tools_markdown_contains_current_digest(self) -> None:
        md = render_mcp_tools_markdown()
        self.assertIn(catalog_digest_sha256(), md)
        for c in TOOL_CONTRACTS:
            self.assertIn(c.name, md)


if __name__ == "__main__":
    unittest.main()
