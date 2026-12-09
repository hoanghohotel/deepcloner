#!/usr/bin/env node
// Interactive local GUI login. Does not print/export cookies, tokens, page HTML, or screenshots.
import { chromium } from 'playwright';
import { mkdir, chmod } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import readline from 'node:readline/promises';
import { stdin as input, stdout as output } from 'node:process';
import { assertSafeOutboundUrl, buildPinnedChromiumArgs, installPlaywrightOutboundGuard, isLoopbackHostname, startSsrfValidatingProxy } from './outbound_guard.mjs';
const args=process.argv.slice(2);
const target=args.find(x=>/^https?:\/\//.test(x));
const opt=(k,d)=>{const ix=args.indexOf(k);return ix>=0?args[ix+1]:d};
if(!target){console.error('Usage: node browser_session.mjs https://example.com --auth interactive|resume [--profile-dir PATH]');process.exit(2)}
const u=new URL(target);
if(!['https:','http:'].includes(u.protocol)||u.username||u.password)throw Error('Invalid URL');
const allowLoopback = isLoopbackHostname(u.hostname);
const pinnedTarget = await assertSafeOutboundUrl(u.toString(), { allowLoopback });
const auth=opt('--auth','interactive');if(!['interactive','resume'].includes(auth))throw Error('Unsupported auth mode');
const host=u.hostname.toLowerCase().replace(/[^a-z0-9.-]/g,'_');
const defaultProfile=path.join(os.homedir(),'.deepcloner','profiles',host,'chromium');
const profile=path.resolve(opt('--profile-dir',defaultProfile));
if(profile.startsWith(process.cwd()+path.sep))throw Error('Profile must live outside current project directory');
await mkdir(profile,{recursive:true,mode:0o700});
if(process.platform!=='win32')await chmod(profile,0o700).catch(()=>{});
console.log(`DeepCloner browser mode: ${auth}. Keep browser login private. Browser profile: ${profile}`);
let context;
const ssrfProxy = await startSsrfValidatingProxy({ allowLoopback });
try{
 context=await chromium.launchPersistentContext(profile,{headless:false,viewport:{width:1440,height:900},serviceWorkers:'block',proxy:{server:ssrfProxy.serverUrl},args:[...buildPinnedChromiumArgs(pinnedTarget),...ssrfProxy.chromiumArgs]});
 await installPlaywrightOutboundGuard(context, { allowLoopback });
 await installPlaywrightOutboundGuard(context, { allowLoopback });
 const page=context.pages()[0]||await context.newPage();
 await page.goto(u.toString(),{waitUntil:'domcontentloaded',timeout:45000});
 console.log(`Opened website. Sign in directly in the visible browser when necessary.`);
 const rl=readline.createInterface({input,output});
 await rl.question('After login is complete, press Enter here to finish this session (no credentials entered here): ');
 rl.close();
 console.log('Browser session finished. Login state was NOT independently verified; verify dashboard UI before trusting it.');
} finally {if(context)await context.close(); await ssrfProxy.close();}
