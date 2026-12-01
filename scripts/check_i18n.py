#!/usr/bin/env python3
"""Fail closed on missing translation keys; requires same keys and nonempty strings per locale."""
import argparse,json,sys
from pathlib import Path

def check(folder,source):
    root=Path(folder);source_data=json.loads((root/f'{source}.json').read_text('utf-8'))
    if not isinstance(source_data,dict):return ['Source catalog must be JSON object']
    errors=[]
    for file in sorted(root.glob('*.json')):
        data=json.loads(file.read_text('utf-8'))
        if not isinstance(data,dict):errors.append(f'{file.name}: not a JSON object');continue
        for k in source_data:
            if k not in data:errors.append(f'{file.name}: missing key {k}')
            elif not isinstance(data[k],str) or not data[k].strip():errors.append(f'{file.name}: untranslated key {k}')
        for k in data.keys()-source_data.keys():errors.append(f'{file.name}: extra key {k}')
    return errors

def main():
    p=argparse.ArgumentParser();p.add_argument('--dir',required=True);p.add_argument('--source-locale',required=True);a=p.parse_args()
    try:errs=check(a.dir,a.source_locale)
    except (OSError,ValueError,json.JSONDecodeError) as e:errs=[str(e)]
    print(json.dumps({'status':'FAIL' if errs else 'PASS','errors':errs},ensure_ascii=False,indent=2))
    sys.exit(1 if errs else 0)
if __name__=='__main__':main()
