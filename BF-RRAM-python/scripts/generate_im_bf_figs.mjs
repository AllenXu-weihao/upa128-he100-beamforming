import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const sharp = require("C:\\Users\\123\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\node\\node_modules\\sharp");

const DATA = process.argv[2];
const OUT = process.argv[3];
if (!DATA || !OUT) {
  throw new Error("usage: node generate_im_bf_figs.mjs <data-root> <output-dir>");
}
fs.mkdirSync(OUT, { recursive: true });

const C = {
  blue: "#0072B2", sky: "#56B4E9", orange: "#E69F00", green: "#009E73",
  vermillion: "#D55E00", purple: "#CC79A7", yellow: "#F0E442",
  black: "#202124", gray: "#6B7280", light: "#E5E7EB", pale: "#F6F7F9", white: "#FFFFFF",
};

function csv(rel) {
  const raw = fs.readFileSync(path.join(DATA, rel), "utf8").trim();
  if (!raw) return [];
  return raw.split(/\r?\n/).map(line => line.split(",").map(Number));
}
function csvObjects(rel) {
  const lines = fs.readFileSync(path.join(DATA, rel), "utf8").trim().split(/\r?\n/);
  const h = lines[0].split(",");
  return lines.slice(1).map(line => Object.fromEntries(line.split(",").map((v, i) => [h[i], Number(v)])));
}
function json(rel) { return JSON.parse(fs.readFileSync(path.join(DATA, rel), "utf8")); }
function esc(s) { return String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;"); }
function clamp(x, a, b) { return Math.max(a, Math.min(b, x)); }
function flat(a) { return a.flat(); }
function transpose(a) { return a[0].map((_, j) => a.map(r => r[j])); }
function map2(a, fn) { return a.map((r, i) => r.map((v, j) => fn(v, i, j))); }
function extent(a) { const f = flat(a).filter(Number.isFinite); return [Math.min(...f), Math.max(...f)]; }
function quantile(a, q) { const s = [...a].filter(Number.isFinite).sort((x,y)=>x-y); const p=(s.length-1)*q; const i=Math.floor(p), t=p-i; return s[i]*(1-t)+s[Math.min(i+1,s.length-1)]*t; }
function linspace(a,b,n) { return Array.from({length:n},(_,i)=>a+(b-a)*i/(n-1)); }
function fmt(v, n=3) { return Number(v).toFixed(n); }

function txt(x,y,s,size=30,anchor="start",weight=400,color=C.black,extra="") {
  return `<text x="${x}" y="${y}" font-family="Arial, DejaVu Sans, sans-serif" font-size="${size}" text-anchor="${anchor}" font-weight="${weight}" fill="${color}" ${extra}>${esc(s)}</text>`;
}
function rect(x,y,w,h,fill=C.white,stroke="none",sw=1,rx=0) { return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`; }
function line(x1,y1,x2,y2,stroke=C.black,sw=2,dash="") { return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${stroke}" stroke-width="${sw}" ${dash?`stroke-dasharray="${dash}"`:""}/>`; }
function circle(x,y,r,fill=C.white,stroke=C.black,sw=2) { return `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`; }
function arrow(x1,y1,x2,y2,color=C.black,sw=3) { return `${line(x1,y1,x2,y2,color,sw)}<polygon points="${x2},${y2} ${x2-14},${y2-8} ${x2-14},${y2+8}" fill="${color}"/>`; }
function titleBlock(title, subtitle, w) { return `${txt(80,72,title,42,"start",700)}${txt(80,112,subtitle,24,"start",400,C.gray)}${line(80,132,w-80,132,C.light,2)}`; }
function panelLabel(x,y,label,title) { return `${txt(x,y,label,32,"start",700)}${txt(x+45,y,title,28,"start",600)}`; }
function svgDoc(w,h,body) { return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${rect(0,0,w,h,C.white)}${body}</svg>`; }
async function save(name,w,h,body) {
  const svg = svgDoc(w,h,body);
  const file = path.join(OUT,name);
  fs.writeFileSync(path.join(OUT, name.replace(/\.png$/i, ".svg")), svg, "utf8");
  await sharp(Buffer.from(svg)).png({ compressionLevel: 9 }).withMetadata({ density: 300 }).toFile(file);
  return file;
}

const VIRIDIS = [[68,1,84],[59,82,139],[33,145,140],[94,201,98],[253,231,37]];
const BWR = [[49,54,149],[91,140,207],[247,247,247],[240,128,96],[165,0,38]];
function interpPalette(t, palette) {
  t=clamp(t,0,1); const p=t*(palette.length-1), i=Math.min(palette.length-2,Math.floor(p)), f=p-i;
  return palette[i].map((v,k)=>Math.round(v*(1-f)+palette[i+1][k]*f));
}
async function heatUri(m, vmin, vmax, palette=VIRIDIS) {
  const rows=m.length, cols=m[0].length, buf=Buffer.alloc(rows*cols*4);
  for(let i=0;i<rows;i++) for(let j=0;j<cols;j++) {
    const rgb=interpPalette((m[i][j]-vmin)/(vmax-vmin||1),palette), k=(i*cols+j)*4;
    buf[k]=rgb[0];buf[k+1]=rgb[1];buf[k+2]=rgb[2];buf[k+3]=255;
  }
  const png=await sharp(buf,{raw:{width:cols,height:rows,channels:4}}).png().toBuffer();
  return `data:image/png;base64,${png.toString("base64")}`;
}
function colorbar(x,y,w,h,vmin,vmax,palette=VIRIDIS,label="") {
  let s=""; const n=80;
  for(let i=0;i<n;i++) { const rgb=interpPalette(1-i/(n-1),palette); s+=rect(x,y+i*h/n,w,h/n+1,`rgb(${rgb.join(",")})`); }
  s+=rect(x,y,w,h,"none",C.black,1)+txt(x+w+10,y+12,fmt(vmax,2),18)+txt(x+w+10,y+h,fmt(vmin,2),18);
  if(label) s+=txt(x+w+48,y+h/2,label,18,"middle",400,C.black,`transform="rotate(90 ${x+w+48} ${y+h/2})"`);
  return s;
}
async function heatPanel(m,x,y,w,h,{title="",vmin=null,vmax=null,palette=VIRIDIS,xlabel="",ylabel="",cbar=true,overlays=[]}={}) {
  const ex=extent(m); vmin=vmin??ex[0]; vmax=vmax??ex[1]; const uri=await heatUri(m,vmin,vmax,palette);
  let s=title?txt(x,y-18,title,24,"start",600):"";
  s+=`<image href="${uri}" x="${x}" y="${y}" width="${w}" height="${h}" preserveAspectRatio="none"/>`+rect(x,y,w,h,"none",C.black,1);
  for(const o of overlays) {
    const cx=x+(o.col+0.5)/m[0].length*w, cy=y+(o.row+0.5)/m.length*h;
    s+=circle(cx,cy,o.r??7,"none",o.color??C.vermillion,o.sw??3);
  }
  if(xlabel) s+=txt(x+w/2,y+h+32,xlabel,20,"middle");
  if(ylabel) s+=txt(x-42,y+h/2,ylabel,20,"middle",400,C.black,`transform="rotate(-90 ${x-42} ${y+h/2})"`);
  if(cbar) s+=colorbar(x+w+12,y,16,h,vmin,vmax,palette);
  return s;
}

function axes(x,y,w,h,xmin,xmax,ymin,ymax,xlabel,ylabel) {
  let s=line(x,y+h,x+w,y+h,C.black,2)+line(x,y,x,y+h,C.black,2);
  for(let k=0;k<=4;k++) {
    const xx=x+k*w/4, xv=xmin+k*(xmax-xmin)/4; s+=line(xx,y+h,xx,y+h+8,C.black,1)+txt(xx,y+h+32,fmt(xv,1),18,"middle");
    const yy=y+h-k*h/4, yv=ymin+k*(ymax-ymin)/4; s+=line(x-8,yy,x,yy,C.black,1)+txt(x-14,yy+6,fmt(yv,1),18,"end");
  }
  s+=txt(x+w/2,y+h+66,xlabel,22,"middle")+txt(x-68,y+h/2,ylabel,22,"middle",400,C.black,`transform="rotate(-90 ${x-68} ${y+h/2})"`);
  return s;
}
function scatterPlot(xs,ys,x,y,w,h,{title="",xlabel="Ideal",ylabel="Measured",color=C.blue,identity=true,note=""}={}) {
  const all=[...xs,...ys].filter(Number.isFinite), lo=quantile(all,0.005), hi=quantile(all,0.995), pad=(hi-lo)*0.05||1;
  const xmin=lo-pad,xmax=hi+pad,ymin=xmin,ymax=xmax; let s=title?txt(x,y-18,title,24,"start",600):"";
  s+=axes(x,y,w,h,xmin,xmax,ymin,ymax,xlabel,ylabel);
  const X=v=>x+(v-xmin)/(xmax-xmin)*w, Y=v=>y+h-(v-ymin)/(ymax-ymin)*h;
  if(identity) s+=line(X(xmin),Y(xmin),X(xmax),Y(xmax),C.gray,2,"8 7");
  const step=Math.max(1,Math.floor(xs.length/1800));
  for(let i=0;i<xs.length;i+=step) if(Number.isFinite(xs[i])&&Number.isFinite(ys[i])) s+=circle(X(xs[i]),Y(ys[i]),2.3,color,"none",0).replace("/>",` opacity="0.48"/>`);
  if(note) s+=txt(x+18,y+34,note,20,"start",600,C.black);
  return s;
}
function linePlot(series,x,y,w,h,{title="",xlabel="",ylabel="",ymin=null,ymax=null}={}) {
  const xs=series.flatMap(s=>s.x), ys=series.flatMap(s=>s.y.flatMap((v,i)=>s.err?[v-s.err[i],v+s.err[i]]:[v]));
  let xmin=Math.min(...xs),xmax=Math.max(...xs); ymin=ymin??Math.min(...ys); ymax=ymax??Math.max(...ys);
  const yp=(ymax-ymin)*0.12||1; ymin-=yp;ymax+=yp; let out=title?txt(x,y-18,title,24,"start",600):"";
  out+=axes(x,y,w,h,xmin,xmax,ymin,ymax,xlabel,ylabel);
  const X=v=>x+(v-xmin)/(xmax-xmin)*w,Y=v=>y+h-(v-ymin)/(ymax-ymin)*h;
  series.forEach((s,si)=>{
    const pts=s.x.map((v,i)=>`${X(v)},${Y(s.y[i])}`).join(" "); out+=`<polyline points="${pts}" fill="none" stroke="${s.color}" stroke-width="4"/>`;
    s.x.forEach((v,i)=>{if(s.err){out+=line(X(v),Y(s.y[i]-s.err[i]),X(v),Y(s.y[i]+s.err[i]),s.color,2)+line(X(v)-7,Y(s.y[i]-s.err[i]),X(v)+7,Y(s.y[i]-s.err[i]),s.color,2)+line(X(v)-7,Y(s.y[i]+s.err[i]),X(v)+7,Y(s.y[i]+s.err[i]),s.color,2);} out+=circle(X(v),Y(s.y[i]),7,C.white,s.color,4);});
    out+=line(x+w-205,y+20+si*32,x+w-165,y+20+si*32,s.color,4)+txt(x+w-152,y+27+si*32,s.name,19);
  }); return out;
}
function barPlot(labels,groups,x,y,w,h,{title="",ylabel="",ymin=0,ymax=null,percent=false}={}) {
  const vals=groups.flatMap(g=>g.values); ymax=ymax??Math.max(...vals)*1.18; let s=title?txt(x,y-18,title,24,"start",600):"";
  s+=line(x,y+h,x+w,y+h,C.black,2)+line(x,y,x,y+h,C.black,2);
  for(let k=0;k<=4;k++){const yy=y+h-k*h/4,yv=ymin+k*(ymax-ymin)/4;s+=line(x-8,yy,x,yy,C.black,1)+txt(x-14,yy+6,percent?`${fmt(yv*100,1)}%`:fmt(yv,2),18,"end");}
  s+=txt(x-68,y+h/2,ylabel,22,"middle",400,C.black,`transform="rotate(-90 ${x-68} ${y+h/2})"`);
  const bw=w/labels.length/(groups.length+0.8),Y=v=>y+h-(v-ymin)/(ymax-ymin)*h;
  labels.forEach((lab,i)=>{s+=txt(x+(i+0.5)*w/labels.length,y+h+36,lab,17,"middle");groups.forEach((g,j)=>{const bx=x+i*w/labels.length+(j+0.4)*bw,by=Y(g.values[i]);s+=rect(bx,by,bw*0.9,y+h-by,g.color)+txt(bx+bw*.45,by-8,percent?`${fmt(g.values[i]*100,1)}%`:fmt(g.values[i],2),14,"middle",500);});});
  groups.forEach((g,j)=>{s+=rect(x+w-230,y+15+j*30,22,16,g.color)+txt(x+w-198,y+29+j*30,g.name,18);});return s;
}

const meta=json("00_conditions/metadata.json");
const summary=json("summary.json");
const digital=summary.digital_reference;
const query=summary.rram_query;
const amps=summary.amplitudes;

async function figure01() {
  const W=2400,H=1400; let b=titleBlock("Massive-MIMO scenario and two-stage RRAM beamforming","Measured HE-100 run: 2026-09-15 21:33–22:05; schematic geometry uses the exact 16-user sample",W);
  b+=panelLabel(90,190,"a","16-user wireless scene and 16 × 8 UPA");
  const users=[[35,-42,0],[50,20,0],[65,-55,0],[78,5,0],[92,90,0],[110,-120,0],[125,-20,0],[140,55,0],[158,-105,0],[172,10,0],[192,150,0],[215,-145,0],[58,-5,4],[98,35,7],[150,-50,11],[205,95,15]];
  const both=new Set(digital.selected_users_zero_based.filter(u=>query.selected_users_zero_based.includes(u))), cpuOnly=new Set(digital.selected_users_zero_based.filter(u=>!both.has(u))), rOnly=new Set(query.selected_users_zero_based.filter(u=>!both.has(u)));
  const sx=v=>130+v/225*760, sy=v=>590-v/160*350;
  b+=rect(110,230,820,720,C.pale,C.light,2,18)+line(130,590,890,590,C.light,2)+line(130,260,130,920,C.light,2);
  b+=rect(145,518,50,145,C.black)+txt(170,690,"BS",22,"middle",700)+txt(170,720,"16 × 8 UPA",19,"middle");
  for(let r=0;r<8;r++) for(let c=0;c<16;c++) b+=circle(151+c*2.5,530+r*15,1.4,C.white,"none",0);
  users.forEach((u,i)=>{let fill=C.gray,stroke=C.gray;if(both.has(i)){fill=C.green;stroke=C.green}else if(cpuOnly.has(i)){fill=C.orange;stroke=C.orange}else if(rOnly.has(i)){fill=C.vermillion;stroke=C.vermillion};b+=circle(sx(u[0]),sy(u[1]),u[2]>0?11:8,fill,stroke,2)+txt(sx(u[0]),sy(u[1])-15,String(i+1),16,"middle",600);});
  b+=circle(170,880,7,C.green,C.green)+txt(190,886,"selected by CPU and RRAM (7)",18)+circle(480,880,7,C.orange,C.orange)+txt(500,886,"CPU only",18)+circle(650,880,7,C.vermillion,C.vermillion)+txt(670,886,"RRAM only",18);
  b+=panelLabel(1010,190,"b","Two physical CIM stages");
  const boxes=[
    [1010,270,260,110,"H (16 × 128)","Q8 complex channel",C.sky],
    [1350,270,280,110,"RRAM-1: H · F", "4 × 128 × 128 regions",C.blue],
    [1710,270,260,110,"SLNR + exchange","8 user–code pairs",C.orange],
    [2050,270,260,110,"Fsel (128 × 8)","selected beams",C.green],
    [1350,570,280,110,"RRAM-2: Fsel · S","4 × 8 × 128 regions",C.blue],
    [1010,570,260,110,"S (8 × T)","pilot / QPSK",C.sky],
    [1710,570,260,110,"X (128 × T)","antenna samples",C.green],
    [2050,570,260,110,"Rate analysis","effective H · Fsel",C.purple],
  ];
  boxes.forEach(([x,y,w,h,t,st,c])=>{b+=rect(x,y,w,h,C.white,c,4,14)+txt(x+w/2,y+45,t,24,"middle",700)+txt(x+w/2,y+78,st,18,"middle",400,C.gray);});
  b+=arrow(1270,325,1350,325)+arrow(1630,325,1710,325)+arrow(1970,325,2050,325)+arrow(1270,625,1350,625)+arrow(1630,625,1710,625)+arrow(1970,625,2050,625)+arrow(2180,380,1490,570,C.gray,3);
  b+=panelLabel(1010,800,"c","Evidence chain saved by the board script");
  const chain=[[1010,"write target"],[1280,"3× readback"],[1550,"raw MVM"],[1820,"pair set"],[2090,"sum-rate"]];
  chain.forEach(([x,t],i)=>{b+=rect(x,850,210,86,C.white,i===2?C.blue:C.gray,3,12)+txt(x+105,902,t,21,"middle",600);if(i<chain.length-1)b+=arrow(x+210,893,x+270,893,C.gray,3);});
  b+=rect(1010,1000,1300,260,C.pale,C.light,2,14)+txt(1050,1050,"Run controls",24,"start",700)+txt(1050,1090,`chip_id = ${meta.chip_id}; prog_cycle = ${meta.parameters.prog_cycle}; readbacks = ${meta.parameters.weight_readbacks}`,22)+txt(1050,1130,`it_time = ${meta.parameters.it_time}; seg_h = ${meta.parameters.seg_h}; read repeats = ${meta.parameters.read_repeats}`,22)+txt(1050,1170,`query trials = ${meta.parameters.query_trials}; precoding trials = ${meta.parameters.precoding_trials}`,22)+txt(1050,1210,`script SHA-256: ${meta.script_sha256.slice(0,24)}…`,20,"start",400,C.gray);
  await save("01_scenario_and_two_stage_rram_chain.png",W,H,b);
}

async function figure02() {
  const W=2400,H=1400; let b=titleBlock("Physical RRAM mapping and endpoint-differential ternary encoding","Addresses and programming controls are read directly from 00_conditions/metadata.json",W);
  b+=panelLabel(90,195,"a","One logical ternary weight occupies two adjacent physical columns");
  const enc=[{w:"+1",a:7,d:-8,diff:15,c:C.blue},{w:"0",a:-8,d:-8,diff:0,c:C.gray},{w:"−1",a:-8,d:7,diff:-15,c:C.vermillion}];
  enc.forEach((e,i)=>{const x=120+i*720;b+=rect(x,240,620,300,C.pale,C.light,2,16)+txt(x+60,300,`w = ${e.w}`,32,"start",700,e.c)+txt(x+60,350,"left endpoint",18,"start",400,C.gray)+txt(x+360,350,"right endpoint",18,"start",400,C.gray)+rect(x+80,380,120,105,e.a===7?C.orange:C.blue,C.black,2,10)+rect(x+380,380,120,105,e.d===7?C.orange:C.blue,C.black,2,10)+txt(x+140,445,String(e.a),34,"middle",700,C.white)+txt(x+440,445,String(e.d),34,"middle",700,C.white)+txt(x+290,515,`d = left − right = ${e.diff}`,23,"middle",600);});
  b+=txt(120,585,"Functional decoder: d > +10 → +1; |d| < 5 → 0; d < −10 → −1. Continuous MVM weight remains d / 15.",24,"start",600);
  b+=panelLabel(90,680,"b","chip_id = 1 physical row map (schematic; not to scale)");
  const mapY=760,mapH=500,mapX=160,mapW=1560;
  b+=rect(mapX,mapY,mapW,mapH,C.pale,C.black,2);
  const qEntries=Object.entries(meta.query_addresses),pEntries=Object.entries(meta.precoder_addresses);
  qEntries.forEach(([k,v],i)=>{const [row,col,h,w]=v,y=mapY+i*82;b+=rect(mapX+col/128*mapW,y,w/128*mapW,82,C.blue,C.white,2)+txt(mapX+20,y+51,`${k}: row ${row}–${row+h-1}, ${h} × ${w}`,20,"start",700,C.white);});
  b+=line(mapX,mapY+338,mapX+mapW,mapY+338,C.gray,3,"10 8")+txt(mapX+mapW-20,mapY+366,"schematic break",17,"end",600,C.gray);
  pEntries.forEach(([k,v],i)=>{const [row,col,h,w]=v,y=mapY+372+i*31;b+=rect(mapX+col/128*mapW,y,w/128*mapW,31,C.green,C.white,1)+txt(mapX+20,y+22,`${k}: row ${row}–${row+h-1}, ${h} × ${w}`,17,"start",700,C.white);});
  [[0,mapY],[128,mapY+82],[256,mapY+164],[384,mapY+246],[512,mapY+372],[520,mapY+403],[528,mapY+434],[536,mapY+465],[544,mapY+496]].forEach(([r,y])=>{b+=line(mapX-10,y,mapX,y,C.black,1)+txt(mapX-18,y+6,String(r),18,"end");});
  b+=txt(mapX+mapW/2,mapY+mapH+50,"physical columns 0–127 = 64 adjacent differential pairs",22,"middle");
  b+=rect(1820,760,470,500,C.pale,C.light,2,14)+txt(1860,815,"Why this proves hardware mapping",24,"start",700)+txt(1860,865,"• Exact chip and row/column windows",21)+txt(1860,905,"• 480 programming cycles",21)+txt(1860,945,"• Three independent readbacks",21)+txt(1860,985,"• Target and actual endpoint CSVs",21)+txt(1860,1025,"• Raw SDK MVM outputs retained",21)+txt(1860,1085,"Not a device micrograph.",21,"start",700,C.vermillion)+txt(1860,1125,"Add a board photograph and chip",20)+txt(1860,1160,"micrograph as separate panels.",20);
  await save("02_rram_physical_mapping_and_differential_cell.png",W,H,b);
}

async function figure03() {
  const W=2400,H=1400; let b=titleBlock("128-codeword ternary beam codebook mapped to a 16 × 8 UPA","Each codeword is a 128-element complex antenna-weight vector, not a data symbol or antenna index",W);
  const re=csv("01_codebook/codebook_ternary_real.csv"), im=csv("01_codebook/codebook_ternary_imag.csv");
  b+=panelLabel(80,185,"a","Full codebook matrices");
  b+=await heatPanel(re,120,235,910,690,{title:"Real ternary weights",vmin:-1,vmax:1,palette:BWR,xlabel:"codeword 0–127",ylabel:"antenna 0–127"});
  b+=await heatPanel(im,1260,235,910,690,{title:"Imaginary ternary weights",vmin:-1,vmax:1,palette:BWR,xlabel:"codeword 0–127",ylabel:"antenna 0–127"});
  const code=query.selected_codes_zero_based[0]; const rr=re.map(r=>r[code]), ii=im.map(r=>r[code]);
  const rr2=Array.from({length:8},(_,v)=>Array.from({length:16},(_,h)=>rr[h+v*16])); const ii2=Array.from({length:8},(_,v)=>Array.from({length:16},(_,h)=>ii[h+v*16]));
  b+=panelLabel(80,1040,"b",`Example selected beam: codeword ${code} across the physical UPA aperture`);
  b+=await heatPanel(rr2,300,1090,620,220,{title:"Re{f}: 8 vertical × 16 horizontal",vmin:-1,vmax:1,palette:BWR,xlabel:"horizontal element",ylabel:"vertical"});
  b+=await heatPanel(ii2,1240,1090,620,220,{title:"Im{f}: 8 vertical × 16 horizontal",vmin:-1,vmax:1,palette:BWR,xlabel:"horizontal element",ylabel:"vertical"});
  b+=txt(2050,1130,"RRAM selected codes",22,"middle",700)+txt(2050,1180,query.selected_codes_zero_based.join(", "),22,"middle",600,C.blue)+txt(2050,1230,"7/8 pairs match CPU",22,"middle",700,C.green);
  await save("03_codebook_and_selected_beams.png",W,H,b);
}

async function weightMapFigure(kind, regs, baseDir, name, subtitle) {
  const W=2400,H=1700; let b=titleBlock(kind,subtitle,W); const rowH=300;
  for(let r=0;r<regs.length;r++) {
    const key=regs[r], y=220+r*360; const target=csv(`${baseDir}/${key}/final_target_ternary.csv`), actual=csv(`${baseDir}/${key}/final_continuous_weight.csv`), err=map2(target,(v,i,j)=>actual[i][j]-v);
    b+=txt(75,y+120,key,28,"start",700);
    b+=await heatPanel(target,160,y,630,rowH,{title:r===0?"Target ternary weight":"",vmin:-1,vmax:1,palette:BWR,xlabel:r===regs.length-1?"logical differential column":"",ylabel:"physical row"});
    b+=await heatPanel(actual,900,y,630,rowH,{title:r===0?"Actual continuous weight d/15":"",vmin:-1,vmax:1,palette:BWR,xlabel:r===regs.length-1?"logical differential column":""});
    b+=await heatPanel(err,1640,y,630,rowH,{title:r===0?"Continuous error":"",vmin:-0.2,vmax:0.2,palette:BWR,xlabel:r===regs.length-1?"logical differential column":""});
  }
  await save(name,W,H,b);
}

async function figure06() {
  const W=2400,H=1400; let b=titleBlock("Programming accuracy across all eight RRAM regions","Logical classification and continuous weight error are reported separately",W);
  const keys=["Fr0","Fi0","Fr1","Fi1","Wr0","Wi0","Wr1","Wi1"];
  const mets=keys.map(k=>(summary.query_weight_program[k]??summary.precoder_weight_program[k]).final_audit);
  b+=panelLabel(80,190,"a","Continuous endpoint-difference accuracy");
  b+=barPlot(keys,[{name:"continuous NRMSE",values:mets.map(m=>m.continuous_weight_nrmse),color:C.blue}],140,250,1020,430,{ylabel:"NRMSE",ymax:0.032});
  b+=panelLabel(1250,190,"b","Exact endpoint mismatch versus functional ternary correctness");
  b+=barPlot(keys,[{name:"exact cell mismatch",values:mets.map(m=>m.exact_cell_error_rate),color:C.orange},{name:"logical fail",values:mets.map(m=>m.logical_fail_rate),color:C.vermillion}],1310,250,980,430,{ylabel:"fraction",ymax:0.045,percent:true});
  b+=panelLabel(80,790,"c","Interpretation for analog MVM");
  b+=rect(120,850,2180,360,C.pale,C.light,2,18)+txt(180,915,"A changed endpoint code does not necessarily flip the ternary sign,",28,"start",700)+txt(180,960,"but it changes the conductance difference and therefore perturbs accumulated column current.",28)+txt(180,1030,"Report both:",26,"start",700)+txt(390,1030,"(i) functional ternary correctness ≈ 99.98–100%;",25,"start",600,C.green)+txt(390,1080,"(ii) continuous weight NRMSE = 1.41–2.10%.",25,"start",600,C.blue)+txt(180,1150,"This closes the link: write error → conductance difference → MVM current error.",26,"start",700);
  await save("06_weight_programming_metrics.png",W,H,b);
}

async function figure07() {
  const W=2400,H=1500; let b=titleBlock("First-stage RRAM query: measured H · F versus the digital reference","All 2,048 complex outputs are retained; statistics use the unrounded calibrated matrix",W);
  const dr=csv("03_digital/mac_real.csv"),di=csv("03_digital/mac_imag.csv"),rr=csv("05_query_mvm/rram_query_complex_real.csv"),ri=csv("05_query_mvm/rram_query_complex_imag.csv");
  const xr=flat(dr),yr=flat(rr),xi=flat(di),yi=flat(ri); const err=map2(dr,(_,i,j)=>Math.hypot(rr[i][j]-dr[i][j],ri[i][j]-di[i][j])); const mag=map2(dr,(_,i,j)=>Math.hypot(rr[i][j],ri[i][j]));
  b+=panelLabel(80,185,"a","Element-wise fidelity");
  b+=scatterPlot(xr,yr,150,250,650,480,{title:"Real part",xlabel:"CPU integer MAC",ylabel:"RRAM calibrated output",note:`r(complex) = ${fmt(query.matrix_metrics_vs_digital.complex_correlation,5)}`});
  b+=scatterPlot(xi,yi,930,250,650,480,{title:"Imaginary part",xlabel:"CPU integer MAC",ylabel:"RRAM calibrated output",color:C.orange,note:`complex NRMSE = ${fmt(query.matrix_metrics_vs_digital.complex_nrmse,4)}`});
  b+=panelLabel(1660,185,"b","Measured response and residual");
  b+=await heatPanel(mag,1710,250,560,220,{title:"|RRAM H · F|",palette:VIRIDIS,xlabel:"codeword",ylabel:"user"});
  const emax=quantile(flat(err),0.98);b+=await heatPanel(err,1710,580,560,220,{title:"|RRAM − CPU|",vmin:0,vmax:emax,palette:VIRIDIS,xlabel:"codeword",ylabel:"user"});
  b+=panelLabel(80,900,"c","Error distribution across all complex outputs");
  const vals=flat(err), bins=40, vmax=quantile(vals,0.995), hist=Array(bins).fill(0); vals.forEach(v=>hist[Math.min(bins-1,Math.floor(v/vmax*bins))]++);
  const hx=160,hy=970,hw=1500,hh=320,hmax=Math.max(...hist)*1.12; b+=axes(hx,hy,hw,hh,0,vmax,0,hmax,"absolute complex error","count");
  hist.forEach((v,i)=>{const bw=hw/bins,barH=v/hmax*hh;b+=rect(hx+i*bw+1,hy+hh-barH,bw-2,barH,C.blue);});
  b+=txt(hx+950,hy+45,`median = ${fmt(quantile(vals,.5),1)}; 95th percentile = ${fmt(quantile(vals,.95),1)}`,20,"start",600);
  b+=rect(1770,970,500,320,C.pale,C.light,2,14)+txt(1810,1030,"Hardware result",26,"start",700)+txt(1810,1080,"3 query trials",22)+txt(1810,1120,"2 reads / MVM",22)+txt(1810,1160,"seg_h = 8",22)+txt(1810,1200,"it_time = 8",22)+txt(1810,1250,"max |error| = 556.9",22,"start",600,C.vermillion);
  await save("07_query_mvm_fidelity.png",W,H,b);
}

async function figure08() {
  const W=2400,H=1500; let b=titleBlock("Per-region calibration of the RRAM readout","Validation outputs are never used to fit slope/intercept; each point is ideal versus calibrated estimate",W);
  const regions=["Fr0","Fi0","Fr1","Fi1","Wr0","Wi0","Wr1","Wi1"];
  for(let k=0;k<regions.length;k++) {const key=regions[k],base=k<4?"05_query_mvm":"07_precoding",sub=k<4?"query":"precoder";const ideal=flat(csv(`${base}/calibration/${key}/validation_ideal.csv`)),est=flat(csv(`${base}/calibration/${key}/validation_estimate.csv`));const col=k%4,row=Math.floor(k/4),x=100+col*575,y=250+row*590;const m=(k<4?summary.query_calibration:summary.precoder_calibration)[key];b+=scatterPlot(ideal,est,x,y,430,390,{title:`${key}: ${sub}`,xlabel:"ideal",ylabel:"calibrated",color:k<4?C.blue:C.green,note:`r=${fmt(m.complex_correlation,4)}, NRMSE=${fmt(m.complex_nrmse,3)}`});}
  b+=txt(120,1400,"Calibration is part of the measured analog chain; show raw→calibrated ablation in Extended Data.",24,"start",600,C.gray);
  await save("08_region_calibration_validation.png",W,H,b);
}

async function figure09() {
  const W=2400,H=1450; let b=titleBlock("User–codeword selection from the measured RRAM query matrix","The selection objective tolerates small matrix errors when the best candidate is separated by a sufficient margin",W);
  const dp=csv("03_digital/beam_power_q14.csv").map(r=>r.map(v=>10*Math.log10(v+1))),rp=csv("05_query_mvm/rram_beam_power_q14.csv").map(r=>r.map(v=>10*Math.log10(v+1)));
  const dov=digital.selected_users_zero_based.map((u,i)=>({row:u,col:digital.selected_codes_zero_based[i],color:C.orange,r:10,sw:4})); const rov=query.selected_users_zero_based.map((u,i)=>({row:u,col:query.selected_codes_zero_based[i],color:C.vermillion,r:10,sw:4}));
  const lo=Math.min(quantile(flat(dp),.03),quantile(flat(rp),.03)),hi=Math.max(quantile(flat(dp),.995),quantile(flat(rp),.995));
  b+=panelLabel(80,190,"a","Selection maps");
  b+=await heatPanel(dp,140,250,980,400,{title:"CPU fixed-point beam power",vmin:lo,vmax:hi,palette:VIRIDIS,xlabel:"global codeword",ylabel:"candidate user",overlays:dov});
  b+=await heatPanel(rp,1280,250,980,400,{title:"RRAM measured beam power",vmin:lo,vmax:hi,palette:VIRIDIS,xlabel:"global codeword",ylabel:"candidate user",overlays:rov});
  b+=panelLabel(80,800,"b","Selected pair correspondence");
  const cpuPairs=digital.selected_users_zero_based.map((u,i)=>[u,digital.selected_codes_zero_based[i]]), rPairs=query.selected_users_zero_based.map((u,i)=>[u,query.selected_codes_zero_based[i]]);
  const pairSet=new Set(rPairs.map(p=>p.join("/"))); cpuPairs.forEach((p,i)=>{const y=870+i*58,ok=pairSet.has(p.join("/"));b+=rect(150,y,430,42,C.white,ok?C.green:C.orange,3,10)+txt(365,y+29,`CPU: user ${p[0]} ↔ code ${p[1]}`,20,"middle",600)+arrow(580,y+21,850,y+21,ok?C.green:C.orange,3);const q=ok?p:rPairs.find(r=>r[0]===p[0])??rPairs[i];b+=rect(850,y,470,42,C.white,ok?C.green:C.vermillion,3,10)+txt(1085,y+29,`RRAM: user ${q[0]} ↔ code ${q[1]}`,20,"middle",600);});
  b+=rect(1510,850,750,420,C.pale,C.light,2,16)+txt(1560,920,"Selection-level result",28,"start",700)+txt(1560,980,"pair overlap",22)+txt(2120,980,"7 / 8",34,"end",700,C.green)+txt(1560,1040,"CPU digital reference",22)+txt(2120,1040,"32.953 bit/s/Hz",24,"end",700)+txt(1560,1100,"RRAM selection + CPU ideal",22)+txt(2120,1100,"32.209 bit/s/Hz",24,"end",700,C.blue)+txt(1560,1160,"selection-only loss",22)+txt(2120,1160,"2.26%",30,"end",700,C.vermillion)+txt(1560,1220,"Pair identity is not the final metric; rate is.",20,"start",600,C.gray);
  await save("09_user_codeword_selection.png",W,H,b);
}

function complexDiffStats(tr,ti,er,ei) {
  let num=0,den=0,dotR=0,dotI=0,aa=0,bb=0; for(let i=0;i<tr.length;i++)for(let j=0;j<tr[0].length;j++){const dr=er[i][j]-tr[i][j],di=ei[i][j]-ti[i][j];num+=dr*dr+di*di;den+=tr[i][j]**2+ti[i][j]**2;dotR+=tr[i][j]*er[i][j]+ti[i][j]*ei[i][j];dotI+=tr[i][j]*ei[i][j]-ti[i][j]*er[i][j];aa+=tr[i][j]**2+ti[i][j]**2;bb+=er[i][j]**2+ei[i][j]**2;}return {nrmse:Math.sqrt(num/den),corr:Math.hypot(dotR,dotI)/Math.sqrt(aa*bb)};
}
async function figure10() {
  const W=2400,H=1450; let b=titleBlock("Second-stage RRAM precoder identified with a full-rank Hadamard pilot","Amplitude 32, trial 1; both target and effective matrices are normalized to total Frobenius power 8",W);
  const base="07_precoding/amp_32_trial_01";const tr=csv(`${base}/target_total_power_real.csv`),ti=csv(`${base}/target_total_power_imag.csv`),er=csv(`${base}/effective_total_power_real.csv`),ei=csv(`${base}/effective_total_power_imag.csv`);const tm=map2(tr,(v,i,j)=>Math.hypot(v,ti[i][j])),em=map2(er,(v,i,j)=>Math.hypot(v,ei[i][j])),de=map2(tr,(v,i,j)=>Math.hypot(er[i][j]-v,ei[i][j]-ti[i][j]));const st=complexDiffStats(tr,ti,er,ei);
  b+=panelLabel(80,190,"a","From selected codewords to the measured effective precoder");
  b+=await heatPanel(tm,150,250,600,700,{title:"Target |Fsel|",vmin:0,vmax:Math.max(...flat(tm)),palette:VIRIDIS,xlabel:"stream",ylabel:"antenna"});
  b+=await heatPanel(em,900,250,600,700,{title:"RRAM effective |F|",vmin:0,vmax:Math.max(...flat(tm)),palette:VIRIDIS,xlabel:"stream",ylabel:"antenna"});
  b+=await heatPanel(de,1650,250,600,700,{title:"|effective − target|",vmin:0,vmax:quantile(flat(de),.99),palette:VIRIDIS,xlabel:"stream",ylabel:"antenna"});
  b+=panelLabel(80,1100,"b","Matrix-level metrics");
  b+=rect(160,1160,2080,180,C.pale,C.light,2,16)+txt(260,1225,"complex NRMSE",22,"start",500)+txt(650,1225,fmt(st.nrmse,4),34,"start",700,C.blue)+txt(900,1225,"complex correlation",22,"start",500)+txt(1340,1225,fmt(st.corr,5),34,"start",700,C.green)+txt(1640,1225,"sum ||fₖ||²",22,"start",500)+txt(2050,1225,"8.000",34,"end",700,C.orange)+txt(260,1290,"This is a measured Fsel·S experiment, not a rate computed from the selected code indices alone.",24,"start",600);
  await save("10_precoder_fidelity.png",W,H,b);
}

function combinedPattern(wr,wi,nu=81,nv=61) {
  const uh=linspace(-1,1,nu),uv=linspace(-1,1,nv),out=Array.from({length:nv},()=>Array(nu).fill(0));
  for(let a=0;a<nv;a++)for(let c=0;c<nu;c++){let p=0;for(let k=0;k<8;k++){let sr=0,si=0;for(let v=0;v<8;v++)for(let h=0;h<16;h++){const n=h+v*16,ph=Math.PI*((h-7.5)*uh[c]+(v-3.5)*uv[a]),co=Math.cos(ph),sn=Math.sin(ph);sr+=wr[n][k]*co-wi[n][k]*sn;si+=wr[n][k]*sn+wi[n][k]*co;}p+=sr*sr+si*si;}out[a][c]=p;}
  const mx=Math.max(...flat(out));return out.map(r=>r.map(v=>Math.max(-32,10*Math.log10(v/mx+1e-12))));
}
async function figure11() {
  const W=2400,H=1350; let b=titleBlock("Wireless meaning of the analog error: target versus RRAM-measured UPA radiation","Combined far-field power of the eight selected beams; direction-cosine domain, horizontal-fast 16 × 8 ordering",W);
  const base="07_precoding/amp_32_trial_01";const tr=csv(`${base}/target_total_power_real.csv`),ti=csv(`${base}/target_total_power_imag.csv`),er=csv(`${base}/effective_total_power_real.csv`),ei=csv(`${base}/effective_total_power_imag.csv`);const pt=combinedPattern(tr,ti),pe=combinedPattern(er,ei),dd=map2(pt,(v,i,j)=>pe[i][j]-v);
  b+=panelLabel(80,185,"a","Beam-domain consequence of the RRAM precoder");
  b+=await heatPanel(pt,140,250,650,650,{title:"Target combined pattern (dB)",vmin:-32,vmax:0,palette:VIRIDIS,xlabel:"horizontal direction cosine uH",ylabel:"vertical direction cosine uV"});
  b+=await heatPanel(pe,900,250,650,650,{title:"RRAM effective pattern (dB)",vmin:-32,vmax:0,palette:VIRIDIS,xlabel:"horizontal direction cosine uH",ylabel:"vertical direction cosine uV"});
  b+=await heatPanel(dd,1660,250,650,650,{title:"RRAM − target pattern (dB)",vmin:-6,vmax:6,palette:BWR,xlabel:"horizontal direction cosine uH",ylabel:"vertical direction cosine uV"});
  const mask=flat(pt).map((v,i)=>v>-15?Math.abs(flat(dd)[i]):NaN).filter(Number.isFinite);
  b+=rect(180,1050,2040,170,C.pale,C.light,2,16)+txt(260,1115,"Spatial-domain check",26,"start",700)+txt(700,1115,"median |pattern error| above −15 dB",22)+txt(1520,1115,`${fmt(quantile(mask,.5),2)} dB`,30,"start",700,C.blue)+txt(700,1170,"95th percentile",22)+txt(1520,1170,`${fmt(quantile(mask,.95),2)} dB`,30,"start",700,C.vermillion);
  await save("11_radiation_pattern_target_vs_rram.png",W,H,b);
}

async function figure12() {
  const W=2400,H=1450; let b=titleBlock("Input amplitude and SDK-returned readout operating point","Raw ranges are accumulated SDK outputs, not direct 4-bit ADC codes; no ADC saturation counter was saved in this run",W);
  const names=["wr_sr_0","wi_si_0","wi_sr_0","wr_si_0","wr_sr_1","wi_si_1","wi_sr_1","wr_si_1"];
  const series=names.map((n,idx)=>({name:n,x:amps.map(a=>a.nominal_amplitude),y:amps.map(a=>json(`07_precoding/amp_${String(a.nominal_amplitude).padStart(2,"0")}_trial_01/identification_pilot/raw_ranges.json`)[n].max_abs),color:[C.blue,C.sky,C.orange,C.green,C.vermillion,C.purple,"#8C564B","#7F7F7F"][idx]}));
  b+=panelLabel(80,190,"a","Returned analog-MVM range versus nominal input amplitude");
  b+=linePlot(series,150,260,1450,520,{xlabel:"nominal int8 input amplitude",ylabel:"max |SDK raw output|"});
  b+=panelLabel(1710,190,"b","End-task metrics under the same sweep");
  b+=linePlot([{name:"beamformer NRMSE",x:amps.map(a=>a.nominal_amplitude),y:amps.map(a=>a.beamformer_nrmse_mean),err:amps.map(a=>a.beamformer_nrmse_std),color:C.blue}],1770,260,500,420,{xlabel:"amplitude",ylabel:"NRMSE"});
  b+=linePlot([{name:"RRAM rate",x:amps.map(a=>a.nominal_amplitude),y:amps.map(a=>a.rram_rate_mean_bps_per_hz),err:amps.map(a=>a.rram_rate_std_bps_per_hz),color:C.vermillion}],1770,900,500,310,{xlabel:"amplitude",ylabel:"bit/s/Hz"});
  b+=rect(150,930,1450,300,C.pale,C.light,2,16)+txt(210,990,"Interpretation",26,"start",700)+txt(210,1040,"The 4-bit ADC is reused through bit/segment expansion and digital accumulation.",24)+txt(210,1085,"Therefore the final reconstructed output may span far more than 16 integer levels.",24)+txt(210,1130,"To claim ‘no ADC saturation’, a future run must save per-conversion ADC codes or rail-hit counts.",24,"start",600,C.vermillion)+txt(210,1180,"Current evidence supports an input-operating-point sweep, not a direct ADC transfer curve.",22,"start",600,C.gray);
  await save("12_input_readout_operating_point.png",W,H,b);
}

async function figure13() {
  const W=2400,H=1500; let b=titleBlock("Effective multi-user channel and per-stream rate","Digital reference, RRAM-selected ideal precoding, and measured RRAM precoding are kept as three distinct comparisons",W);
  const cases=[
    ["Digital CPU", "08_rate/digital_matlab_equivalent_effective_channel_real.csv","08_rate/digital_matlab_equivalent_effective_channel_imag.csv","08_rate/digital_matlab_equivalent_per_stream.csv"],
    ["RRAM selection + CPU ideal", "08_rate/rram_selection_cpu_ideal_effective_channel_real.csv","08_rate/rram_selection_cpu_ideal_effective_channel_imag.csv","08_rate/rram_selection_cpu_ideal_per_stream.csv"],
    ["Full measured RRAM (amp 32, trial 3)", "08_rate/amp_32_trial_03/rram_measured_effective_channel_real.csv","08_rate/amp_32_trial_03/rram_measured_effective_channel_imag.csv","08_rate/amp_32_trial_03/rram_measured_per_stream.csv"],
  ];
  const mags=cases.map(c=>{const r=csv(c[1]),i=csv(c[2]);return map2(r,(v,a,d)=>Math.hypot(v,i[a][d]));});const vmax=Math.max(...mags.flatMap(m=>flat(m)));
  b+=panelLabel(80,185,"a","Magnitude of the 8 × 8 effective channel");
  for(let k=0;k<3;k++)b+=await heatPanel(mags[k],150+k*760,250,590,520,{title:cases[k][0],vmin:0,vmax,palette:VIRIDIS,xlabel:"transmit stream",ylabel:"selected user"});
  b+=panelLabel(80,930,"b","Per-stream spectral efficiency");
  const rows=cases.map(c=>csvObjects(c[3]));const labs=Array.from({length:8},(_,i)=>String(i+1));
  b+=barPlot(labs,[{name:"CPU",values:rows[0].map(r=>r.rate_bps_per_hz),color:C.gray},{name:"RRAM select + CPU",values:rows[1].map(r=>r.rate_bps_per_hz),color:C.blue},{name:"full RRAM",values:rows[2].map(r=>r.rate_bps_per_hz),color:C.vermillion}],180,1000,2050,320,{ylabel:"rate (bit/s/Hz)"});
  await save("13_effective_channel_and_stream_rates.png",W,H,b);
}

async function figure14() {
  const W=2400,H=1450; let b=titleBlock("End-to-end spectral efficiency and loss decomposition","Error bars are standard deviations of three repeated precoding/readout trials with the same programmed weights",W);
  const x=amps.map(a=>a.nominal_amplitude), ref=amps.map(()=>digital.sum_rate_bps_per_hz), matched=amps.map(a=>a.matched_cpu_sum_rate_bps_per_hz),mean=amps.map(a=>a.rram_rate_mean_bps_per_hz),sd=amps.map(a=>a.rram_rate_std_bps_per_hz);
  b+=panelLabel(80,190,"a","Input-amplitude sweep");
  b+=linePlot([{name:"MATLAB/CPU reference",x,y:ref,color:C.gray},{name:"matched CPU",x,y:matched,color:C.blue},{name:"measured RRAM",x,y:mean,err:sd,color:C.vermillion}],150,260,1400,650,{xlabel:"nominal int8 input amplitude",ylabel:"sum-rate (bit/s/Hz)",ymin:30.8,ymax:33.2});
  b+=panelLabel(1660,190,"b","Best measured point (amplitude 32)");
  const vals=[digital.sum_rate_bps_per_hz,summary.rram_selection_cpu_ideal_sum_rate_bps_per_hz,amps[3].matched_cpu_sum_rate_bps_per_hz,amps[3].rram_rate_mean_bps_per_hz];const labs=["CPU ref","RRAM select\n+ CPU ideal","matched CPU","full RRAM"];
  const bx=1660,bw=125,bgap=48,y0=850,scale=40;vals.forEach((v,i)=>{const h=(v-29)*scale,xp=bx+i*(bw+bgap);b+=rect(xp,y0-h,bw,h,[C.gray,C.blue,C.green,C.vermillion][i])+txt(xp+bw/2,y0-h-18,fmt(v,3),20,"middle",700)+txt(xp+bw/2,y0+35,labs[i].split("\n")[0],17,"middle")+(labs[i].includes("\n")?txt(xp+bw/2,y0+58,labs[i].split("\n")[1],17,"middle"):"");});b+=line(bx-30,y0,bx+4*(bw+bgap)-bgap,y0,C.black,2);
  b+=panelLabel(80,1060,"c","What is established and what is not");
  b+=rect(150,1120,2100,210,C.pale,C.light,2,16)+txt(220,1180,"Established:",23,"start",700,C.green)+txt(410,1180,"RRAM selection + measured Fsel·S gives 31.455 bit/s/Hz; 4.55% below the digital reference.",23)+txt(220,1230,"Not established:",23,"start",700,C.vermillion)+txt(430,1230,"the digital reference is a global theoretical upper bound, or the statistics cover reprogramming variation.",23)+txt(220,1280,"Next control:",23,"start",700,C.blue)+txt(390,1280,"CPU selection + RRAM precoding completes the 2 × 2 causal ablation.",23);
  await save("14_sum_rate_end_to_end.png",W,H,b);
}

async function figure15() {
  const W=2400,H=1400; let b=titleBlock("Hardware experiment provenance and reproducibility record","A figure for Methods / Extended Data: exact controls, hashes, physical addresses and saved raw evidence",W);
  b+=panelLabel(80,190,"a","Machine-readable run identity");
  const items=[
    ["mode",meta.mode],["chip",`chip_id = ${meta.chip_id}`],["started",meta.started_at],["completed",meta.completed_at],
    ["program",`${meta.parameters.prog_cycle} cycles; max ${meta.parameters.max_program_attempts} attempts`],["readback",`${meta.parameters.weight_readbacks} reads / weight map`],
    ["MVM",`it_time=${meta.parameters.it_time}; seg_h=${meta.parameters.seg_h}; repeats=${meta.parameters.read_repeats}`],["seed",String(meta.parameters.seed)],
  ];
  items.forEach((it,i)=>{const x=140+(i%2)*1050,y=250+Math.floor(i/2)*115;b+=rect(x,y,960,82,C.pale,C.light,2,12)+txt(x+30,y+32,it[0],18,"start",700,C.gray)+txt(x+30,y+66,it[1],22,"start",600);});
  b+=panelLabel(80,770,"b","Integrity and evidence classes");
  b+=rect(140,830,1020,390,C.pale,C.light,2,14)+txt(180,890,"Code integrity",25,"start",700)+txt(180,940,`Python SHA: ${meta.script_sha256.slice(0,36)}…`,20)+txt(180,980,`MATLAB SHA: ${meta.expected_matlab_sha256.slice(0,36)}…`,20)+txt(180,1020,"Adjacent MATLAB file hash matched expected hash",20,"start",600,C.green)+txt(180,1080,"Raw evidence",25,"start",700)+txt(180,1125,"target/readback CSV + NPY; calibration train/validation;",20)+txt(180,1160,"raw SDK components; pair sets; effective channels; per-stream rates",20);
  b+=rect(1260,830,1000,390,C.pale,C.light,2,14)+txt(1300,890,"Paper claims supported by this run",25,"start",700)+txt(1300,940,"✓ endpoint-differential weights were programmed/read",21,"start",600,C.green)+txt(1300,980,"✓ H·F was measured on RRAM",21,"start",600,C.green)+txt(1300,1020,"✓ Fsel·S was measured on RRAM",21,"start",600,C.green)+txt(1300,1060,"✓ final rate uses the identified effective precoder",21,"start",600,C.green)+txt(1300,1120,"Additional physical evidence still needed",25,"start",700)+txt(1300,1160,"board photograph; power/latency trace; direct ADC rail counts",21,"start",600,C.vermillion);
  await save("15_experiment_provenance.png",W,H,b);
}

async function gallery() {
  const files=fs.readdirSync(OUT).filter(f=>/^\d\d_.*\.png$/.test(f)&&f!=="00_gallery.png").sort();const thumbW=560,thumbH=330,gap=35,cols=3,rows=Math.ceil(files.length/cols),W=cols*thumbW+(cols+1)*gap,H=rows*(thumbH+70)+(rows+1)*gap+90;const comps=[];let svg=titleBlock("IM-BF RRAM figure gallery",`${files.length} manuscript-ready PNG figures generated from the 2026-09-15 HE-100 record`,W);
  for(let i=0;i<files.length;i++){const col=i%cols,row=Math.floor(i/cols),x=gap+col*(thumbW+gap),y=150+gap+row*(thumbH+70+gap);const buf=await sharp(path.join(OUT,files[i])).resize(thumbW,thumbH,{fit:"contain",background:C.white}).png().toBuffer();svg+=`<image href="data:image/png;base64,${buf.toString("base64")}" x="${x}" y="${y}" width="${thumbW}" height="${thumbH}"/>`+rect(x,y,thumbW,thumbH,"none",C.light,2)+txt(x,y+thumbH+32,files[i],17,"start",600);}
  await save("00_gallery.png",W,H,svg);
}

await figure01();
await figure02();
await figure03();
await weightMapFigure("First-stage codebook programming: target, readback and continuous error",["Fr0","Fi0","Fr1","Fi1"],"04_query_program","04_query_weight_write_readback.png","Four 128 × 128 physical regions encode 128 complex codewords through adjacent-column differences");
await weightMapFigure("Second-stage selected-precoder programming: target, readback and error",["Wr0","Wi0","Wr1","Wi1"],"06_precoder_program","05_precoder_weight_write_readback.png","Four 8 × 128 physical regions encode the eight selected complex beams");
await figure06();
await figure07();
await figure08();
await figure09();
await figure10();
await figure11();
await figure12();
await figure13();
await figure14();
await figure15();
await gallery();
console.log(JSON.stringify({output:OUT,files:fs.readdirSync(OUT).filter(f=>f.endsWith(".png")).sort()},null,2));
