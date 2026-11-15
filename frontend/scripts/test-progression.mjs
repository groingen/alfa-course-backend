// Browser regression with isolated API fixtures; run Vite before this script.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import {spawn} from 'node:child_process';
const dir=fs.mkdtempSync(os.tmpdir()+'/alfa-progression-');
const chrome=spawn(process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new',...(process.env.CI?['--no-sandbox']:[]),'--no-first-run','--no-default-browser-check','--remote-debugging-port=0',`--user-data-dir=${dir}`,'about:blank'],{stdio:['ignore','ignore','pipe']});
let chromeError='';chrome.stderr.on('data',data=>{chromeError+=data});chrome.on('error',error=>{chromeError+=error.message});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let ws;
const guard=setTimeout(()=>{chrome.kill();process.exit(1)},60000);
try{
 let port;for(let i=0;i<100&&!port;i++){await sleep(100);try{port=parseInt(fs.readFileSync(dir+'/DevToolsActivePort','utf8'))}catch{}}
 if(!port)throw Error('Chrome did not start: '+chromeError);
 const ver=await(await fetch(`http://127.0.0.1:${port}/json/version`)).json();ws=new WebSocket(ver.webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);
 let id=0;const pending=new Map(),errors=[];
 ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){pending.get(m.id)?.(m);pending.delete(m.id)}if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text)};
 const send=(method,params={},sessionId)=>new Promise(r=>{const i=++id;pending.set(i,r);ws.send(JSON.stringify({id:i,method,params,sessionId}))});
 const target=(await send('Target.createTarget',{url:'about:blank'})).result.targetId;
 const session=(await send('Target.attachToTarget',{targetId:target,flatten:true})).result.sessionId;
 const S=async(m,p)=>{const r=await send(m,p,session);if(r.error)throw Error(r.error.message);return r.result};
 const ev=async(expression)=>{const r=await S('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value};
 const wait=async(expr)=>{for(let i=0;i<100;i++){if(await ev(expr))return;await sleep(50)}throw Error('Timeout: '+expr)};
 await S('Page.enable');await S('Runtime.enable');
 await S('Page.addScriptToEvaluateOnNewDocument',{source:`
 window.requests=[];window.failNext=false;
 const card=(id,free='free')=>({item_id:id,item_type:'article',title:id,description:'Материал',free,url:'https://kurs.alfabank.ru/test',image_url:null});
 window.fetch=async(url,options)=>{
  if(url.endsWith('/baseline'))return new Response('[]');
  const p=JSON.parse(options.body);window.requests.push(p);
  if(window.failNext){window.failNext=false;return new Response('{}',{status:500})}
  const clicked=p.first_click_item_id;
  return new Response(JSON.stringify({mode:'recommendations',block_1:clicked?[card('extra'+window.requests.length)]:['a','b','c','d','e'].map(id=>card(id)),block_2:p.free_step_item_id?[card('paid','paid')]:[card('f'),card('g'),card('h')],telemetry:{profile_resolved:{user_level:clicked==='a'?'launch':clicked?'idea':'unknown'}}}));
 };
 document.addEventListener('click',e=>{if(e.target.closest('a[target="_blank"]'))e.preventDefault()});
 `});
 await S('Page.navigate',{url:process.env.UI_URL||'http://127.0.0.1:5177/'});
 await wait('!!document.querySelector(".choice")');
 await ev(`document.querySelector('.demo-toggle').click()`);
 await wait('!!document.querySelector(".demo-panel button")');
 await ev(`document.querySelector('.demo-panel button').click()`);
 await wait('document.querySelectorAll(".material").length===8');
 const clickCard=async id=>ev(`document.querySelector('[data-item-id="${id}"] h3 a').click()`);
 await clickCard('a');await wait('document.querySelectorAll(".material").length===9');
 await clickCard('b');await wait('document.querySelectorAll(".material").length===10');
 let requests=await ev('window.requests');
 assert.equal(requests.length,3,'Level updates must not replace the whole feed');
 assert.equal(requests[2].user_level,'launch');
 assert.ok(requests.every(p=>!p.free_step_item_id),'Opening must not confirm completion');
 await ev('window.failNext=true');await clickCard('c');await wait('document.querySelector(".toast")?.textContent.includes("Не удалось")');
 await clickCard('c');await wait('document.querySelectorAll(".material").length===11');
 assert.equal((await ev('window.requests.at(-1)')).user_level,'launch','Lower response must not downgrade remembered level');
 await ev('window.failNext=true');
 await ev(`document.querySelector('[data-item-id="a"] .complete-step').click()`);
 await wait('!!document.querySelector("[role=alert]")');
 await ev(`document.querySelector('[role=alert] button').click()`);
 await wait('!!document.querySelector("[data-item-id=paid]")');
 requests=await ev('window.requests');assert.equal(requests.at(-1).free_step_item_id,'a');assert.equal(requests.at(-1).user_level,'launch');
 assert.equal(await ev(`document.querySelector('[data-item-id="a"] .complete-step').disabled`),true);
 assert.equal(await ev(`document.querySelector('[data-item-id="paid"] .complete-step')===null`),true);
 for(const width of [1440,390,320]){await S('Emulation.setDeviceMetricsOverride',{width,height:900,deviceScaleFactor:1,mobile:width<600});assert.equal(await ev('document.documentElement.scrollWidth>innerWidth+1'),false,`Overflow ${width}`)}
 await ev(`document.querySelector('.demo-panel button').click()`);await wait('!document.querySelector(".loading")&&document.querySelectorAll(".material").length===8');
 requests=await ev('window.requests');assert.equal(requests.at(-1).user_level,'unknown');assert.equal(requests.at(-1).free_step_item_id,undefined);
 assert.deepEqual(errors,[]);console.log('PASS: level persistence, no downgrade/refetch, click retry, explicit free-step confirmation, paid continuation, profile reset, responsive layout.');
}finally{clearTimeout(guard);ws?.close();chrome.kill();}
