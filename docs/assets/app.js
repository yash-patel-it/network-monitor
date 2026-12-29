"use strict";
const $=id=>document.getElementById(id);
const TARGETS=[
 {name:"example.com",kind:"HTTPS reachability",url:"https://example.com/"},
 {name:"www.google.com",kind:"HTTPS reachability",url:"https://www.google.com/generate_204"},
 {name:"cloudflare.com",kind:"HTTPS reachability (1.1.1.1 DNS provider)",url:"https://cloudflare.com/"},
 {name:"github.com",kind:"HTTPS reachability",url:"https://github.com/"}];
const COLORS=["#38bdf8","#34d399","#fbbf24","#f472b6"];
// Simulated seed history so the chart/uptime render before first live check.
TARGETS.forEach((t,i)=>{t.history=Array.from({length:24},(_,k)=>({ts:Date.now()-(24-k)*60000,ms:Math.round(40+Math.random()*120+(i*15)),up:Math.random()>0.04}));
 t.checks=t.history.length;t.ups=t.history.filter(x=>x.up).length;t.status="unknown";t.latency=null;});
const events=[`[${new Date().toLocaleTimeString()}] Demo loaded with simulated history. Run checks for live browser reachability.`];
function log(m){events.unshift(`[${new Date().toLocaleTimeString()}] ${m}`);$("log").textContent=events.slice(0,30).join("\n");}
function render(){
 $("cards").innerHTML=TARGETS.map(t=>{const up=t.checks?Math.round(100*t.ups/t.checks):0;
  const cls=t.status==="up"?"ok":t.status==="down"?"breached":"atrisk";
  return `<div class="card"><div class="label">${t.kind}</div><h3 style="margin:4px 0">${t.name}</h3>
  <div class="stat ${cls}" style="font-size:1.3rem">${t.status.toUpperCase()}</div>
  <div class="meta">Latency: ${t.latency==null?"—":t.latency+" ms"}<br>Uptime (session): ${up}% (${t.ups}/${t.checks} checks)</div></div>`;}).join("");
 draw();$("log").textContent=events.slice(0,30).join("\n");
}
function draw(){const c=$("chart"),x=c.getContext("2d");x.clearRect(0,0,c.width,c.height);
 const all=TARGETS.flatMap(t=>t.history.map(h=>h.ms));const max=Math.max(200,...all)*1.15;
 x.strokeStyle="#22304f";x.fillStyle="#9fb0cc";x.font="12px system-ui";
 for(let i=0;i<=4;i++){const y=10+(c.height-30)*i/4;x.beginPath();x.moveTo(44,y);x.lineTo(c.width-10,y);x.stroke();
  x.fillText(Math.round(max*(1-i/4))+"",8,y+4);}
 TARGETS.forEach((t,i)=>{x.strokeStyle=COLORS[i];x.lineWidth=2;x.beginPath();
  t.history.slice(-30).forEach((h,k,arr)=>{const px=44+(c.width-60)*k/Math.max(1,arr.length-1);
   const py=10+(c.height-30)*(1-h.ms/max);k?x.lineTo(px,py):x.moveTo(px,py);});x.stroke();
  x.fillStyle=COLORS[i];x.fillText(t.name,54+i*220,18);});
}
async function check(t){const start=performance.now();
 try{const ctrl=new AbortController();const timer=setTimeout(()=>ctrl.abort(),6000);
  await fetch(t.url,{mode:"no-cors",cache:"no-store",signal:ctrl.signal});clearTimeout(timer);
  t.latency=Math.round(performance.now()-start);t.status="up";t.ups++;
 }catch(e){t.latency=null;t.status="down";}
 t.checks++;t.history.push({ts:Date.now(),ms:t.latency||0,up:t.status==="up"});
 log(`${t.name}: ${t.status}${t.latency!=null?" in "+t.latency+" ms":""}`);}
let running=false;
async function runAll(){if(running)return;running=true;$("run").disabled=true;$("msg").textContent="Running checks…";
 await Promise.all(TARGETS.map(check));$("msg").textContent="Last checked "+new Date().toLocaleTimeString();
 $("run").disabled=false;running=false;render();}
$("run").addEventListener("click",runAll);
let timer=null;
$("auto").addEventListener("change",e=>{clearInterval(timer);
 if(e.target.checked){log("Auto-refresh on (15s).");timer=setInterval(runAll,15000);}else log("Auto-refresh off.");});
render();runAll();
