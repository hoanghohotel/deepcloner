#!/usr/bin/env python3
"""Offline, consent-gated i18n catalog scaffold from reviewed browser evidence.

No network, no translations inferred. Review exported captures before invoking; `--reviewed-text`
acknowledges the evidence's visible text is approved for local extraction.
"""
import argparse, hashlib, json, re
from pathlib import Path
from collections import defaultdict

LOCALE=re.compile(r'^[A-Za-z]{2,8}(?:-[A-Za-z0-9]{2,8}){0,3}$')
EMAIL=re.compile(r'\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b',re.I)
PHONE=re.compile(r'(?<!\w)(?:\+?\d[\d .()-]{7,}\d)(?!\w)')
SENSITIVE=re.compile(r'(?i)(password|passwd|token|bearer|secret|api.?key|cookie|credential|credit.?card|otp|session)')
TAGS={'button','a','h1','h2','h3','h4','label','th','option','summary','p','span'}

def norm_locale(x):
    if not isinstance(x,str) or not LOCALE.fullmatch(x): raise ValueError(f'Invalid locale: {x!r}')
    parts=x.split('-');return '-'.join([parts[0].lower()]+[y.upper() if len(y)==2 and y.isalpha() else y.title() if len(y)==4 and y.isalpha() else y for y in parts[1:]])

def load(path):
    if path.stat().st_size>12*1024*1024: raise ValueError('Evidence too large')
    data=json.loads(path.read_text('utf-8'))
    if data.get('format')=='deepcloner-evidence-bundle/v1': records=data.get('records',[])
    elif data.get('schema')=='deepcloner-browser-evidence/v1': records=[data]
    else:raise ValueError('Not a recognized DeepCloner capture')
    if not isinstance(records,list) or len(records)>200:raise ValueError('Invalid records')
    return records

def create(records,source_locale,targets,reviewed_text):
    source_locale=norm_locale(source_locale);targets=list(dict.fromkeys(norm_locale(x) for x in targets))
    if source_locale not in targets:targets.insert(0,source_locale)
    catalog={x:{} for x in targets};entries=[];observed=set();warnings=[]
    for ri,r in enumerate(records):
        if not isinstance(r,dict):continue
        i18n=r.get('i18n') or {};raw=i18n.get('htmlLang') if isinstance(i18n,dict) else None
        try: loc=norm_locale(raw) if raw else None
        except ValueError:loc=None
        if loc:observed.add(loc)
        if loc and loc!=source_locale: warnings.append(f'Record {ri+1} lang={loc}, source={source_locale}; captured texts are not assumed translations of the source.')
        if not reviewed_text:continue
        if loc and loc!=source_locale:continue  # avoid attaching other languages to source keys
        nodes=r.get('observations',{}).get('nodes',[])
        if not isinstance(nodes,list):continue
        for ni,n in enumerate(nodes[:1500]):
            if not isinstance(n,dict) or str(n.get('tag','')).lower() not in TAGS:continue
            text=' '.join(str(n.get('text') or '').split())
            if not (1<=len(text)<=120) or EMAIL.search(text) or PHONE.search(text) or SENSITIVE.search(text):continue
            # Key is stable across multiple captures of same route/DOM location, and doesn't contain user text.
            url=str(r.get('url','')).split('?')[0].split('#')[0]
            selector=str(n.get('selector') or f'{n.get("tag")}-{ni}')[:300]
            token=hashlib.sha256((url+'|'+selector).encode()).hexdigest()[:14]
            key='ui.'+token
            if key in catalog[source_locale] and catalog[source_locale][key]!=text:
                warnings.append(f'Conflicting source strings for {key}; manual review required');continue
            if key not in catalog[source_locale]:
                catalog[source_locale][key]=text
                entries.append({'key':key,'sourceLocale':source_locale,'sourceText':text,'origin':'REVIEWED_CAPTURE_TEXT','captureIndex':ri,'nodeIndex':ni,'translationStatus':'REQUIRES_REVIEW'})
    for loc in targets:
        if loc!=source_locale:catalog[loc]={key:None for key in catalog[source_locale]}
    return {'schema':'deepcloner-i18n/v1','sourceLocale':source_locale,'targetLocales':targets,'observedLocales':sorted(observed),'catalogs':catalog,'entries':entries,'warnings':warnings,'verifiedTranslations':False}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('capture');ap.add_argument('--out',required=True);ap.add_argument('--source-locale',required=True);ap.add_argument('--target-locales',default='');ap.add_argument('--reviewed-text',action='store_true',help='Capture text has been manually reviewed for privacy and sharing rights')
    a=ap.parse_args();out=Path(a.out)
    try:
        if out.exists() and any(out.iterdir()):raise ValueError('Output directory not empty')
        targets=[x.strip() for x in a.target_locales.split(',') if x.strip()]
        data=create(load(Path(a.capture)),a.source_locale,targets,a.reviewed_text)
        out.mkdir(parents=True,exist_ok=True);(out/'locales').mkdir()
        for loc,messages in data['catalogs'].items(): (out/'locales'/f'{loc}.json').write_text(json.dumps(messages,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        meta={k:v for k,v in data.items() if k!='catalogs'}
        (out/'i18n-manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (out/'README.md').write_text('# Localization scaffold\n\nAll UI-visible strings must use translation keys; NEVER hardcode language text in components. Use a real i18n framework for target stack. Null values are untranslated and MUST fail release QA, not silently show a guessed translation. A sourceLocale is a NEW app setting; captured html[lang] is evidence only. Support locale switch, fallback, ICU plurals and dates/numbers/currencies, rtl direction, hreflang, and SEO metadata. Keep IDs/routes/API payloads language-neutral; do not translate identifiers. Preserve user content separately. Never translate secrets or personal data.\n',encoding='utf-8')
        print(json.dumps({'status':'CREATED','sourceLocale':data['sourceLocale'],'targetLocales':data['targetLocales'],'strings':len(data['entries']),'warnings':len(data['warnings'])}))
    except (ValueError,OSError,TypeError,json.JSONDecodeError) as e:ap.exit(2,f'ERROR: {e}\n')
if __name__=='__main__':main()
