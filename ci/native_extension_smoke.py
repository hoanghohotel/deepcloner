#!/usr/bin/env python3
"""Chromium unpacked extension smoke test using real extension API (no mocked storage).
Does not grant activeTab or claim capture from a real website.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
# Test-only public key, not a private key or a distribution signing credential.
KEY = 'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAu5g82X9+aoQ2ih5wj+0DH8/rI+o6ekeTGvVtfTFd1I+vZFAdbO/1T1toc0bIT63MpBsj8BgUXTeq2T6ZGtGqB14EFhKaaaXETA1vw7N3YefTaoWOZAR1Rb2IlHXp35iDw+RM3TLIDFrUKa4RNLNMKfqAxbHCzY4YVI/exwdE3gaO6D6jQX80F4lIS/WpByzW1a3cadPgTOlGKgnJN1WrM2BEQjOxHMcpPlz4O+/6mfARRSZkXBrIMX3RDaOU5PvM5LJCj56JXqOy9QbhGJbLkRD7a6pUmBmqdq7LDh4HuIwJ2naY4AzmH6/uDjn5nl3IxtWJ9KN0HVRnutctGW7vYwIDAQAB'
EXT_ID = ''.join(chr(ord('a') + int(x,16)) for x in hashlib.sha256(base64.b64decode(KEY)).hexdigest()[:32])


def run(executable=None):
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        tmp = Path(tmp)
        extension = tmp/'extension'
        shutil.copytree(ROOT/'extension', extension)
        manifest = json.loads((extension/'manifest.json').read_text(encoding='utf-8'))
        manifest['key'] = KEY
        (extension/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
        options = dict(headless=True, accept_downloads=True,
            args=[f'--disable-extensions-except={extension}', f'--load-extension={extension}'])
        if executable:
            options['executable_path'] = executable
        else:
            options['channel'] = 'chromium'
        ctx = pw.chromium.launch_persistent_context(str(tmp/'profile'), **options)
        try:
            page = ctx.new_page()
            page.goto(f'chrome-extension://{EXT_ID}/popup.html')
            assert page.evaluate('chrome.runtime.id') == EXT_ID
            assert page.evaluate('chrome.runtime.getManifest().name') == manifest['name']
            expect(page.locator('#text')).not_to_be_checked()
            expect(page.locator('#screenshot')).not_to_be_checked()
            # Seed only synthetic data. Real storage, actual popup code, actual download.
            page.evaluate('''async () => chrome.storage.local.set({deepcloner_capture_v14:[{
                schema:'deepcloner-browser-evidence/v1',url:'https://example.invalid/',
                stateLabel:'fixture',observations:{nodes:[]}}]})''')
            page.reload()
            expect(page.locator('#count')).to_have_text('1 captured state')
            page.locator('#export').click()
            expect(page.locator('#download')).to_be_disabled()
            page.locator('#approve').check()
            with page.expect_download() as download:
                page.locator('#download').click()
            payload = json.loads(download.value.path().read_text(encoding='utf-8'))
            assert payload['format']=='deepcloner-evidence-bundle/v1'
            assert len(payload['records'])==1
            page.on('dialog',lambda d:d.accept())
            page.locator('#clear').click()
            expect(page.locator('#count')).to_have_text('0 captured states')
            assert page.evaluate("async () => Object.keys(await chrome.storage.local.get('deepcloner_capture_v14')).length") == 0
            print('PASS native Chromium extension load, actual storage, review/export/clear')
            print('LIMIT: seeded fixture; activeTab capture permission and real-device capture not tested')
        finally:
            ctx.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--executable');a=p.parse_args();run(a.executable)
