'use strict';
(function(root){
const order=[0,32,15,19,4,21,2,25,17,34,6,27,13,36,11,30,8,23,10,5,24,16,33,1,20,14,31,9,22,18,29,7,28,12,35,3,26];
const red=new Set([1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36]);
const color=n=>n===0?'green':red.has(n)?'red':'black';
const colorName=n=>({green:'Зелёное',red:'Красное',black:'Чёрное'})[color(n)];
const payout=(bet,n)=>bet.kind==='number'?(bet.number===n?36:0):n===0?0:bet.kind===color(n)||bet.kind===(n%2?'odd':'even')?2:0;
const step=360/37, mod=x=>((x%360)+360)%360;
function finalAngles(w,b,n){const i=order.indexOf(n);const wheel=w+720+mod(-i*step-w);const ball=b-1080-mod(b);return {wheel,ball};}
const polar=(r,a)=>[180+r*Math.sin(a*Math.PI/180),180-r*Math.cos(a*Math.PI/180)];
function mount(game,h){
const el=(tag,cls,txt)=>{const a=document.createElement(tag);if(cls)a.className=cls;if(txt!==undefined)a.textContent=txt;return a;};
const svg=(tag,attrs={})=>{const e=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);return e;};
const layout=el('div','roulette-layout'),visual=el('div','roulette-visual'),controls=el('div','roulette-controls');game.append(layout);layout.append(visual,controls);
const board=svg('svg',{viewBox:'0 0 360 360',role:'img','aria-label':'Европейское колесо рулетки'});board.classList.add('roulette-wheel');visual.append(board);
board.append(svg('circle',{cx:180,cy:180,r:175,fill:'#33263f',stroke:'#9d7cba','stroke-width':2}),svg('circle',{cx:180,cy:180,r:164,fill:'#151626',stroke:'#c3a36a','stroke-width':2}));
const rotor=svg('g');board.append(rotor);
for(let i=0;i<37;i++){const n=order[i],a=i*step-step/2,b=a+step,p=polar(144,a),q=polar(144,b),r=polar(88,b),s=polar(88,a);const path=svg('path',{d:`M${p} A144 144 0 0 1 ${q} L${r} A88 88 0 0 0 ${s} Z`,fill:({red:'#a9324d',black:'#252638',green:'#218768'})[color(n)],stroke:'#d6bb85','stroke-width':.85});rotor.append(path);const [x,y]=polar(119,i*step),t=svg('text',{x,y,fill:'#fff','font-size':14,'font-weight':700,'text-anchor':'middle','dominant-baseline':'central',transform:`rotate(${i*step} ${x} ${y})`});t.textContent=n;rotor.append(t);}
rotor.append(svg('circle',{cx:180,cy:180,r:86,fill:'#24233d',stroke:'#c3a36a','stroke-width':2}));for(let i=0;i<8;i++){const [x,y]=polar(79,i*45);rotor.append(svg('line',{x1:180,y1:180,x2:x,y2:y,stroke:'#695676','stroke-width':2}));}rotor.append(svg('circle',{cx:180,cy:180,r:29,fill:'#705080',stroke:'#d8bc8c','stroke-width':3}));
const ball=svg('circle',{cx:180,cy:24,r:6,fill:'#fff9e6',stroke:'#a4a0b7','stroke-width':1.5});board.append(ball);
const result=el('div','roulette-result','—');result.setAttribute('aria-live','polite');visual.append(result);
controls.append(el('div','roulette-label','Выберите тип ставки'));
let bet={kind:'red'},wheelAngle=0,ballAngle=0;const buttons=[];
function setBet(kind,number){if(h.isActive())return;bet={kind,number};buttons.forEach(({b,k,n})=>{const on=kind===k&&(kind!=='number'||n===number);b.classList.toggle('selected',on);b.setAttribute('aria-pressed',String(on));});selection.textContent='Ставка: '+(kind==='number'?number:({red:'Красное',black:'Чёрное',even:'Чётное',odd:'Нечётное'})[kind])+' • выплата ×'+(kind==='number'?36:2);}
function choice(parent,kind,label,number){const b=el('button','roulette-choice '+(kind==='number'?color(number):kind),label);b.type='button';b.onclick=()=>setBet(kind,number);parent.append(b);buttons.push({b,k:kind,n:number});return b;}
const outside=el('div','roulette-outside');controls.append(outside);choice(outside,'red','Красное');choice(outside,'black','Чёрное');choice(outside,'even','Чётное');choice(outside,'odd','Нечётное');controls.append(el('div','roulette-label','Или конкретное число (0–36)'));
const numbers=el('div','roulette-numbers');controls.append(numbers);choice(numbers,'number','0',0).classList.add('zero');for(let row=0;row<3;row++)for(let col=0;col<12;col++){const n=3*col+3-row;choice(numbers,'number',String(n),n);}
const selection=el('div','roulette-selection');controls.append(selection);setBet('red');controls.append(el('div','roulette-note','Одна ставка за раунд. При 0 ставки на цвет и чётность проигрывают. Выплата включает исходную ставку.'));
const spin=el('button','primary start roulette-spin','Вращать колесо');controls.append(spin);
function frame(w,b,r){rotor.setAttribute('transform',`rotate(${w} 180 180)`);const [x,y]=polar(r,b);ball.setAttribute('cx',x);ball.setAttribute('cy',y);}
spin.onclick=()=>{if(!h.start())return;const chosen={...bet},n=h.rand(37),target=finalAngles(wheelAngle,ballAngle,n),w0=wheelAngle,b0=ballAngle;buttons.forEach(({b})=>b.disabled=true);result.className='roulette-result';result.textContent='Колесо вращается…';h.msg('Вращение…');const begin=performance.now(),duration=2800;let done=false;function finish(){if(done)return;done=true;wheelAngle=mod(target.wheel);ballAngle=mod(target.ball);frame(wheelAngle,ballAngle,116);result.className='roulette-result '+color(n);result.textContent=`${n} • ${colorName(n)}${n===0?'':n%2?' • Нечётное':' • Чётное'}`;const mult=payout(chosen,n);h.settle(mult,mult?'Победа!':'Проигрыш.');buttons.forEach(({b})=>b.disabled=h.isActive());}
function animate(now){if(done)return;const t=Math.min(1,(now-begin)/duration),e=1-Math.pow(1-t,3),be=1-Math.pow(1-t,4);frame(w0+(target.wheel-w0)*e,b0+(target.ball-b0)*be,156-40*Math.pow(t,3));if(t<1)requestAnimationFrame(animate);else finish();}
if(window.matchMedia('(prefers-reduced-motion: reduce)').matches)finish();else{requestAnimationFrame(animate);setTimeout(finish,duration+200);}};
}
const lib={order,color,colorName,payout,finalAngles,mount};if(typeof module!=='undefined')module.exports=lib;else root.ClubRoulette=lib;
})(typeof window!=='undefined'?window:globalThis);
