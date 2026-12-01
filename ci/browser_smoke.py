#!/usr/bin/env python3
"""Real browser test of inspector function and popup logic (mock WebExtension API).
No network target other than local synthetic fixture; no real account data.
Does not establish native extension permissions/store compatibility.
"""
import argparse
import functools
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
HTML = '''<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CI fixture</title><style>body{font-family:Arial} button{padding:8px}</style></head><body><header><nav><a href="/projects">Projects</a></nav></header><main><h1>Projects</h1><button id="create">Create</button><dialog id="modal" role="dialog"><form method="dialog"><h2>Create project</h2><input aria-label="Name" value="PRIVATE_FIXTURE_VALUE"><button>Save</button></form></dialog></main><script>document.querySelector('#create').onclick=()=>document.querySelector('#modal').showModal()</script></body></html>'''

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self):
        if self.path.startswith('/fixture'):
            # Same URL returns different markup based on device request, NOT resize.
            ua = self.headers.get('User-Agent', '')
            variant = 'tablet' if 'iPad' in ua else 'mobile' if ('Mobile' in ua or 'Android' in ua) else 'desktop'
            body = HTML.replace('<nav>',f'<nav data-variant="{variant}">').encode()
            self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(body)
        else: super().do_GET()

def run(browser_name, executable=None):
    handler = functools.partial(Handler, directory=str(ROOT/'extension'))
    server=ThreadingHTTPServer(('127.0.0.1',0),handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    code=(ROOT/'extension/popup.js').read_text(encoding='utf-8')
    inspector=code[code.index('function inspectPage('):code.index('async function currentTab(')].strip()
    with sync_playwright() as p:
        engine=getattr(p,browser_name)
        browser=engine.launch(**({'executable_path':executable} if executable else {}))
        profiles=[('desktop',{},'desktop')]
        if browser_name=='chromium':
            d={k:v for k,v in p.devices['Pixel 7'].items() if k!='default_browser_type'}
            profiles.append(('android',d,'mobile'))
        if browser_name=='webkit':
            for name, device, variant in [('ios','iPhone 13','mobile'),('tablet','iPad Mini','tablet')]:
                d={k:v for k,v in p.devices[device].items() if k!='default_browser_type'}
                profiles.append((name,d,variant))
        for name, options, expected in profiles:
            ctx=browser.new_context(**options)
            page=ctx.new_page(); page.goto(base+'/fixture?token=fixture-secret')
            expect(page.locator('nav')).to_have_attribute('data-variant',expected)
            # Resize desktop alone must not magically switch server variant.
            if name=='desktop':
                page.set_viewport_size({'width':390,'height':844}); page.reload()
                expect(page.locator('nav')).to_have_attribute('data-variant','desktop')
            page.get_by_role('button',name='Create').click()
            expect(page.get_by_role('dialog')).to_be_visible()
            data=page.evaluate('('+inspector+')',{'mode':'foundation','styles':True,'media':True,'text':False})
            assert data['i18n']['htmlLang']=='vi' and data['i18n']['dir']=='ltr'
            assert data['url']==base+'/fixture' and 'fixture-secret' not in json.dumps(data)
            assert 'PRIVATE_FIXTURE_VALUE' not in json.dumps(data)
            assert any(n['tag']=='dialog' for n in data['observations']['nodes'])
            assert any('fontFamily' in n.get('styles',{}) for n in data['observations']['nodes'])
            page.get_by_role('button',name='Save').click(); expect(page.get_by_role('dialog')).not_to_be_visible()
            ctx.close()
            print(f'PASS {browser_name}/{name}: actual navigation, dialog and inspector')
        # Exercise actual popup.js and DOM, with a deliberately mocked extension API.
        ctx=browser.new_context(accept_downloads=True)
        page=ctx.new_page()
        page.add_init_script(script='''window.browser = {storage:{local:{data:{}, async get(k){return {[k]:this.data[k]}},async set(obj){Object.assign(this.data,obj)},async remove(k){delete this.data[k]}}},tabs:{async query(){return [{id:1,url:LOCATION,windowId:1}]}},scripting:{async executeScript(){return [{result:RECORD}]}}};'''.replace('LOCATION',json.dumps(base+'/fixture')).replace('RECORD',json.dumps(data)))
        page.goto(base+'/popup.html')
        expect(page.locator('#text')).not_to_be_checked(); expect(page.locator('#screenshot')).not_to_be_checked()
        expect(page.locator('#count')).to_have_text('0 captured states')
        page.locator('#capture').click(); expect(page.locator('#count')).to_have_text('1 captured state')
        page.locator('#export').click(); expect(page.locator('#download')).to_be_disabled()
        page.locator('#approve').check(); expect(page.locator('#download')).to_be_enabled()
        with page.expect_download() as download: page.locator('#download').click()
        payload=json.loads(download.value.path().read_text(encoding='utf-8'))
        assert payload['format']=='deepcloner-evidence-bundle/v1' and len(payload['records'])==1
        page.on('dialog',lambda d:d.accept())
        page.locator('#clear').click(); expect(page.locator('#count')).to_have_text('0 captured states')
        ctx.close(); browser.close()
        print(f'PASS {browser_name}: popup capture/review/export/clear (mock API)')
        # Use actual importer/blueprint pipeline on the exported fixture.
        import subprocess, sys
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); bundle=root/'evidence.json'; bundle.write_text(json.dumps(payload))
            subprocess.run([sys.executable,str(ROOT/'scripts/blueprint.py'),str(bundle),'--out',str(root/'blueprint')],check=True)
            assert (root/'blueprint/blueprint.json').is_file()
        print('PASS evidence → Blueprint')
    server.shutdown(); server.server_close()

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--browser',choices=['chromium','firefox','webkit'],required=True); parser.add_argument('--executable'); a=parser.parse_args(); run(a.browser,a.executable)
