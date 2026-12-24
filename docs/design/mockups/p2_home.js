const {ic,hex,page,n,top}=require('./lib');
const css=`.stage{position:relative;overflow:hidden}.stage img{position:absolute}.stage .m{position:absolute;inset:0;-webkit-mask-image:linear-gradient(#000 40%,transparent 72%)}
.chips{display:flex;gap:34px;font-size:21px}.res{width:92px;flex:none;font-weight:700;font-size:22px;display:flex;gap:8px;align-items:center}
.gm{display:flex;align-items:center;gap:24px;padding:22px 0;border-top:1px solid var(--line)}.ask{border-radius:18px;background:#1f1a2c;border:1px solid #4a3d6c;display:flex;align-items:center;gap:22px;padding:24px 30px}`;
const D=[['W',['maelis','brannoch','oriane','ysmere','kestrin'],['corvane','thessaly','harrow','quill','ferrow'],'Good draft','Today'],['L',['rooke','maelis','kestrin','tamsin','ilvane'],['vesk','corvane','morrow','nhalia','ferrow'],'Wrong ban: Vesk was the danger','Today'],['W',['brannoch','ilvane','oriane','tollan','maelis'],['thessaly','halvard','quill','rooke','vesk'],'Good draft','Yesterday'],['L',['ysmere','kestrin','brannoch','maelis','tollan'],['harrow','morrow','tamsin','corvane','nhalia'],'Good draft, played badly','Yesterday']];
const faces=(l,c,w)=>`<span class="row" style="gap:${w>60?5:3}px">${l.map(i=>hex(i,w,{c,b:2})).join('')}</span>`;
const game=([r,a,b,t,d],w,v)=>`<div class="gm"><span class="res" style="color:${r==='W'?'var(--gold2)':'#d98a92'}">${ic(r==='W'?'check':'cross',22,'currentColor',2.6)}${r==='W'?'Won':'Lost'}</span>${faces(a,'#8a6a1f',w)}<span class="mu s">vs</span>${faces(b,'#5c4b86',w)}${v?`<span class="sp"></span><span class="mu s" style="width:78px;text-align:right">${d}</span>`:`<span style="font-size:19px;flex:1;margin-left:10px">${t}</span><span class="mu s">${d}</span>`}</div>`;
const chips=`<div class="chips"><a class="link">45 heroes ready</a><a class="link">Master</a><a class="link">Balanced, Hit back</a></div>`;
const fig=(id,l,t,w,z)=>`<img src="h/${id}_c.svg" style="left:${l}px;top:${t}px;width:${w}px;z-index:${z}">`;
const ask=`<div class="ask">${hex('morrow',64,{c:'var(--vio)',b:2})}<div style="flex:1"><div class="l b">How did your last draft end?</div><div class="mu">Against Morrow and Nhalia, 20 minutes ago</div></div><a class="btn">Won</a><a class="btn">Lost</a></div>`;
const fresh=`<div class="row mu s" style="gap:10px">${ic('check',20)} Heroes and match results are from today, 10:12</div>`;
module.exports=[
page('02_home_1080x1920',1080,1920,`${top('Home')}
<div class="stage" style="height:1000px;margin-top:-84px"><div class="m">${fig('kestrin',-90,110,500,1)}${fig('ysmere',640,110,520,1)}${fig('brannoch',90,60,520,2)}${fig('oriane',470,70,500,2)}${fig('maelis',240,70,600,3)}</div>
<div class="col" style="position:absolute;z-index:5;left:0;right:0;bottom:0;align-items:center;gap:34px"><h1 style="font-size:68px">Ready to draft?</h1><a class="btn gold big" style="height:104px;width:560px;font-size:34px">Start draft</a>${chips}</div></div>
<div style="padding:64px 48px 0">${ask}<div class="row" style="margin:60px 0 14px"><h2 style="font-size:28px">Your last drafts</h2><span class="sp"></span><a class="mu l">All 12</a></div>
${D.slice(0,4).map(g=>`<div style="position:relative">${game(g,64,1)}</div>`).join('').replace(/<\/div><\/div>/g,'</div></div>')}</div>
<div style="position:absolute;left:48px;bottom:34px">${fresh}</div>`,css),
page('02_home_1920x1080',1920,1080,`${top('Home')}
<div class="stage" style="height:640px;margin-top:-84px"><div class="m" style="-webkit-mask-image:linear-gradient(#000 62%,transparent 96%)">${fig('kestrin',720,130,440,1)}${fig('ysmere',1480,130,430,1)}${fig('brannoch',880,100,470,2)}${fig('oriane',1300,110,450,2)}${fig('maelis',1050,96,540,3)}</div>
<div class="col" style="position:absolute;z-index:5;left:96px;top:190px;gap:36px;align-items:flex-start"><h1 style="font-size:72px">Ready<br>to draft?</h1><a class="btn gold big">Start draft</a>${chips}</div></div>
<div style="padding:18px 96px 0"><div style="max-width:100%">${ask}</div><div class="row" style="margin:30px 0 8px"><h2>Your last drafts</h2><span class="sp"></span><a class="mu l">All 12</a></div>${D.slice(0,2).map(g=>game(g,58,0)).join('').replace(/padding/g,'padding')}</div>
<div style="position:absolute;right:300px;top:30px;z-index:9"></div>`,css)];
