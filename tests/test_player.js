/* Mock DOM and Samsung APIs: verify controller calls, not hardware decoding. */
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const elements = {};
const calls = [];
let currentMode = 0, rejectDirect = false;
let nextTimer=0; const timers=new Map();
function runTimers(){let steps=0;while(timers.size){assert(++steps<30,'timer loop');const [id,fn]=timers.entries().next().value;timers.delete(id);fn();}}
for (const id of ['keys','nativePlayer','nativeScreen','sefScreen','htmlPlayer','menu','hud','playStatus','playHelp','engine','result','choice0','choice1','choice2','choice3','choice4','choice5']) {
  elements[id] = {style:{},focus(){},addEventListener(){},textContent:''};
}
Object.assign(elements.nativePlayer,{
  SetDisplayArea(...v){calls.push(['area',...v]);return true;},
  Play(url){calls.push(['play',url]);return true;},
  Pause(){calls.push(['pause']);return true;},
  Resume(){calls.push(['resume']);return true;},
  JumpForward(n){calls.push(['seek',n]);return true;},
  JumpBackward(n){calls.push(['seek',-n]);return true;},
  GetDuration(){return 20000;},
  Stop(){calls.push(['stop']);return true;}
});
Object.assign(elements.nativeScreen,{
  Get3DEffectMode(){return currentMode;},
  Flag3DEffectSupport(){return 1;},
  Check3DEffectMode(){return 1;},
  Set3DEffectMode(m){if(!rejectDirect){currentMode=m;}calls.push(['3d',m]);return 1;}
});
elements.sefScreen.Open=()=>1; elements.sefScreen.Close=()=>1;
elements.sefScreen.Execute=(name,arg)=>{if(name==='Get3DEffectMode'){return currentMode;}if(name==='Set3DEffectMode'){currentMode=arg;calls.push(['sef',arg]);}return 1;};
const sandbox = {document:{getElementById:id=>elements[id],body:{style:{}}},setTimeout:fn=>{timers.set(++nextTimer,fn);return nextTimer;},clearTimeout:id=>timers.delete(id),SUPERAPP_MEDIA:'http://127.0.0.1/media/',SUPERAPP_NASA_URL:'https://assets.science.nasa.gov/test.m4v',Common:{API:{Widget:function(){this.sendReadyEvent=()=>{};this.blockNavigation=()=>{};this.sendReturnEvent=()=>{};},TVKeyValue:function(){}}}};
sandbox.window=sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(require('path').join(__dirname,'../app/main.js'),'utf8'),sandbox);
sandbox.onload();
const press=k=>elements.keys.onkeydown({keyCode:k});
press(40); press(13); // SBS
assert(calls.some(c=>c[0]==='play'&&c[1].endsWith('/sbs.mp4')));
sandbox.SuperappEvents.bufferEnd();runTimers();
assert.equal(currentMode,2);
press(13);press(13);press(39);press(37);
assert(calls.some(c=>c[0]==='pause')&&calls.some(c=>c[0]==='resume'));
assert(calls.some(c=>c[0]==='seek'&&c[1]===5)&&calls.some(c=>c[0]==='seek'&&c[1]===-5));
press(40);runTimers();assert.equal(currentMode,0);
assert(calls.some(c=>c[0]==='area'&&c[3]===640));
press(40);runTimers();assert.equal(currentMode,2);
press(27);assert.equal(currentMode,0);
assert.equal(elements.menu.style.display,'block');
press(40);press(13);sandbox.SuperappEvents.bufferEnd();runTimers();assert.equal(currentMode,1);
sandbox.SuperappEvents.renderError(7);assert.equal(currentMode,0);
assert(elements.result.textContent.includes('ERROR Render 7'));
rejectDirect=true;press(40);press(13);sandbox.SuperappEvents.bufferEnd();runTimers();assert.equal(currentMode,2);assert(calls.some(c=>c[0]==='sef'&&c[1]===2));press(27);assert.equal(currentMode,0);
rejectDirect=false;press(40);press(40);press(13);assert(calls.some(c=>c[0]==='play'&&c[1]===sandbox.SUPERAPP_NASA_URL));sandbox.SuperappEvents.bufferEnd();runTimers();assert.equal(currentMode,2);press(27);assert.equal(currentMode,0);
console.log('Native controller, delayed verification, SEF fallback and NASA URL selection passed');
