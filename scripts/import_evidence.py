#!/usr/bin/env python3
"""Import user-reviewed DeepCloner capture or sanitized HAR as a metadata-only manifest.
Never extracts request/response bodies, cookies, credentials or authentication headers.
"""
import argparse, json, re, hashlib
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

MAX_BYTES = 25 * 1024 * 1024

def safe_url(value):
    try:
        u=urlsplit(str(value))
        if u.scheme not in ('http','https') or not u.hostname: return '[INVALID_URL]'
        return urlunsplit((u.scheme,u.hostname,u.path,'',''))
    except Exception: return '[INVALID_URL]'

def summarize(source):
    if source.stat().st_size>MAX_BYTES: raise ValueError('Input exceeds 25 MB limit')
    obj=json.loads(source.read_text(encoding='utf-8'))
    if obj.get('format') == 'deepcloner-evidence-bundle/v1' and isinstance(obj.get('records'), list):
        records = obj['records']
        if len(records) > 200:
            raise ValueError('Too many capture records')
        pages = []
        for record in records:
            if not isinstance(record, dict) or record.get('schema') != 'deepcloner-browser-evidence/v1':
                raise ValueError('Invalid capture record in bundle')
            obs = record.get('observations', {})
            if not isinstance(obs, dict):
                raise ValueError('Invalid observations')
            pages.append({
                'url': safe_url(record.get('url', '')),
                'stateLabel': str(record.get('stateLabel', ''))[:90],
                'viewport': record.get('viewport', {}),
                'elementCount': len(obs.get('nodes', [])),
                'fontCount': len(obs.get('fonts', [])),
                'mediaCount': len(obs.get('media', [])),
                'hasScreenshot': bool(record.get('screenshot')),
                'hasVisibleText': any('text' in n for n in obs.get('nodes', []) if isinstance(n, dict)),
            })
        return {
            'format': 'browser-capture-bundle',
            'captureCount': len(pages),
            'pages': pages,
            'limitations': [
                'Metadata-only summary; original DOM content and screenshots are not imported.',
                'State labels and URL paths may contain sensitive information; review output.',
                'Do not share source JSON without manually inspecting and redacting private material.',
            ],
        }
    if obj.get('kind')=='deepcloner-browser-capture' and obj.get('schemaVersion')==1:
        p=obj.get('page',{})
        return {'format':'browser-capture','url':safe_url(p.get('url')),'viewport':p.get('viewport'),
                'elementCount':len(obj.get('elements',[])),'fontCount':len(obj.get('fonts',[])),
                'resourceCount':len(obj.get('resources',[])), 'textIncluded':bool(obj.get('settings',{}).get('visibleTextIncluded')),
                'resourceTypes':sorted(set(r.get('initiatorType','') for r in obj.get('resources',[]) if isinstance(r,dict))),
                'limitations':['Metadata-only summary. Source JSON and screenshot are NOT copied.','Manual review required to avoid sharing private material.']}
    if isinstance(obj.get('log'),dict) and isinstance(obj['log'].get('entries'),list):
        entries=obj['log']['entries']
        return {'format':'har-metadata','entryCount':len(entries),'urlSamples':list(dict.fromkeys(safe_url(e.get('request',{}).get('url')) for e in entries if isinstance(e,dict)))[:30],
                'limitations':['Never imports HAR headers, bodies, cookies or query strings.','Sanitize original HAR before any sharing.']}
    raise ValueError('Unsupported evidence schema. Use extension capture JSON or HAR.')

def main():
    p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--out',required=True);a=p.parse_args()
    source=Path(a.input).resolve();dest=Path(a.out).resolve()
    if not source.is_file():p.error('Input file not found')
    result=summarize(source)
    result['inputSha256']=hashlib.sha256(source.read_bytes()).hexdigest()
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():p.error('Refusing to overwrite existing report')
    dest.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(f'Wrote sanitized metadata: {dest}')
if __name__=='__main__':main()
