import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import equivalence_verifier  # noqa: E402
import js_ast_engine  # noqa: E402
import rea_provider  # noqa: E402


class JsAstAndReaProviderTests(unittest.TestCase):
    def test_js_ast_extracts_graph_events_apis_and_ignores_comments(self) -> None:
        res = js_ast_engine.analyze_javascript_bundle(
            files=[
                {
                    "path": "src/App.tsx",
                    "content": (
                        "// import { fake } from './ignored';\n"
                        "/* fetch('https://ignored.invalid/secret') */\n"
                        "import React, { useState, useEffect } from 'react';\n"
                        "import { ProductCard } from './components/ProductCard';\n"
                        "export function App({ initialUser }) {\n"
                        "  const [count, setCount] = useState(0);\n"
                        "  useEffect(() => { fetch('https://api.example.com/items?token=SECRET123'); }, []);\n"
                        "  return <button onClick={handleAdd}>Add</button>;\n"
                        "}\n"
                    ),
                },
                {
                    "path": "src/components/ProductCard.tsx",
                    "content": "export const ProductCard = ({ title, price }) => <div>{title}</div>;\n",
                },
                {
                    "path": "src/App.tsx.map",
                    "content": json.dumps({"version": 3, "file": "App.js", "sources": ["src/App.tsx"], "names": ["App", "useState"]}),
                },
            ]
        )
        self.assertFalse(res["executionExecuted"])
        self.assertEqual(res["coverage"]["status"], "COMPLETE")
        self.assertIn("react", res["summary"]["frameworks"])
        self.assertGreaterEqual(res["summary"]["componentCount"], 2)
        self.assertEqual(res["sourceMaps"][0]["valid"], True)

        app_file = next(f for f in res["files"] if f["path"] == "src/App.tsx")
        specifiers = [i["specifier"] for i in app_file["imports"]]
        self.assertNotIn("./ignored", specifiers)
        resolved = next(i for i in app_file["imports"] if i["specifier"] == "./components/ProductCard")
        self.assertEqual(resolved["status"], "resolved")
        self.assertEqual(resolved["resolvedPath"], "src/components/ProductCard.tsx")
        self.assertEqual(app_file["events"][0]["event"], "onClick")
        self.assertNotIn("SECRET123", app_file["networkCalls"][0]["endpoint"])

    def test_js_ast_reports_partial_coverage_on_resource_limits(self) -> None:
        files = [{"path": f"src/m{i}.js", "content": f"export const x{i} = {i};"} for i in range(6)]
        res = js_ast_engine.analyze_javascript_bundle(files=files, max_files=3)
        self.assertEqual(res["coverage"]["status"], "PARTIAL")
        self.assertEqual(res["coverage"]["analyzedFileCount"], 3)
        self.assertEqual(len(res["coverage"]["omittedFiles"]), 3)

    def test_rea_provider_graceful_fallback_without_binary(self) -> None:
        env = {"PATH": "", "DEEPCLONER_REA_CMD": ""}
        probe = rea_provider.probe_rea_capability(env=env)
        self.assertFalse(probe["available"])
        self.assertEqual(probe["status"], "NOT_AVAILABLE")
        res = rea_provider.enrich_javascript_with_rea(ROOT / "scripts", env=env)
        self.assertFalse(res["used"])
        self.assertTrue(res["fallback"])

    def test_functional_equivalence_verifier(self) -> None:
        orig = {
            "routes": ["/", "/checkout"],
            "interactions": [{"kind": "click", "target": "#pay"}],
            "lang": "en",
            "domNodes": [{"tag": "img", "alt": "Logo"}, {"tag": "button", "text": "Pay"}],
        }
        good_recon = {
            "routes": ["/", "/checkout"],
            "interactions": [{"kind": "click", "target": "#pay"}],
            "lang": "en",
            "domNodes": [{"tag": "img", "alt": "Logo"}, {"tag": "button", "text": "Pay"}],
        }
        self.assertEqual(equivalence_verifier.verify_functional_equivalence(orig, good_recon)["status"], "PASS")

        leaky_recon = {
            "routes": ["/"],
            "interactions": [],
            "domNodes": [{"tag": "img"}],
            "note": "user@private.example",
        }
        bad = equivalence_verifier.verify_functional_equivalence(orig, leaky_recon)
        self.assertEqual(bad["status"], "FAIL")
        self.assertIn("/checkout", bad["routeParity"]["missingRoutes"])
        self.assertTrue(bad["securityAudit"]["unredactedSecretDetected"])


if __name__ == "__main__":
    unittest.main()
