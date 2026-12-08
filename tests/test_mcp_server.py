import json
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

    def test_unified_cli_end_to_end_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            cli = [sys.executable, str(ROOT / "scripts" / "deepcloner_cli.py"), "--workspace", str(ws)]

            # 1. Create session
            r1 = subprocess.run(
                [*cli, "inspect-session", "--json", json.dumps({"action": "create", "target_url": "https://demo.example.com/"})],
                capture_output=True, text=True, check=True,
            )
            sid = json.loads(r1.stdout)["session"]["session_id"]

            # 2. Discover routes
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

            # 3. Analyze JS bundle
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

            # 4. Trace feature across graph
            r4 = subprocess.run(
                [*cli, "trace-feature", "--json", json.dumps({"session_id": sid, "feature_query": "postOrder"})],
                capture_output=True, text=True, check=True,
            )
            traced = json.loads(r4.stdout)
            self.assertEqual(traced["coverage"], "COMPLETE")
            self.assertGreater(traced["edgeCount"], 0)

            # 5. Snapshot create
            r5 = subprocess.run(
                [*cli, "compare-snapshots", "--json", json.dumps({"action": "create", "session_id": sid, "label": "v1"})],
                capture_output=True, text=True, check=True,
            )
            self.assertTrue(json.loads(r5.stdout)["snapshotId"].startswith("snap-"))

    def test_universal_installer_mcp_configs_and_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "universal_installer.py"),
                    "install",
                    "--platform",
                    "claude,codex,cursor,gemini",
                    "--project",
                    str(proj),
                    "--mcp",
                ],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("[MCP] claude: INSTALLED", proc.stdout)
            self.assertTrue((proj / ".mcp.json").is_file())
            self.assertTrue((proj / ".cursor" / "mcp.json").is_file())
            self.assertTrue((proj / ".gemini" / "settings.json").is_file())
            self.assertTrue((proj / ".codex" / "config.toml").is_file())

            doc = subprocess.run(
                [sys.executable, str(ROOT / "universal_installer.py"), "mcp-doctor", "--platform", "claude", "--project", str(proj)],
                capture_output=True, text=True, check=True,
            )
            parsed = json.loads(doc.stdout)
            self.assertEqual(parsed["status"], "PASS")
            self.assertTrue(parsed["clientConfigs"][0]["configured"])

    def test_generated_mcp_tools_markdown_contains_current_digest(self) -> None:
        md = render_mcp_tools_markdown()
        self.assertIn(catalog_digest_sha256(), md)
        for c in TOOL_CONTRACTS:
            self.assertIn(c.name, md)


if __name__ == "__main__":
    unittest.main()
