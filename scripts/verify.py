#!/usr/bin/env python3
"""Fail-closed evidence manifest gate. Not a replacement for visual review."""
import argparse,json,sys
from pathlib import Path
from urllib.parse import urlsplit
p=argparse.ArgumentParser();p.add_argument('--run-dir',required=True);p.add_argument('--mode',choices=['foundation','selective','full','extend'])
a=p.parse_args(); root=Path(a.run_dir).resolve();errors=[]
try:m=json.loads((root/'manifest.json').read_text(encoding='utf8'))
except Exception as e:print(f'FAIL: cannot read manifest: {e}');sys.exit(2)
mode=a.mode or m.get('mode')
if mode!=m.get('mode'):errors.append('mode mismatch')
if m.get('schemaVersion')!=1:errors.append('unsupported manifest schema')
url=urlsplit(m.get('url',''))
if url.scheme not in ('http','https') or not url.hostname:errors.append('invalid URL')
statuses={'PARTIAL','BLOCKED','VISUAL_MISMATCH','NOT_STARTED','VERIFIED'}
paths=set();verified=0; archetypes=set()
def evidence(value):
    if not isinstance(value,str) or not value:return False
    x=(root/value).resolve()
    return x.is_relative_to(root) and x.is_file() and x.stat().st_size>0
for i,r in enumerate(m.get('routes',[])):
    route=r.get('path','')
    if not isinstance(route,str) or not route.startswith('/'):errors.append(f'route[{i}]: invalid path')
    if route in paths:errors.append(f'route[{i}]: duplicate path')
    paths.add(route)
    if r.get('status') not in statuses:errors.append(f'{route}: invalid status')
    if r.get('status')=='VERIFIED':
        verified+=1
        if r.get('archetype'):archetypes.add(r['archetype'])
        for field in ['referenceScreenshot','localScreenshot','diffScreenshot']:
            if not evidence(r.get(field)):errors.append(f'{route}: missing {field}')
        for field in ['interactionTest','responsiveTest','visualReview']:
            if r.get(field)!='PASS':errors.append(f'{route}: {field} not PASS')
if not evidence(m.get('report')):errors.append('missing run report')
if mode=='foundation' and not archetypes:errors.append('foundation requires verified archetype')
if mode=='selective':
    for selected in m.get('scope',{}).get('selectedRoutes',[]):
        if not any(r.get('path')==selected and r.get('status')=='VERIFIED' for r in m.get('routes',[])):
            errors.append(f'selected route not verified: {selected}')
if mode=='full':
    if not m.get('scope',{}).get('discoveryComplete'):errors.append('discovery not complete')
    if not m.get('routes'):errors.append('no routes observed')
    if any(r.get('status')!='VERIFIED' for r in m.get('routes',[])):errors.append('in-scope routes not all verified')
if mode=='extend' and not m.get('scope',{}).get('extensionTestsPassed'):errors.append('extension tests not passed')
print(json.dumps({'status':'FAIL' if errors else 'PASS','mode':mode,'verifiedRoutes':verified,'errors':errors},indent=2))
sys.exit(1 if errors else 0)
