#!/usr/bin/env python3
"""Fail closed on malformed provider output or fabricated OBSERVED evidence citations."""
import argparse,json,sys
from pathlib import Path

def validate(b,o):
    errors=[]
    if b.get('metadata',{}).get('schema')!='deepcloner-blueprint/v1':errors.append('bad blueprint schema')
    if not isinstance(o,dict):return ['output must be JSON object']
    if not isinstance(o.get('taskId'),str) or not o['taskId']:errors.append('missing taskId')
    if o.get('status')!='DRAFT':errors.append('AI output must remain DRAFT pending human approval')
    ids={s['evidenceId'] for s in b.get('states',[]) if isinstance(s,dict) and isinstance(s.get('evidenceId'),str)}
    findings=o.get('findings')
    if not isinstance(findings,list):errors.append('findings must be array');findings=[]
    allowed={'OBSERVED','INFERRED','PROPOSED','UNKNOWN'}
    for i,f in enumerate(findings):
        if not isinstance(f,dict):errors.append(f'finding[{i}] not an object');continue
        if not isinstance(f.get('title'),str):errors.append(f'finding[{i}] has no title')
        if f.get('classification') not in allowed:errors.append(f'finding[{i}] bad classification')
        evid=f.get('evidenceIds',[])
        if not isinstance(evid,list):errors.append(f'finding[{i}] evidenceIds must be array');continue
        if any(x not in ids for x in evid):errors.append(f'finding[{i}] cites unknown evidence')
        if f.get('classification')=='OBSERVED' and not evid:errors.append(f'finding[{i}] OBSERVED requires evidence')
    for k in ('questions','proposals'):
        if not isinstance(o.get(k),list) or not all(isinstance(x,str) for x in o.get(k,[]) if isinstance(o.get(k),list)):errors.append(f'{k} must be string array')
    return errors

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--blueprint',required=True);p.add_argument('--result',required=True);a=p.parse_args()
    try:
        b=json.loads(Path(a.blueprint).read_text('utf8'));o=json.loads(Path(a.result).read_text('utf8'))
        errors=validate(b,o)
    except (OSError,ValueError,TypeError) as e:errors=[str(e)]
    print(json.dumps({'status':'PASS_DRAFT_FOR_REVIEW' if not errors else 'FAIL','errors':errors},indent=2))
    sys.exit(0 if not errors else 1)
if __name__=='__main__':main()
