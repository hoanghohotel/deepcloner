/* DeepCloner Browser Companion: explicit user action, no remote calls. */
'use strict';
const api = typeof browser !== 'undefined' ? browser : chrome;
const promiseApi = typeof browser !== 'undefined';
const $ = id => document.getElementById(id);
const KEY = 'deepcloner_capture_v14';
const MAX_RECORDS = 20;
const MAX_BYTES = 8 * 1024 * 1024;
let activeTab = null;
function call(obj, method, ...args) {
  if (promiseApi) return obj[method](...args);
  return new Promise((resolve, reject) => obj[method](...args, value => {
    const err = chrome.runtime.lastError;
    if (err) reject(new Error(err.message)); else resolve(value);
  }));
}
function safeUrl(raw) {
  try { const u = new URL(raw); return /^https?:$/.test(u.protocol) ? `${u.origin}${u.pathname}` : ''; } catch { return ''; }
}
async function records() { const data = await call(api.storage.local,'get',KEY); return data?.[KEY] || []; }
async function store(items) { await call(api.storage.local,'set',{[KEY]:items}); }
function byteCount(value) { return new TextEncoder().encode(JSON.stringify(value)).length; }
async function refresh() { const list=await records(); $('count').textContent=`${list.length} captured state${list.length===1?'':'s'}`; }
function status(message, isError=false) { $('status').textContent=message; $('status').style.color=isError?'#b42318':'#475569'; }

// Runs solely in the active page on an explicit capture click. Self-contained because
// scripting.executeScript serializes this function rather than its closure.
function inspectPage(options) {
  const clamp=(n,max=1000)=>Math.max(0,Math.min(Number(n)||0,max));
  const cleanUrl = raw => {try { const u=new URL(raw,location.href);return /^https?:$/.test(u.protocol)?u.origin+u.pathname:''; }catch{return '';} };
  const readText = text => String(text||'').replace(/\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b/gi,'[email]').replace(/\b(?:\+?\d[\d .()-]{7,}\d)\b/g,'[phone]').slice(0,100);
  const visible = el => {const b=el.getBoundingClientRect();const s=getComputedStyle(el);return b.width>0&&b.height>0&&s.display!=='none'&&s.visibility!=='hidden';};
  const selector = el => {const arr=[];let node=el;for(let d=0;node&&d<5&&node.nodeType===1;d++,node=node.parentElement){const tag=node.localName;const parent=node.parentElement;const n=parent?[...parent.children].filter(c=>c.localName===tag).indexOf(node)+1:1;arr.unshift(`${tag}:nth-of-type(${n})`);}return arr.join(' > ');};
  const props=['display','position','width','height','margin','padding','gap','backgroundColor','color','fontFamily','fontSize','fontWeight','lineHeight','letterSpacing','borderRadius','borderColor','boxShadow','overflow','zIndex','flexDirection','gridTemplateColumns','alignItems','justifyContent','transform'];
  const result={schema:'deepcloner-browser-evidence/v1',capturedAt:new Date().toISOString(),source:'user-triggered-extension',url:cleanUrl(location.href),pageTitle:options.text?readText(document.title):undefined,i18n:{htmlLang:(document.documentElement.getAttribute('lang')||'').slice(0,35),dir:(document.documentElement.getAttribute('dir')||getComputedStyle(document.documentElement).direction||'').slice(0,8),hreflang:[...document.querySelectorAll('link[rel~=alternate][hreflang]')].slice(0,30).map(el=>({lang:(el.getAttribute('hreflang')||'').slice(0,35)}))},viewport:{width:innerWidth,height:innerHeight,devicePixelRatio:devicePixelRatio},scroll:{x:scrollX,y:scrollY},observations:{}};
  const nodes=[...document.querySelectorAll('header,nav,main,aside,footer,section,article,button,a,[role="dialog"],[role="menu"],[role="tab"],input,textarea,select,svg,img,video,h1,h2,h3,[data-state]')].filter(visible).slice(0,options.mode==='full'?750:options.mode==='selective'?500:300);
  result.observations.nodes=nodes.map(el=>{const b=el.getBoundingClientRect();const data={selector:selector(el),tag:el.localName,role:el.getAttribute('role')||undefined,rect:{x:Math.round(b.x),y:Math.round(b.y),width:Math.round(b.width),height:Math.round(b.height)}};if(options.styles){const s=getComputedStyle(el);data.styles=Object.fromEntries(props.map(k=>[k,s[k]]));}if(options.text && !/^(input|textarea|select)$/.test(el.localName))data.text=readText(el.innerText||el.getAttribute('aria-label')||'');if(el.localName==='svg')data.svg={viewBox:el.getAttribute('viewBox'),size:[el.getAttribute('width'),el.getAttribute('height')]};return data;});
  if(options.styles){result.observations.stylesheets=[...document.styleSheets].slice(0,150).map(s=>({href:cleanUrl(s.href||''),inline:!s.href}));result.observations.fonts=[...document.fonts].slice(0,100).map(f=>({family:f.family,style:f.style,weight:f.weight,status:f.status}));}
  if(options.media){result.observations.media=[...document.querySelectorAll('img,video,audio,source')].slice(0,500).map(el=>({tag:el.localName,src:cleanUrl(el.currentSrc||el.src||el.getAttribute('src')||''),width:el.naturalWidth||el.videoWidth||el.width||null,height:el.naturalHeight||el.videoHeight||el.height||null})).filter(x=>x.src);}
  result.observations.counts={inspectedNodes:nodes.length,links:document.querySelectorAll('a[href]').length,dialogs:document.querySelectorAll('[role="dialog"],dialog').length,images:document.images.length};
  return result;
}
async function currentTab() { const tabs=await call(api.tabs,'query',{active:true,currentWindow:true});return tabs[0]; }
async function capture() {
  $('capture').disabled=true;
  try {
    const tab=await currentTab();if(!tab?.id || !/^https?:/.test(tab.url||'')) throw Error('Open an http(s) website tab first.');
    const options={mode:$('mode').value,styles:$('styles').checked,media:$('media').checked,text:$('text').checked};
    const response=await call(api.scripting,'executeScript',{target:{tabId:tab.id},func:inspectPage,args:[options]});
    const entry=response?.[0]?.result;if(!entry)throw Error('No page evidence was returned.');
    entry.stateLabel=($('label').value.trim()||'default').slice(0,90);entry.mode=options.mode;
    if($('screenshot').checked){const image=await call(api.tabs,'captureVisibleTab',tab.windowId,{format:'jpeg',quality:65});entry.screenshot=image;}
    const list=await records();list.push(entry);if(list.length>MAX_RECORDS)throw Error(`Maximum ${MAX_RECORDS} captured states. Export and clear before adding more.`);
    if(byteCount(list)>MAX_BYTES)throw Error('Evidence exceeds 8 MB. Export and clear or disable screenshots.');
    await store(list);await refresh();status(`Captured ${entry.stateLabel}. Review before sharing with any AI.`);
  }catch(error){status(error.message||String(error),true);}finally{$('capture').disabled=false;}
}
async function review(){const list=await records();if(!list.length){status('Nothing to export.',true);return;}$('review').hidden=false;$('approve').checked=false;$('download').disabled=true;$('reviewSummary').textContent=`${list.length} captures, ${(byteCount(list)/1024).toFixed(0)} KiB. Screenshots and optional text may contain personal information. Open the JSON after download and review again before sharing.`;$('reviewItems').replaceChildren();for(const r of list){const el=document.createElement('div');el.textContent=`${r.url} · ${r.stateLabel} · ${r.observations?.nodes?.length||0} inspected elements${r.screenshot?' · screenshot':''}`;$('reviewItems').appendChild(el);}}
async function download(){const list=await records();if(!list.length||!$('approve').checked)return;const payload={format:'deepcloner-evidence-bundle/v1',exportedAt:new Date().toISOString(),captureMethod:'manual-extension',records:list};const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});const href=URL.createObjectURL(blob);const a=document.createElement('a');a.href=href;a.download=`deepcloner-evidence-${new Date().toISOString().replace(/[:.]/g,'-')}.json`;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(href),30000);status('Export requested. Review the downloaded file before providing it to an AI.');$('review').hidden=true;}
async function clear(){if(!confirm('Permanently clear all captured page evidence from extension storage?'))return;await call(api.storage.local,'remove',KEY);await refresh();$('review').hidden=true;status('All captured evidence cleared.');}
$('capture').addEventListener('click',capture);$('export').addEventListener('click',()=>review().catch(e=>status(e.message,true)));$('approve').addEventListener('change',()=>{$('download').disabled=!$('approve').checked});$('download').addEventListener('click',()=>download().catch(e=>status(e.message,true)));$('cancel').addEventListener('click',()=>{$('review').hidden=true});$('clear').addEventListener('click',()=>clear().catch(e=>status(e.message,true)));
currentTab().then(tab=>{activeTab=tab;$('site').textContent=safeUrl(tab?.url||'')||'Unsupported tab';return refresh();}).catch(e=>status(e.message,true));
