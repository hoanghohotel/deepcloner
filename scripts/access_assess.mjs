#!/usr/bin/env node
// Conservative, single-navigation access assessment; NEVER attempts anti-bot evasion.
import { chromium } from 'playwright';
import {mkdir,writeFile} from 'node:fs/promises';
import path from 'node:path';
const args=process.argv.slice(2);
const target=args.find(s=>/^https?:\/\//i.test(s));
const get=(key,def)=>{const n=args.indexOf(key);return n<0?def:args[n+1]};
if(!target){console.error('Usage: node access_assess.mjs https://example.com --out report.json');process.exit(2)}
const u=new URL(target);if(u.username||u.password)throw Error('Embedded URL credentials prohibited');
const out=path.resolve(get('--out','docs/deepcloner/access-report.json'));
let browser,status='UNKNOWN',reason='',title='',finalUrl='',httpStatus=null;
try{
 browser=await chromium.launch({headless:true});const context=await browser.newContext({serviceWorkers:'block'});const page=await context.newPage();
 const response=await page.goto(u.toString(),{timeout:20000,waitUntil:'domcontentloaded'});httpStatus=response?.status()??null;
 finalUrl=new URL(page.url()).origin+new URL(page.url()).pathname;
 title=(await page.title()).slice(0,120);
 const hints=(await page.locator('body').innerText({timeout:4000}).catch(()=>'' )).slice(0,1600);
 if([401,403,429].includes(httpStatus)){status='BLOCKED_OR_RESTRICTED';reason='HTTP access restriction or rate limit'}
 else if(/captcha|verify you are human|checking your browser|access denied/i.test(title+' '+hints)){status='MANUAL_REVIEW_REQUIRED';reason='Potential challenge/access restriction detected'}
 else if(/login|sign in|log in|đăng nhập|登录/i.test(title) || /\/(login|signin|auth)(\/|$)/i.test(new URL(page.url()).pathname)){status='LOGIN_REQUIRED_OR_REDIRECT';reason='Possible login page; requires user review'}
 else {status='ACCESSIBLE_PUBLICLY';reason='Initial HTML loaded; deeper access not verified'}
 await context.close();
}catch(e){status='NAVIGATION_FAILED';reason=String(e?.message||e).replace(/https?:\/\/[^\s]+/g,'[URL]').slice(0,350)}
finally{if(browser)await browser.close()}
await mkdir(path.dirname(out),{recursive:true});
const result={schemaVersion:1,targetOrigin:u.origin,status,reason,httpStatus,finalUrl,title,limitations:['Heuristic access assessment; not permission determination','No CAPTCHA/WAF bypass attempted','No further crawling or credential capture']};
await writeFile(out,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify(result,null,2));
