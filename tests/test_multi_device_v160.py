import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import (  # noqa: E402
    adaptive_ui,
    cross_device_visual_qa,
    device_profiles,
    edition_boundaries,
    i18n_scaffold,
)


def _make_solid_png(path: Path, size: tuple[int, int], color: tuple[int, int, int], box: tuple[int, int, int, int] | None = None, box_color: tuple[int, int, int] = (255, 0, 0)) -> None:
    img = Image.new('RGB', size, color)
    if box is not None:
        draw = ImageDraw.Draw(img)
        draw.rectangle(list(box), fill=box_color)
    img.save(path)


class DeviceProfileManagerTests(unittest.TestCase):
    def test_all_eight_builtin_profiles_have_required_fields(self) -> None:
        expected = {
            'desktop-chromium',
            'desktop-firefox',
            'desktop-webkit',
            'iphone',
            'android-phone',
            'ipad-portrait',
            'ipad-landscape',
            'android-tablet',
        }
        self.assertEqual(set(device_profiles.BUILTIN_PROFILES.keys()), expected)
        profiles = device_profiles.list_profiles(locale='fr', theme='dark')
        self.assertEqual(len(profiles), 8)
        for p in profiles:
            self.assertIn('viewport', p)
            self.assertIn('screen', p)
            self.assertIn('browserEngine', p)
            self.assertIn('userAgent', p)
            self.assertIn('devicePixelRatio', p)
            self.assertIn('hasTouch', p)
            self.assertIn('orientation', p)
            self.assertEqual(p['locale'], 'fr')
            self.assertEqual(p['theme'], 'dark')
            self.assertEqual(p['captureSource'], 'emulated')

    def test_merge_physical_evidence_keeps_emulated_and_physical_distinct(self) -> None:
        physical = [
            {
                'profileId': 'iphone',
                'locale': 'ja',
                'theme': 'light',
                'captureSource': 'physical',
                'deviceModel': 'iPhone 15 Pro',
                'osVersion': 'iOS 18.1',
                'evidenceId': 'phys-iphone-01',
            }
        ]
        manifest = device_profiles.build_profile_manifest(
            ['desktop-chromium', 'iphone'],
            locale='ja',
            theme='light',
            physical_records=physical,
        )
        self.assertTrue(manifest['resizeDesktopIsNotMobile'])
        self.assertEqual(manifest['summary']['emulatedCount'], 2)
        self.assertEqual(manifest['summary']['physicalCount'], 1)
        self.assertTrue(manifest['summary']['hasPhysicalEvidence'])
        self.assertEqual([p['captureSource'] for p in manifest['emulatedProfiles']], ['emulated', 'emulated'])
        self.assertEqual([p['captureSource'] for p in manifest['physicalProfiles']], ['physical'])
        self.assertEqual(manifest['physicalProfiles'][0]['deviceModel'], 'iPhone 15 Pro')

    def test_rejects_invalid_profile_locale_theme_and_non_physical_merge(self) -> None:
        with self.assertRaises(ValueError):
            device_profiles.get_profile('unknown-device')
        with self.assertRaises(ValueError):
            device_profiles.get_profile('iphone', locale='bad_locale!')
        with self.assertRaises(ValueError):
            device_profiles.get_profile('iphone', theme='sepia')
        with self.assertRaises(ValueError):
            device_profiles.normalize_physical_evidence_record({
                'profileId': 'iphone',
                'captureSource': 'emulated',
            })

    def test_cli_generates_profile_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            phys_file = td_path / 'physical.json'
            phys_file.write_text(json.dumps([
                {'profileId': 'android-phone', 'captureSource': 'physical', 'deviceModel': 'Pixel 8'}
            ]), encoding='utf-8')
            out_file = td_path / 'profiles.json'
            rc = device_profiles.main([
                '--profiles', 'desktop-chromium,android-phone',
                '--locale', 'de',
                '--theme', 'dark',
                '--physical-evidence', str(phys_file),
                '--out', str(out_file),
            ])
            self.assertEqual(rc, 0)
            data = json.loads(out_file.read_text(encoding='utf-8'))
            self.assertEqual(data['summary']['emulatedCount'], 2)
            self.assertEqual(data['summary']['physicalCount'], 1)


class AdaptiveUIDetectionTests(unittest.TestCase):
    def _base_snap(self, device: str, **overrides) -> dict:
        snap = {
            'device': device,
            'locale': 'en',
            'theme': 'light',
            'route': '/dashboard',
            'interactionState': 'default',
            'captureSource': 'emulated',
            'url': 'https://example.com/dashboard',
            'domCount': 240,
            'landmarkCount': 4,
            'navigationItems': ['Home', 'Projects', 'Settings'],
            'componentHierarchy': ['AppShell', 'Header', 'MainGrid', 'Footer'],
            'availableFeatures': ['search', 'filters', 'export'],
            'cssBreakpoints': [768, 1024, 1280],
        }
        snap.update(overrides)
        return snap

    def test_detects_responsive_web_design(self) -> None:
        snaps = [
            adaptive_ui.normalize_snapshot(self._base_snap('desktop-chromium'), 0),
            adaptive_ui.normalize_snapshot(self._base_snap('iphone'), 1),
        ]
        res = adaptive_ui.detect_layout_strategy(snaps)
        self.assertEqual(res['primaryStrategy'], 'RESPONSIVE_WEB_DESIGN')
        self.assertTrue(res['resizeDesktopIsNotMobile'])

    def test_detects_adaptive_design(self) -> None:
        snaps = [
            adaptive_ui.normalize_snapshot(self._base_snap('desktop-chromium', cssBreakpoints=[]), 0),
            adaptive_ui.normalize_snapshot(self._base_snap(
                'iphone',
                cssBreakpoints=[],
                navigationItems=['BottomTabBar'],
                componentHierarchy=['MobileShell', 'BottomNav', 'CompactCardList'],
                availableFeatures=['quickCapture'],
            ), 1),
        ]
        res = adaptive_ui.detect_layout_strategy(snaps)
        self.assertEqual(res['primaryStrategy'], 'ADAPTIVE_DESIGN')

    def test_detects_dynamic_serving(self) -> None:
        snaps = [
            adaptive_ui.normalize_snapshot(self._base_snap('desktop-chromium', cssBreakpoints=[], varyUserAgent=True), 0),
            adaptive_ui.normalize_snapshot(self._base_snap('iphone', cssBreakpoints=[], serverHtmlDiffers=True), 1),
        ]
        res = adaptive_ui.detect_layout_strategy(snaps)
        self.assertEqual(res['primaryStrategy'], 'DYNAMIC_SERVING')

    def test_detects_mobile_urls(self) -> None:
        snaps = [
            adaptive_ui.normalize_snapshot(self._base_snap('desktop-chromium', cssBreakpoints=[], url='https://www.example.com/dashboard'), 0),
            adaptive_ui.normalize_snapshot(self._base_snap('iphone', cssBreakpoints=[], url='https://m.example.com/dashboard'), 1),
        ]
        res = adaptive_ui.detect_layout_strategy(snaps)
        self.assertEqual(res['primaryStrategy'], 'MOBILE_URLS')

    def test_detects_device_specific_spa(self) -> None:
        snaps = [
            adaptive_ui.normalize_snapshot(self._base_snap('desktop-chromium', cssBreakpoints=[]), 0),
            adaptive_ui.normalize_snapshot(self._base_snap('iphone', cssBreakpoints=[], clientDeviceSwitch=True), 1),
        ]
        res = adaptive_ui.detect_layout_strategy(snaps)
        self.assertEqual(res['primaryStrategy'], 'DEVICE_SPECIFIC_SPA')

    def test_detects_hybrid(self) -> None:
        snaps = [
            adaptive_ui.normalize_snapshot(self._base_snap('desktop-chromium', url='https://www.example.com/home'), 0),
            adaptive_ui.normalize_snapshot(self._base_snap('iphone', url='https://m.example.com/home'), 1),
        ]
        res = adaptive_ui.detect_layout_strategy(snaps)
        self.assertEqual(res['primaryStrategy'], 'HYBRID')
        self.assertIn('MOBILE_URLS', res['detectedSignals'])
        self.assertIn('RESPONSIVE_WEB_DESIGN', res['detectedSignals'])

    def test_detects_unknown_when_evidence_insufficient(self) -> None:
        single = [adaptive_ui.normalize_snapshot(self._base_snap('desktop-chromium'), 0)]
        self.assertEqual(adaptive_ui.detect_layout_strategy(single)['primaryStrategy'], 'UNKNOWN')

        same_class = [
            adaptive_ui.normalize_snapshot(self._base_snap('desktop-chromium'), 0),
            adaptive_ui.normalize_snapshot(self._base_snap('desktop-firefox'), 1),
        ]
        self.assertEqual(adaptive_ui.detect_layout_strategy(same_class)['primaryStrategy'], 'UNKNOWN')

        no_struct = [
            adaptive_ui.normalize_snapshot({
                'device': 'desktop-chromium', 'domCount': 0,
                'navigationItems': [], 'componentHierarchy': [], 'availableFeatures': [],
            }, 0),
            adaptive_ui.normalize_snapshot({
                'device': 'iphone', 'domCount': 0,
                'navigationItems': [], 'componentHierarchy': [], 'availableFeatures': [],
            }, 1),
        ]
        self.assertEqual(adaptive_ui.detect_layout_strategy(no_struct)['primaryStrategy'], 'UNKNOWN')

    def test_generates_all_seven_artifacts_with_context_links_and_emulated_vs_physical(self) -> None:
        raw_snaps = [
            self._base_snap('desktop-chromium', captureSource='emulated', interactionState='default'),
            self._base_snap('iphone', captureSource='physical', interactionState='menu-open', layoutIssues=['header-overlap']),
            self._base_snap('ipad-portrait', captureSource='emulated', locale='fr', theme='dark'),
        ]
        expected_files = {
            'device-profiles.json',
            'device-feature-matrix.json',
            'route-variants.json',
            'layout-strategy.json',
            'responsive-breakpoints.json',
            'interaction-states.json',
            'cross-device-quality.json',
        }
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / 'artifacts'
            written = adaptive_ui.generate_multi_device_artifacts(raw_snaps, out_dir)
            self.assertEqual(set(written.keys()), expected_files)
            for name in expected_files:
                self.assertTrue((out_dir / name).is_file(), f'Missing {name}')

            quality = json.loads((out_dir / 'cross-device-quality.json').read_text(encoding='utf-8'))
            self.assertEqual(quality['emulatedSnapshotCount'], 2)
            self.assertEqual(quality['physicalSnapshotCount'], 1)
            self.assertEqual(quality['issueCount'], 1)

            matrix = json.loads((out_dir / 'device-feature-matrix.json').read_text(encoding='utf-8'))
            for row in matrix['matrix']:
                for key in ('device', 'browser', 'locale', 'theme', 'route', 'interactionState', 'captureSource'):
                    self.assertIn(key, row)

            # CLI test
            snaps_file = Path(td) / 'snaps.json'
            snaps_file.write_text(json.dumps({'snapshots': raw_snaps}), encoding='utf-8')
            cli_out = Path(td) / 'cli_out'
            rc = adaptive_ui.main([str(snaps_file), '--out', str(cli_out)])
            self.assertEqual(rc, 0)
            self.assertTrue((cli_out / 'layout-strategy.json').is_file())


class CrossDeviceVisualQATests(unittest.TestCase):
    def _ctx(self, **overrides) -> dict:
        ctx = {
            'browserProfile': 'iphone',
            'viewport': {'width': 100, 'height': 100},
            'locale': 'fr',
            'theme': 'light',
            'interactionState': 'default',
        }
        ctx.update(overrides)
        return ctx

    def test_matching_context_passes_and_masks_dynamic_regions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            ref_img = td_path / 'ref.png'
            impl_img = td_path / 'impl.png'
            out_dir = td_path / 'qa'
            # Difference only inside (10, 10, 30, 30)
            _make_solid_png(ref_img, (100, 100), (255, 255, 255), box=(10, 10, 29, 29), box_color=(0, 0, 255))
            _make_solid_png(impl_img, (100, 100), (255, 255, 255), box=(10, 10, 29, 29), box_color=(255, 0, 0))

            # Without masking -> FAIL
            fail_res = cross_device_visual_qa.compare_screenshots(
                ref_img, impl_img, self._ctx(), self._ctx(),
                out_dir=out_dir, max_diff_ratio=0.01, max_mean_diff=1.0,
            )
            self.assertEqual(fail_res['status'], 'FAIL')
            self.assertFalse(fail_res['passed'])
            self.assertTrue(fail_res['functionalE2ERequired'])
            self.assertTrue(fail_res['visualPassIsNotFunctionalPass'])
            self.assertTrue((out_dir / 'diff.png').is_file())

            # With normalized ignoreRegions covering that dynamic box -> PASS
            pass_res = cross_device_visual_qa.compare_screenshots(
                ref_img, impl_img, self._ctx(), self._ctx(),
                out_dir=out_dir,
                max_diff_ratio=0.0,
                max_mean_diff=0.0,
                ignore_regions=[{'x': 0.1, 'y': 0.1, 'width': 0.2, 'height': 0.2, 'normalized': True}],
            )
            self.assertEqual(pass_res['status'], 'PASS')
            self.assertTrue(pass_res['passed'])
            self.assertEqual(pass_res['changedPixels'], 0)
            self.assertTrue(pass_res['functionalE2ERequired'])
            self.assertTrue(pass_res['visualPassIsNotFunctionalPass'])

    def test_rejects_mismatched_context_fields(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            ref_img = td_path / 'ref.png'
            impl_img = td_path / 'impl.png'
            _make_solid_png(ref_img, (60, 60), (200, 200, 200))
            _make_solid_png(impl_img, (60, 60), (200, 200, 200))

            for field, bad_val in [
                ('browserProfile', 'android-phone'),
                ('viewport', {'width': 120, 'height': 100}),
                ('locale', 'ja'),
                ('theme', 'dark'),
                ('interactionState', 'modal-open'),
            ]:
                res = cross_device_visual_qa.compare_screenshots(
                    ref_img, impl_img, self._ctx(), self._ctx(**{field: bad_val})
                )
                self.assertEqual(res['status'], 'CONTEXT_MISMATCH')
                self.assertFalse(res['passed'])
                self.assertEqual(res['mismatches'][0]['field'], field)
                self.assertTrue(res['functionalE2ERequired'])
                self.assertTrue(res['visualPassIsNotFunctionalPass'])


class I18nScaffoldAndEditionTests(unittest.TestCase):
    def test_configurable_non_en_vi_zh_locales_rtl_and_expansion(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / 'app'
            res = i18n_scaffold.scaffold_i18n(
                out_dir,
                source_locale='fr',
                default_locale='fr',
                target_locales=['ja', 'ar'],
                seed_messages={
                    'nav.home': 'Accueil',
                    'items.count.one': '{count} élément',
                    'items.count.other': '{count} éléments',
                    'validation.required': '{field} est requis',
                },
                existing_translations={
                    'ja': {'nav.home': 'ホーム'},
                    'ar': {'nav.home': 'الصفحة الرئيسية الطويلة جداً للتجربة'},
                },
                max_expansion_ratio=1.4,
            )
            self.assertEqual(res['sourceLocale'], 'fr')
            self.assertEqual(res['defaultLocale'], 'fr')
            self.assertEqual(res['targetLocales'], ['fr', 'ja', 'ar'])
            self.assertEqual(res['rtlLocales'], ['ar'])
            self.assertGreaterEqual(res['expansionWarnings'], 1)

            cfg = json.loads((out_dir / 'src' / 'i18n' / 'config.json').read_text(encoding='utf-8'))
            self.assertEqual(cfg['localeDirections'], {'fr': 'ltr', 'ja': 'ltr', 'ar': 'rtl'})
            self.assertFalse(cfg['hardcodedLanguages'])

            # Verify no EN/VI/ZH files were forced
            locale_files = sorted(p.name for p in (out_dir / 'src' / 'locales').glob('*.json'))
            self.assertEqual(locale_files, ['ar.json', 'fr.json', 'ja.json'])

            runtime_text = (out_dir / 'src' / 'i18n' / 'runtime.mjs').read_text(encoding='utf-8')
            for expected_symbol in (
                'Intl.PluralRules',
                'Intl.DateTimeFormat',
                'Intl.NumberFormat',
                'setLocale',
                'buildHreflangLinks',
                'formatValidationMessage',
                'getDirection',
            ):
                self.assertIn(expected_symbol, runtime_text)

            node = shutil.which('node')
            if node:
                proc = subprocess.run(
                    [node, '--check', str(out_dir / 'src' / 'i18n' / 'runtime.mjs')],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)

            # Verify hreflang builder in Python helper
            links = i18n_scaffold.build_hreflang_links('https://example.com', '/pricing', ['fr', 'ja', 'ar'], 'fr')
            self.assertEqual(len(links), 4)
            self.assertEqual(links[-1]['hreflang'], 'x-default')

    def test_edition_boundaries_are_free_first_without_restrictions(self) -> None:
        boundaries = edition_boundaries.get_edition_boundaries()
        policy = boundaries['policy']
        self.assertTrue(policy['freeFirst'])
        self.assertTrue(policy['noPaymentSystems'])
        self.assertTrue(policy['noSubscriptions'])
        self.assertTrue(policy['noCloudStorage'])
        self.assertTrue(policy['noLicenseRestrictions'])

        self.assertTrue(edition_boundaries.is_module_in_free('scripts/device_profiles.py'))
        self.assertTrue(edition_boundaries.is_module_in_free('scripts/adaptive_ui.py'))
        self.assertTrue(edition_boundaries.is_module_in_free('scripts/cross_device_visual_qa.py'))
        self.assertTrue(edition_boundaries.is_module_in_free('scripts/i18n_scaffold.py'))

        free_caps = edition_boundaries.get_tier_capabilities('free')
        team_caps = edition_boundaries.get_tier_capabilities('team')
        self.assertTrue(set(free_caps).issubset(set(team_caps)))
        self.assertEqual(edition_boundaries.main(['--tier', 'free']), 0)


if __name__ == '__main__':
    unittest.main()
