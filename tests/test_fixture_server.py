import functools
import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / 'scripts') not in sys.path:
    sys.path.insert(0, str(ROOT / 'scripts'))

import blueprint
import i18n_catalog
import import_evidence

FIXTURES = ROOT / 'tests' / 'fixtures'


class AdaptiveFixtureHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path.startswith('/adaptive'):
            ua = self.headers.get('User-Agent', '')
            variant = 'tablet' if 'iPad' in ua else 'mobile' if ('Mobile' in ua or 'Android' in ua) else 'desktop'
            html = (FIXTURES / 'index.html').read_text(encoding='utf-8')
            html = html.replace('data-variant="responsive"', f'data-variant="{variant}"')
            body = html.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()


class FixtureServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(AdaptiveFixtureHandler, directory=str(FIXTURES))
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _fetch(self, path, ua='Desktop-Test/1.0'):
        req = urllib.request.Request(self.base + path, headers={'User-Agent': ua})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode('utf-8')

    def test_fixture_pages_and_adaptive_variants(self):
        status, html = self._fetch('/index.html')
        self.assertEqual(status, 200)
        self.assertIn('data-theme="light"', html)
        self.assertIn('id="mobile-nav-toggle"', html)
        self.assertIn('id="tablet-nav-toggle"', html)
        self.assertIn('id="auth-dialog"', html)
        self.assertIn('id="load-dynamic"', html)
        self.assertIn('loading="lazy"', html)
        self.assertIn('hreflang="ar"', html)

        _, desktop = self._fetch('/adaptive', ua='Mozilla/5.0 (Windows NT 10.0)')
        _, tablet = self._fetch('/adaptive', ua='Mozilla/5.0 (iPad; CPU OS 17_0)')
        _, mobile = self._fetch('/adaptive', ua='Mozilla/5.0 (Linux; Android 14; Mobile)')
        self.assertIn('data-variant="desktop"', desktop)
        self.assertIn('data-variant="tablet"', tablet)
        self.assertIn('data-variant="mobile"', mobile)

    def test_multilingual_and_rtl_fixtures(self):
        status_rtl, rtl = self._fetch('/rtl.html')
        self.assertEqual(status_rtl, 200)
        self.assertIn('lang="ar"', rtl)
        self.assertIn('dir="rtl"', rtl)
        self.assertIn('data-theme="dark"', rtl)

        status_vi, vi = self._fetch('/vi.html')
        self.assertEqual(status_vi, 200)
        self.assertIn('lang="vi"', vi)
        self.assertIn('dir="ltr"', vi)

    def test_static_assets_served(self):
        status_css, css = self._fetch('/styles.css')
        status_js, js = self._fetch('/app.js')
        self.assertEqual(status_css, 200)
        self.assertEqual(status_js, 200)
        self.assertIn('data-theme="dark"', css)
        self.assertIn('showModal', js)

    def test_fixture_bundle_through_pipeline(self):
        bundle = {
            'format': 'deepcloner-evidence-bundle/v1',
            'records': [
                {
                    'schema': 'deepcloner-browser-evidence/v1',
                    'url': f'{self.base}/index.html?token=fixture-secret',
                    'stateLabel': 'Home',
                    'viewport': {'width': 1280, 'height': 800},
                    'i18n': {'htmlLang': 'en', 'dir': 'ltr'},
                    'observations': {
                        'nodes': [
                            {'tag': 'h1', 'text': 'Controlled Local QA Fixture'},
                            {'tag': 'button', 'role': 'button', 'text': 'Sign In'},
                        ]
                    },
                },
                {
                    'schema': 'deepcloner-browser-evidence/v1',
                    'url': f'{self.base}/rtl.html',
                    'stateLabel': 'RTL Arabic',
                    'viewport': {'width': 390, 'height': 844},
                    'i18n': {'htmlLang': 'ar', 'dir': 'rtl'},
                    'observations': {
                        'nodes': [
                            {'tag': 'h1', 'text': 'صفحة اختبار عربية'},
                        ]
                    },
                },
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / 'bundle.json'
            src.write_text(json.dumps(bundle), encoding='utf-8')
            summary = import_evidence.summarize(src)
            self.assertEqual(summary['captureCount'], 2)
            self.assertNotIn('fixture-secret', json.dumps(summary))

            bp = blueprint.generate(bundle['records'], 'abc123', include_labels=True)
            self.assertEqual(bp['metadata']['i18n']['observedLocales'], ['ar', 'en'])
            rtl_ev = [e for e in bp['metadata']['i18n']['localeEvidence'] if e['locale'] == 'ar']
            self.assertEqual(rtl_ev[0]['direction'], 'rtl')

            cat = i18n_catalog.create(bundle['records'], 'en', ['en', 'ar', 'vi'], reviewed_text=True)
            self.assertEqual(len(cat['entries']), 2)
            self.assertEqual(len(cat['warnings']), 1)
