#!/usr/bin/env python3
"""Conservative evidence-to-blueprint converter. No LLM, no network calls.

Only captures observed routes/states/controls, emits proposed *questions*, never asserts
original backend/data schema. Review capture files before use; keep output private.
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

MAX_INPUT = 12 * 1024 * 1024
MAX_RECORDS = 200
MAX_NODES = 1500
LABEL_PATTERN = re.compile(r'(?i)(?:password|passwd|token|secret|api[_-]?key|authorization|bearer|cookie|session|otp|credit|card|ssn|social security|email|phone)')
EMAIL = re.compile(r'[^\s@]+@[^\s@]+\.[^\s@]+')
PHONE = re.compile(r'\+?\d[\d\- ()]{8,}\d')

def clean_url(raw):
    try:
        u = urlsplit(str(raw))
        if u.scheme not in ('http','https') or not u.hostname: return None
        # Strip query, fragment, userinfo and port; path can contain secrets, hence only
        # output a stable HMAC-free opaque path ID and a sanitized route shape.
        path = re.sub(r'/[0-9a-f]{8,}(?=/|$)', '/:id', u.path, flags=re.I)
        path = re.sub(r'/\d{4,}(?=/|$)', '/:id', path)
        parts = path.split('/')
        parts = [':segment' if LABEL_PATTERN.search(x) or EMAIL.search(x) else x for x in parts]
        path = '/'.join(parts) or '/'
        if len(path)>180: path=path[:180]+'…'
        return {'host':u.hostname.lower(), 'path':path, 'routeId':'route_'+hashlib.sha256((u.hostname+u.path).encode()).hexdigest()[:12]}
    except (ValueError,TypeError): return None

def safe_label(raw):
    t=' '.join(str(raw or '').split())[:70]
    if not t or LABEL_PATTERN.search(t) or EMAIL.search(t) or PHONE.search(t): return None
    if any(ord(c)<32 for c in t): return None
    return t

def stable_id(*parts):
    return hashlib.sha256('|'.join(map(str,parts)).encode('utf-8')).hexdigest()[:12]

def load_bundle(path):
    if not path.is_file() or path.stat().st_size>MAX_INPUT: raise ValueError('Missing or oversized evidence file')
    data=json.loads(path.read_text('utf-8'))
    if not isinstance(data,dict):raise ValueError('Expected JSON object')
    if data.get('format')=='deepcloner-evidence-bundle/v1':
        records=data.get('records')
    elif data.get('schema')=='deepcloner-browser-evidence/v1':
        records=[data]
    else: raise ValueError('Expected extension evidence-bundle/v1 or single browser-evidence/v1')
    if not isinstance(records,list) or not (0<len(records)<=MAX_RECORDS):raise ValueError('Invalid record count')
    for r in records:
        if not isinstance(r,dict) or r.get('schema')!='deepcloner-browser-evidence/v1':raise ValueError('Invalid evidence record')
        if not isinstance(r.get('observations'),dict):raise ValueError('Missing observations')
        if not isinstance(r['observations'].get('nodes',[]),list) or len(r['observations']['nodes'])>MAX_NODES:raise ValueError('Invalid nodes')
    return records

def generate(records, sha, include_labels=False):
    routes={}; states=[]; controls=[]; found=set(); problems=[]; locale_evidence=[]
    for idx,r in enumerate(records):
        url=clean_url(r.get('url'))
        if not url:
            problems.append(f'Capture #{idx+1}: invalid URL');continue
        rid=url['routeId']
        if rid not in routes:
            routes[rid]={'id':rid,'host':url['host'],'pathPattern':url['path'],'status':'OBSERVED_ROUTE','evidenceIds':[],'stateIds':[]}
        eid='e_'+stable_id(sha,idx)
        raw_i18n=r.get('i18n') if isinstance(r.get('i18n'),dict) else {}
        lang=str(raw_i18n.get('htmlLang') or '').strip()
        if re.fullmatch(r'[A-Za-z]{2,8}(?:-[A-Za-z0-9]{2,8}){0,3}',lang):
            locale_evidence.append({'evidenceId':eid,'routeId':rid,'locale':lang,'direction':'rtl' if raw_i18n.get('dir')=='rtl' else 'ltr','source':'html[lang]'})
        routes[rid]['evidenceIds'].append(eid)
        label=safe_label(r.get('stateLabel')) or 'unnamed'
        sid='s_'+stable_id(eid,label)
        state={'id':sid,'routeId':rid,'label':label,'classification':'OBSERVED_SNAPSHOT','evidenceId':eid,'viewport':{},'observedControls':0}
        viewport=r.get('viewport') or {}
        for dim in ('width','height'):
            v=viewport.get(dim)
            if isinstance(v,(int,float)) and not isinstance(v,bool) and 0<v<10000: state['viewport'][dim]=int(v)
        nodes=r['observations'].get('nodes',[])
        for j,node in enumerate(nodes):
            if not isinstance(node,dict):continue
            tag=str(node.get('tag','')).lower()
            role=str(node.get('role','')).lower()
            if tag not in ('button','a','input','select','textarea') and role not in ('button','tab','menuitem','dialog','menu','link','textbox'):continue
            cid='c_'+stable_id(eid,j)
            control={'id':cid,'stateId':sid,'evidenceId':eid,'elementType':tag[:20],'role':role[:30], 'classification':'OBSERVED_CONTROL', 'behavior':'UNKNOWN_NOT_TESTED'}
            if include_labels:
                lab=safe_label(node.get('text'))
                if lab: control['reviewedLabel']=lab
            controls.append(control);state['observedControls']+=1
        routes[rid]['stateIds'].append(sid)
        states.append(state)
        found.add(url['host'])
    if not routes: raise ValueError('No valid routes')
    unknowns=[
        'Which user roles and permissions exist? Browser observations do not establish server authorization.',
        'What are the actual backend services, transactions, database tables and relations?',
        'Which UI controls have confirmed side effects, error states and validation rules?',
        'Which behaviors and assets may be reimplemented or reused under authorization?',
        'Which responsive/mobile states and edge cases have not been observed?',
        'Which source/default and target locales should the NEW app support? Are there observed translations for each key?',
    ]
    features=[{'id':'f_'+stable_id(c['id']), 'title': ('Control: '+c['reviewedLabel'] if c.get('reviewedLabel') else 'Unclassified interactive control'), 'classification':'CANDIDATE_REQUIRES_REVIEW','evidenceIds':[c['evidenceId']],'controlIds':[c['id']],'behavior':'UNOBSERVED', 'approval':'PENDING'} for c in controls]
    meta={'schema':'deepcloner-blueprint/v1','generatedAt':datetime.now(timezone.utc).isoformat(),'sourceSha256':sha,'i18n':{'observedLocales':sorted({x['locale'] for x in locale_evidence}),'localeEvidence':locale_evidence,'defaultLocale':'UNDECIDED_REQUIRES_OWNER_APPROVAL','localizationStatus':'NOT_IMPLEMENTED_IN_TARGET'},'scope':{'captures':len(records),'routes':len(routes),'states':len(states),'controls':len(controls)},'limitations':['This is a deterministic inventory, NOT an AI business analysis or reverse-engineered backend.','State snapshots alone do not prove interaction transitions.','Entity/database/API designs require proposal and owner review.','Labels can expose sensitive information; default export omits them.','Source evidence should be reviewed and kept private.']}
    blueprint={'metadata':meta,'routes':list(routes.values()),'states':states,'controls':controls,'featureCandidates':features,'workflows':[],'domainEntities':[],'apiContracts':[],'openQuestions':unknowns,'problems':problems,'approvals':{'businessBlueprint':'PENDING','architecture':'PENDING'}}
    return blueprint

def diagram(data):
    # Mermaid is text diffable; diagram-design can render final styled visualization separately.
    lines=['flowchart TB','  root["Observed route snapshots"]']
    for route in data['routes']:
        node='r'+route['id'][6:]
        title=route['pathPattern'].replace('"','').replace('<','').replace('>','')
        lines.append(f'  {node}["{title}"]')
        lines.append(f'  root --> {node}')
        for sid in route['stateIds']:
            state=next(s for s in data['states'] if s['id']==sid)
            child='s'+sid[2:]
            title=state['label'].replace('"','').replace('<','').replace('>','')
            lines.append(f'  {child}["{title}"]')
            lines.append(f'  {node} --> {child}')
    return '\n'.join(lines)+'\n'

def write_artifact(path,content):
    if path.exists():raise FileExistsError(f'Refusing overwrite: {path}')
    path.write_text(content,encoding='utf-8')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('evidence');ap.add_argument('--out',required=True);ap.add_argument('--include-reviewed-labels',action='store_true',help='Only after manually checking source capture for sensitive content')
    args=ap.parse_args()
    source=Path(args.evidence).resolve();out=Path(args.out).resolve()
    if out.exists() and any(out.iterdir()):ap.error('Output directory not empty; refusing to overwrite')
    try:
        records=load_bundle(source)
        sha=hashlib.sha256(source.read_bytes()).hexdigest()
        blueprint=generate(records,sha,args.include_reviewed_labels)
        out.mkdir(parents=True,exist_ok=True)
        (out/'diagrams').mkdir()
        write_artifact(out/'blueprint.json',json.dumps(blueprint,ensure_ascii=False,indent=2)+'\n')
        write_artifact(out/'diagrams'/'observed-routes.mmd',diagram(blueprint))
        write_artifact(out/'QUESTIONS.md','# Unverified questions\n\n'+'\n'.join('- '+q for q in blueprint['openQuestions'])+'\n')
        write_artifact(out/'README.md','# DeepCloner Blueprint v1\n\nGenerated offline from manually captured browser evidence. All business features remain CANDIDATE_REQUIRES_REVIEW. No backend, database or API claims are verified. Approve a design separately before coding.\n\nUse scripts/web_ai_bridge.py to generate prompts without any API key.\n')
        print(json.dumps({'result':'CREATED','path':str(out),'scope':blueprint['metadata']['scope']},ensure_ascii=False))
    except (ValueError,FileExistsError,OSError,json.JSONDecodeError) as exc:
        ap.exit(2,f'ERROR: {exc}\n')
if __name__=='__main__':main()
