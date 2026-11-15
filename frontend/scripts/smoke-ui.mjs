import fs from 'node:fs';
import os from 'node:os';
import {spawn} from 'node:child_process';
const dir=fs.mkdtempSync(os.tmpdir()+'/alfa-ui-');
const chrome=spawn(process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new',...(process.env.CI?['--no-sandbox']:[]),'--no-first-run','--no-default-browser-check','--remote-debugging-port=0',`--user-data-dir=${dir}`,'about:blank'],{stdio:['ignore','ignore','pipe']});
let chromeError='';chrome.stderr.on('data',data=>{chromeError+=data});chrome.on('error',error=>{chromeError+=error.message});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let ws;
const guard=setTimeout(()=>{chrome.kill();process.exit(1)},90000);
try{
 let port;for(let i=0;i<100&&!port;i++){await sleep(100);try{port=parseInt(fs.readFileSync(dir+'/DevToolsActivePort','utf8'))}catch{}}
 if(!port)throw Error('Chrome did not start: '+chromeError);
 const ver=await(await fetch(`http://127.0.0.1:${port}/json/version`)).json();ws=new WebSocket(ver.webSocketDebuggerUrl);await new Promise(r=>ws.onopen=r);
 let id=0;const pending=new Map(),errors=[];ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id){pending.get(m.id)?.(m);pending.delete(m.id)}if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text)};
 const send=(method,params={},sessionId)=>new Promise(r=>{const i=++id;pending.set(i,r);ws.send(JSON.stringify({id:i,method,params,sessionId}))});
 const target=(await send('Target.createTarget',{url:'about:blank'})).result.targetId;
 const session=(await send('Target.attachToTarget',{targetId:target,flatten:true})).result.sessionId;
 const S=async(m,p)=>{const r=await send(m,p,session);if(r.error)throw Error(r.error.message);return r.result};
 const ev=async(expression)=>{const r=await S('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value};
 const wait=async(expr)=>{for(let i=0;i<100;i++){if(await ev(expr))return;await sleep(150)}throw Error('Timeout: '+expr)};
 const click=async(text)=>{await ev(`(()=>{const el=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(text)});if(!el)throw Error('Missing button');el.click()})()`);await sleep(100)};
 const shot=async(name)=>{await ev('window.scrollTo(0,0)');await sleep(200);const r=await S('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});fs.writeFileSync(dir+'/'+name+'.png',Buffer.from(r.data,'base64'))};
 await S('Page.enable');await S('Runtime.enable');await S('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});await S('Page.navigate',{url:process.env.UI_URL||'http://127.0.0.1:5173/'});await wait('!!document.querySelector(".choice")');
 await click('Понять, с чего начать');await click('Продолжить →');await click('Запуск и регистрация');await click('Продолжить →');await click('Кафе и рестораны');await click('Показать подборку');await wait('document.querySelectorAll(".material").length>0');
 const initial=await ev('document.querySelector(".material h3").textContent');await shot('results-desktop');
 await ev('document.querySelector(".save").click()');await sleep(150);await ev('document.querySelector(".feedback summary").click()');await click('Уже знаю');await wait(`document.querySelector('.material h3')?.textContent!==${JSON.stringify(initial)} && !document.querySelector('.loading')`);await click('Отменить');await wait(`document.querySelector('.material h3')?.textContent===${JSON.stringify(initial)}`);
 await ev('document.querySelector(".saved-nav").click()');await wait('document.querySelectorAll(".material").length===1');await ev('window.beforeReload=true');await S('Page.reload');await wait('!window.beforeReload && !!document.querySelector(".saved-nav")');await ev('document.querySelector(".saved-nav").click()');await wait('document.querySelectorAll(".material").length===1');
 await click('Подобрать ещё →');await click('Пропустить вопрос');await click('Деньги и финансы');await click('Продолжить →');await click('Пропустить вопрос');await wait('document.querySelectorAll(".material").length>0');
 await click('Демо');await click('Продаю на маркетплейсе');await wait('!document.querySelector(".loading") && document.querySelectorAll(".material").length>0');
 const beforeClick=await ev('document.querySelectorAll(".material").length');
 await ev(`(()=>{const a=document.querySelector('.material h3 a');a.addEventListener('click',e=>e.preventDefault(),{once:true});a.click()})()`);
 await wait(`document.querySelectorAll('.material').length===${beforeClick+1}`);
 await ev('document.querySelector(".complete-step").click()');
 await wait('!document.querySelector(".loading") && !!document.querySelector(".next-section .material[data-free=false]")');
 await click('Сравнить с поиском');await wait('!!document.querySelector(".compare-grid")');await click('Вернуться к подборке');await click('Демо');
 for(const width of [1024,768,390,320]){await S('Emulation.setDeviceMetricsOverride',{width,height:844,deviceScaleFactor:1,mobile:width<600});await sleep(250);if(await ev('document.documentElement.scrollWidth>innerWidth+1'))throw Error('Overflow '+width);if(width===390)await shot('results-mobile')}
 await ev(`(()=>{const el=document.querySelector('.search input');Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(el,'несуществующийматериал12345');el.dispatchEvent(new Event('input',{bubbles:true}));})()`);await wait("!!document.querySelector('.empty')");await click('Сбросить фильтры');await wait("document.querySelectorAll('.material').length>0");
 await click('Изменить ответы ↗');await click('Посмотреть материалы без анкеты');await wait('!!document.querySelector(".topic-navigation")');
 await S('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await click('Изменить ответы ↗');await shot('onboarding-mobile');
 await S('Network.enable');await S('Network.setBlockedURLs',{urls:['*api/recommendations*']});await click('Посмотреть материалы без анкеты');await wait("!!document.querySelector('[role=alert]')");await S('Network.setBlockedURLs',{urls:[]});await click('Попробовать снова');await wait("document.querySelectorAll('.material').length>0");
 if(errors.length)throw Error(errors.join(';'));console.log('PASS: questionnaire, single skip, browse, catalog recommendations, hide/undo replacement, saved persistence, demo comparison, no overflow at 1024/768/390/320. Screenshots: '+dir);
}finally{clearTimeout(guard);ws?.close();chrome.kill();}
