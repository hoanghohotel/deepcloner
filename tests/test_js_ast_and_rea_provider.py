import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from deepcloner_core import DeepClonerStore  # noqa: E402
from deepcloner_core.handlers import ToolDispatcher  # noqa: E402
import equivalence_verifier  # noqa: E402
import js_ast_engine  # noqa: E402
import rea_provider  # noqa: E402

SCRATCH_REA_CMD = (
    Path.home()
    / ".gemini"
    / "antigravity"
    / "brain"
    / "4b5228ab-602a-445e-aa37-859d77646e5c"
    / "scratch"
    / "tools"
    / "node_modules"
    / ".bin"
    / ("rea.cmd" if os.name == "nt" else "rea")
)


class JsAstAndReaProviderTests(unittest.TestCase):
    def test_babel_ast_handles_minified_bundle_dynamic_imports_ts_jsx_vue_svelte_and_vlq_sourcemap(self) -> None:
        babel_ok, _ = js_ast_engine._babel_parser_available()
        self.assertTrue(babel_ok, "@babel/parser must be installed for P1 AST engine")

        # Minimal v3 source map mapping line 1 col 0 -> src/orig.ts line 11 col 0 symbol submitOrder (VLQ: A, A, U(+10), A, A(names[0]))
        src_map = json.dumps({
            "version": 3,
            "file": "bundle.min.js",
            "sources": ["src/orig.ts"],
            "names": ["submitOrder"],
            "mappings": "AAUAA",
        })
        res = js_ast_engine.analyze_javascript_bundle(
            files=[
                {
                    "path": "src/App.tsx",
                    "content": (
                        "// import { fake } from './ignored';\n"
                        "/* fetch('https://ignored.invalid/secret') */\n"
                        "import React, { useState } from 'react';\n"
                        "import { ProductCard } from './components/ProductCard';\n"
                        "const LazyCheckout = () => import('./Checkout');\n"
                        "export function App({ initialUser }: { initialUser: string }) {\n"
                        "  const [count, setCount] = useState(0);\n"
                        "  function handleAdd() { fetch('https://api.example.com/items?token=SECRET123', { method: 'POST' }); }\n"
                        "  return <button onClick={handleAdd}>{initialUser}{count}</button>;\n"
                        "}\n"
                    ),
                },
                {
                    "path": "src/components/ProductCard.tsx",
                    "content": "export const ProductCard = ({ title }: { title: string }) => <div>{title}</div>;\n",
                },
                {
                    "path": "src/components/CartDrawer.vue",
                    "content": "<template><button @click=\"checkout\">Buy</button></template>\n<script setup lang=\"ts\">\nimport { ref } from 'vue';\nfunction checkout() { return fetch('/api/cart', { method: 'POST' }); }\n</script>\n",
                },
                {
                    "path": "src/components/AlertBanner.svelte",
                    "content": "<script>export let msg = 'ok'; function dismiss() { return 1; }</script>\n<button on:click={dismiss}>{msg}</button>\n",
                },
                {
                    "path": "dist/bundle.min.js",
                    "content": "function a(){return fetch('/api/orders',{method:'POST'})}window.addEventListener('click',a);var __webpack_require__=function(x){return x};//# sourceMappingURL=bundle.min.js.map\n",
                },
                {
                    "path": "dist/bundle.min.js.map",
                    "content": src_map,
                },
            ]
        )
        self.assertFalse(res["executionExecuted"])
        self.assertEqual(res["parserEngine"], "babel_ast")
        self.assertTrue(res["astBacked"])
        self.assertEqual(res["coverage"]["status"], "COMPLETE")
        self.assertIn("react", res["summary"]["frameworks"])
        self.assertIn("vue", res["summary"]["frameworks"])
        self.assertIn("svelte", res["summary"]["frameworks"])

        # Dynamic import + AST call links + exact loc checks on App.tsx
        app_file = next(f for f in res["files"] if f["path"] == "src/App.tsx")
        self.assertTrue(app_file["astBacked"])
        specifiers = {i["specifier"]: i for i in app_file["imports"]}
        self.assertNotIn("./ignored", specifiers)
        self.assertEqual(specifiers["./Checkout"]["kind"], "dynamic_import")
        self.assertEqual(specifiers["./components/ProductCard"]["resolvedPath"], "src/components/ProductCard.tsx")
        self.assertTrue(any(cl["callee"] == "fetch" for cl in app_file["callLinks"]))
        app_fn = next(fn for fn in app_file["functions"] if fn["name"] == "App")
        self.assertGreater(app_fn["loc"]["startLine"], 0)
        self.assertNotIn("SECRET123", app_file["networkCalls"][0]["endpoint"])

        # Vue & Svelte directive extraction
        vue_file = next(f for f in res["files"] if f["path"] == "src/components/CartDrawer.vue")
        self.assertEqual(vue_file["events"][0]["kind"], "vue_template_directive")
        sv_file = next(f for f in res["files"] if f["path"] == "src/components/AlertBanner.svelte")
        self.assertEqual(sv_file["events"][0]["kind"], "svelte_template_directive")

        # Minified bundle + VLQ sourcemap original location mapping
        bundle_file = next(f for f in res["files"] if f["path"] == "dist/bundle.min.js")
        self.assertIn("webpack", bundle_file["bundleMarkers"])
        a_fn = next(fn for fn in bundle_file["functions"] if fn["name"] == "a")
        self.assertIn("originalMapping", a_fn)
        self.assertEqual(a_fn["originalMapping"]["source"], "src/orig.ts")
        self.assertEqual(a_fn["originalMapping"]["name"], "submitOrder")

    def test_lexical_fallback_labeled_explicitly_and_partial_limits_enforced(self) -> None:
        files = [{"path": f"src/m{i}.js", "content": f"export const x{i} = {i};"} for i in range(6)]
        res = js_ast_engine.analyze_javascript_bundle(files=files, max_files=3, use_fallback=True)
        self.assertEqual(res["parserEngine"], "python_lexical_fallback")
        self.assertFalse(res["astBacked"])
        self.assertEqual(res["coverage"]["status"], "PARTIAL")
        self.assertEqual(len(res["coverage"]["omittedFiles"]), 3)

    def test_rea_provider_explicit_fallback_without_binary(self) -> None:
        env = {"PATH": "", "DEEPCLONER_REA_CMD": ""}
        probe = rea_provider.probe_rea_capability(env=env)
        self.assertFalse(probe["available"])
        self.assertEqual(probe["status"], "NOT_AVAILABLE")
        res = rea_provider.enrich_javascript_with_rea(ROOT / "scripts", env=env)
        self.assertFalse(res["used"])
        self.assertTrue(res["fallback"])
        self.assertEqual(res["status"], "FALLBACK_NATIVE_ONLY")

    def test_rea_provider_real_installed_cli_integration(self) -> None:
        rea_bin = shutil.which("rea") or shutil.which("rea-agents") or (str(SCRATCH_REA_CMD) if SCRATCH_REA_CMD.is_file() else None)
        if not rea_bin:
            self.skipTest("Optional real rea-agents CLI not installed on this runner; fallback tested separately")

        env = {**os.environ, "DEEPCLONER_REA_CMD": rea_bin}
        probe = rea_provider.probe_rea_capability(env=env)
        self.assertTrue(probe["available"], probe)
        self.assertEqual(probe["status"], "AVAILABLE")
        self.assertIn("analyze_javascript_application", probe["operations"])

        with tempfile.TemporaryDirectory() as td:
            app_dir = Path(td) / "sample_app"
            ws_dir = Path(td) / "ws"
            app_dir.mkdir(parents=True)
            (app_dir / "package.json").write_text(json.dumps({"name": "rea-test-app", "version": "1.0.0", "main": "index.js"}), encoding="utf-8")
            (app_dir / "index.js").write_text("import { helper } from './helper.js'; export function run(){ return helper(1); }\n", encoding="utf-8")
            (app_dir / "helper.js").write_text("export function helper(n){ return n + 1; }\n", encoding="utf-8")

            res = rea_provider.enrich_javascript_with_rea(app_dir, env=env, semantic_analysis="structure-only")
            self.assertEqual(res["status"], "REA_LIVE_VERIFIED")
            self.assertTrue(res["used"])
            self.assertFalse(res["fallback"])
            self.assertEqual(res["providerStatus"], "PASS")
            norm = res["normalizedEvidence"]
            self.assertGreater(norm["counts"]["applicationNodes"], 0)

            store = DeepClonerStore(ws_dir)
            sid = store.create_session("https://rea-app.example.invalid/")["session_id"]
            ev_id = rea_provider.retain_rea_evidence(store, sid, res, target_ref=str(app_dir))
            self.assertIsNotNone(ev_id)
            found = store.search_evidence(sid, kind="rea_javascript_application")
            self.assertEqual(found["totalCount"], 1)
            traced = store.trace_graph(sid, "index.js")
            self.assertGreaterEqual(traced["edgeCount"], 0)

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


if __name__ == "__main__":
    unittest.main()
