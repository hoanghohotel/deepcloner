#!/usr/bin/env python3
"""Create a bounded DeepCloner work plan; never fetch target URLs."""
import argparse, json
from pathlib import Path
from urllib.parse import urlsplit

p=argparse.ArgumentParser()
p.add_argument('url');p.add_argument('--mode',choices=['foundation','selective','full','extend'],default='foundation')
p.add_argument('--max-pages',type=int,default=25);p.add_argument('--depth',type=int,default=2)
p.add_argument('--routes',default='');p.add_argument('--out',default='docs/deepcloner/run')
a=p.parse_args()
u=urlsplit(a.url)
if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:
    p.error('Provide an http(s) URL without embedded credentials')
if a.max_pages<0 or a.depth<0 or a.depth>20: p.error('Invalid scope budget')
routes=[v.strip() for v in a.routes.split(',') if v.strip()]
if any(not r.startswith('/') or r.startswith('//') for r in routes):p.error('Selected routes must begin with /')
if a.mode=='selective' and not routes:p.error('Selective mode needs --routes')
out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=True)
manifest={'schemaVersion':1,'url':u._replace(fragment='',query='').geturl(),'mode':a.mode,'scope':{'maxPages':a.max_pages,'depth':a.depth,'selectedRoutes':routes,'discoveryComplete':False,'extensionTestsPassed':False},'routes':[],'blockers':[],'report':''}
path=out/'manifest.json'
if path.exists():p.error(f'Refusing to overwrite existing manifest: {path}')
path.write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
print(path)
