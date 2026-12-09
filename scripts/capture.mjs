#!/usr/bin/env node
// Passive single-page authorized reference inventory. Does NOT click buttons or bypass security.
import { chromium } from 'playwright';
import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { assertSafeOutboundUrl, buildPinnedChromiumArgs, installPlaywrightOutboundGuard, isLoopbackHostname, startSsrfValidatingProxy } from './outbound_guard.mjs';

const args = process.argv.slice(2);
const target = args.find(x => /^https?:\/\//i.test(x));
const opt = (flag, fallback) => { const i=args.indexOf(flag); return i>=0 ? args[i+1] : fallback; };
if (!target) { console.error('Usage: node capture.mjs https://example.com --out ./captures --viewport 1440x900'); process.exit(2); }
const url = new URL(target);
if (!['http:', 'https:'].includes(url.protocol)) process.exit(2);
const allowLoopback = isLoopbackHostname(url.hostname);
const pinnedTarget = await assertSafeOutboundUrl(url.toString(), { allowLoopback });
const out = path.resolve(opt('--out', 'docs/deepcloner/captures'));
const [width,height] = opt('--viewport', '1440x900').split('x').map(Number);
if (![width,height].every(n=>Number.isInteger(n)&&n>=240&&n<=5000)) throw new Error('Invalid viewport');
await mkdir(out,{recursive:true});
const ssrfProxy = await startSsrfValidatingProxy({ allowLoopback });
const browser = await chromium.launch({
  headless:true,
  proxy:{ server: ssrfProxy.serverUrl },
  args:[...buildPinnedChromiumArgs(pinnedTarget), ...ssrfProxy.chromiumArgs],
});
const context = await browser.newContext({viewport:{width,height},deviceScaleFactor:1,serviceWorkers:'block'});
const blockedOutbound = await installPlaywrightOutboundGuard(context, { allowLoopback });
const page = await context.newPage();
const resources=[];
page.on('response', r => {
  const u = new URL(r.url());
  if (!['http:', 'https:'].includes(u.protocol) || resources.length >= 3000) return;
  resources.push({url:u.origin+u.pathname,status:r.status(),type:r.request().resourceType(),contentType:r.headers()['content-type']||''});
});
try {
  await page.goto(url.toString(),{waitUntil:'domcontentloaded',timeout:30000});
  await page.evaluate(()=>document.fonts.ready).catch(()=>{});
  for(let i=0;i<12;i++) {
    const atEnd=await page.evaluate(()=>window.scrollY+window.innerHeight>=document.documentElement.scrollHeight-3);
    if(atEnd)break;
    await page.evaluate(()=>window.scrollBy(0,Math.floor(window.innerHeight*.85)));
    await page.waitForTimeout(450);
  }
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.waitForTimeout(400);
  const data=await page.evaluate(()=>{
    const clean=(s)=>String(s||'').replace(/\s+/g,' ').trim().slice(0,200);
    const safeUrl = raw => { try {const u=new URL(raw,location.href);return /^https?:$/.test(u.protocol)?u.origin+u.pathname:'';} catch{return '';} };
    const sel='header,nav,main,aside,button,a,input,[role="dialog"],[role="menu"],[role="tab"],h1,h2,h3';
    return {
      title:document.title,
      finalURL:location.origin+location.pathname,
      headings:[...document.querySelectorAll('h1,h2,h3')].map(n=>({tag:n.tagName,text:clean(n.innerText)})).slice(0,250),
      links:[...new Set([...document.querySelectorAll('a[href]')].map(a=>safeUrl(a.href)).filter(Boolean))].slice(0,1000),
      elements:[...document.querySelectorAll(sel)].slice(0,600).map(el=>{
        const r=el.getBoundingClientRect(),s=getComputedStyle(el);
        return {tag:el.tagName,role:el.getAttribute('role'),text:clean(el.innerText||el.getAttribute('aria-label')),box:{x:r.x,y:r.y,width:r.width,height:r.height},style:{fontFamily:s.fontFamily,fontSize:s.fontSize,fontWeight:s.fontWeight,lineHeight:s.lineHeight,letterSpacing:s.letterSpacing,color:s.color,backgroundColor:s.backgroundColor,padding:s.padding,margin:s.margin,gap:s.gap,borderRadius:s.borderRadius,display:s.display,position:s.position,overflow:s.overflow}};
      }),
      fonts:[...document.fonts].map(f=>({family:f.family,style:f.style,weight:f.weight,status:f.status})),
      images:[...document.images].map(i=>({src:i.currentSrc?safeUrl(i.currentSrc):'',width:i.naturalWidth,height:i.naturalHeight})).slice(0,1000),
      scrollHeight:document.documentElement.scrollHeight
    };
  });
  await page.screenshot({path:path.join(out,'reference.png'),fullPage:true,animations:'disabled'});
  const allBlocked = [...blockedOutbound, ...ssrfProxy.blockedEvents];
  await writeFile(path.join(out,'inventory.json'),JSON.stringify({target:url.origin+url.pathname,viewport:{width,height},observedAt:new Date().toISOString(),blockedOutboundCount:allBlocked.length,blockedOutbound:allBlocked,data,resources},null,2));
  console.log(`Saved ${path.join(out,'reference.png')} and inventory.json`);
} finally { await browser.close(); await ssrfProxy.close(); }
