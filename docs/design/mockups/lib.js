const {H,by,EL}=require('./heroes');
const fs=require('fs');
const I={ // line icons, 24 grid
 undo:'M9 7 L4 12 L9 17 M4 12 H15 A5 5 0 0 1 15 22 H12',search:'M10.5 4 a6.5 6.5 0 1 0 0 13 a6.5 6.5 0 1 0 0 -13 M15.5 15.5 L21 21',
 shield:'M12 3 L20 6 V12 C20 17 16 20 12 21.5 C8 20 4 17 4 12 V6Z',ban:'M12 3 a9 9 0 1 0 0 18 a9 9 0 1 0 0 -18 M5.6 5.6 L18.4 18.4',
 check:'M4 12.5 L9.5 18 L20 6.5',cross:'M6 6 L18 18 M18 6 L6 18',help:'M9 9 a3 3 0 1 1 4.2 2.8 C12.4 12.4 12 13 12 14 M12 17.4 V17.6',
 file:'M6 3 H14 L19 8 V21 H6Z M14 3 V8 H19',hand:'M8 12 V5 a1.6 1.6 0 0 1 3.2 0 V10 a1.6 1.6 0 0 1 3.2 0 V11 a1.6 1.6 0 0 1 3.2 0 V15 C17.6 19 15.5 21 12.5 21 C9.5 21 8 19.5 6.6 17 L4.6 13.4 a1.5 1.5 0 0 1 2.6 -1.4 L8 13',
 right:'M9 5 L16 12 L9 19',down:'M5 9 L12 16 L19 9',plus:'M12 5 V19 M5 12 H19',refresh:'M20 11 A8 8 0 0 0 5.5 7.5 L4 9 M4 4 V9 H9 M4 13 A8 8 0 0 0 18.5 16.5 L20 15 M20 20 V15 H15',
 bolt:'M13 2 L5 13.5 H11 L10 22 L19 9.5 H13Z',eye:'M2.5 12 C6 6 18 6 21.5 12 C18 18 6 18 2.5 12Z M12 9.2 a2.8 2.8 0 1 0 0 5.6 a2.8 2.8 0 1 0 0 -5.6',
 target:'M12 4 a8 8 0 1 0 0 16 a8 8 0 1 0 0 -16 M12 1.5 V7 M12 17 V22.5 M1.5 12 H7 M17 12 H22.5',warn:'M12 3.5 L22 20.5 H2Z M12 10 V14.5 M12 17.3 V17.6',
 book:'M4 5 C7 4 10 4.5 12 6 C14 4.5 17 4 20 5 V19 C17 18 14 18.5 12 20 C10 18.5 7 18 4 19Z M12 6 V20',user:'M12 4 a4 4 0 1 0 0 8 a4 4 0 1 0 0 -8 M4 21 C5 16 8 14.5 12 14.5 C16 14.5 19 16 20 21',
 save:'M12 3 V15 M7 10.5 L12 15.5 L17 10.5 M4 17 V21 H20 V17',sun:'M12 8 a4 4 0 1 0 0 8 a4 4 0 1 0 0 -8 M12 2 V5 M12 19 V22 M2 12 H5 M19 12 H22',play:'M7 4 L20 12 L7 20Z',
 sword:'M19.5 3 L20.5 4 L10 15.5 L8.5 14Z M6 12 L12 18 M8 16 L4 20',scale:'M12 4 V20 M7 20 H17 M4 7 H20 M4 7 L1.8 13 H6.2Z M20 7 L17.8 13 H22.2Z',lock:'M6 11 H18 V20 H6Z M8.5 11 V8 a3.5 3.5 0 0 1 7 0 V11',back:'M15 5 L8 12 L15 19',
 fist:'M5 12 L12 5 L14 7 M12 5 V12 M19 12 L12 19 L10 17 M12 19 V12',mix:'M4 7 H8 L16 17 H20 M17 14 L20 17 L17 20 M4 17 H8 L16 7 H20 M17 4 L20 7 L17 10',half:'M12 3 a9 9 0 1 0 0 18 a9 9 0 1 0 0 -18 M12 3 V21',note:'M4 20 L5 15.5 L16 4.5 L19.5 8 L8.5 19Z'};
const ic=(n,s=22,c='currentColor',w=1.8)=>`<svg class="ic" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"><path d="${I[n]}"/></svg>`;
const n=id=>by[id].name;
// A place in a team is a hexagon, as in the logo.
const HP='50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%';
const hex=(id,w,o={})=>{const h=w*1.12,c=o.c||'var(--line2)',b=o.b||3;
 return `<span class="hex ${o.cls||''}" style="width:${w}px;height:${h}px"><i style="background:${c}"></i><b style="inset:${b}px">${id?`<img src="h/${id}_f.svg">`:`<em style="font-size:${w*.34}px">${o.t||''}</em>`}</b>${o.x?`<svg class="hx" viewBox="0 0 100 112"><path d="M22 92 L78 20" stroke="#c4606a" stroke-width="8" stroke-linecap="round"/></svg>`:''}${o.sh?`<u class="shd" style="color:${o.shc||'var(--gold)'}">${ic('shield',Math.max(18,w*.25),'currentColor',2)}</u>`:''}${o.k?`<u class="kk">${o.k}</u>`:''}</span>`};
const card=(id,cls='',inner='',style='')=>`<div class="card ${cls}" style="${style}"><img src="h/${id}.svg">${inner}</div>`;
const top=(on,o={})=>`<header class="top"><div class="brand"><img src="logo.svg"><span>DRAFTIQ<sup>E7</sup></span></div>
<nav>${['Home','Heroes','Meta','Settings'].map(t=>`<a class="${t===on?'on':''}">${t}</a>`).join('')}</nav><div class="sp"></div>
${on==='Home'||o.nodraft?'':`<a class="btn gold sm">Start draft</a>`}<a class="helpb">${ic('help',22)} Help</a></header>`;
const CSS=`
:root{--bg:#0e0e11;--sf:#18171e;--sf2:#201f28;--line:#2b2933;--line2:#484452;--tx:#f0ece3;--mu:#aea8b6;--gold:#d8b24a;--gold2:#ecca6c;--vio:#9d82d6;--vio2:#bda6ee;--red:#c4606a}
*{box-sizing:border-box;margin:0;padding:0}
body{font:400 18px/1.45 'Segoe UI',Inter,sans-serif;color:var(--tx);background:radial-gradient(120% 70% at 50% -8%,#241d34 0,#17141f 32%,#111016 62%,#0c0c0f 100%);overflow:hidden;position:relative;width:100vw;height:100vh}
.ic{flex:none;display:block}
.ser{font-family:'Palatino Linotype',Caladea,serif;font-weight:700;letter-spacing:-.2px}
h1{font:700 46px/1.12 'Palatino Linotype',Caladea,serif;letter-spacing:-.4px}
h2{font:600 24px/1.25 'Segoe UI',Inter,sans-serif;letter-spacing:-.2px}
.mu{color:var(--mu)} .go{color:var(--gold2)} .vi{color:var(--vio2)} .s{font-size:16px} .xs{font-size:15px} .l{font-size:21px} .b{font-weight:600}
.top{height:84px;display:flex;align-items:center;gap:14px;padding:0 40px;position:relative;z-index:5}
.brand{display:flex;align-items:center;gap:12px;font-weight:700;font-size:21px;color:var(--gold);letter-spacing:.4px}.brand img{width:40px}.brand sup{font-size:12px;vertical-align:7px;line-height:0}
nav{display:flex;margin-left:26px;gap:4px}nav a{padding:10px 18px;color:var(--mu);font-size:19px;font-weight:500;position:relative}nav a.on{color:var(--tx);font-weight:600}nav a.on:after{content:'';position:absolute;left:18px;right:18px;bottom:2px;height:3px;border-radius:2px;background:var(--gold)}
.sp{flex:1}.helpb{display:flex;gap:6px;align-items:center;color:var(--mu);font-size:18px;padding:8px 6px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:12px;height:60px;padding:0 28px;border-radius:12px;background:var(--sf2);border:1px solid #3a3744;font-weight:600;font-size:20px;white-space:nowrap}
.btn.gold{background:linear-gradient(#e6c464,#cfa63d);border-color:#e6c464;color:#171307}.btn.sm{height:46px;font-size:18px;padding:0 20px;border-radius:10px}.btn.big{height:92px;font-size:30px;padding:0 56px;border-radius:16px}
.btn.line{background:none}
.hex{position:relative;display:inline-block;flex:none}.hex i,.hex b{position:absolute;inset:0;clip-path:polygon(${HP})}.hex b{background:#1a1822;display:grid;place-items:center;overflow:hidden}.hex img{width:100%;height:100%;object-fit:cover;display:block}.hex em{font-style:normal;color:#8d8698;font-weight:600}
.hex.out img{filter:grayscale(1) brightness(.55)}.hex .hx{position:absolute;inset:0;width:100%;height:100%}.hex .shd{position:absolute;left:50%;bottom:-8px;transform:translateX(-50%);background:#14121a;border-radius:50%;padding:4px;text-decoration:none}
.hex .kk{position:absolute;left:50%;bottom:-13px;transform:translateX(-50%);text-decoration:none;font-weight:700;font-size:15px;background:#14121a;border:1px solid currentColor;border-radius:20px;padding:1px 11px;white-space:nowrap}
.card{position:relative;border-radius:14px;overflow:hidden;background:var(--sf);border:1px solid var(--line)}.card>img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:50% 0}
.fade{position:absolute;left:0;right:0;bottom:0}
.row{display:flex;align-items:center}.col{display:flex;flex-direction:column}
.link{color:var(--tx);border-bottom:2px solid #6b5a2c;padding-bottom:1px}
.field{height:68px;border-radius:14px;background:#0b0b0e;border:1px solid #46424f;display:flex;align-items:center;gap:16px;padding:0 24px;color:var(--mu);font-size:21px}
.rule{height:1px;background:var(--line)}
.abs{position:absolute}
.dot{width:11px;height:11px;border-radius:50%;display:inline-block}
`;
const page=(name,w,h,body,css='')=>{fs.writeFileSync(name+'.html',`<!doctype html><meta charset=utf8><style>${CSS}${css}</style><body>${body}</body>`);return {name,w,h}};
module.exports={H,by,EL,ic,n,hex,card,top,page};
