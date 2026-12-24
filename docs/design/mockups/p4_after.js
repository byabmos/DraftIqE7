const {ic,hex,page,n}=require('./lib');
const css=`.lt{height:88px;display:flex;align-items:center;padding:0 40px;gap:20px}
.fm{position:relative}.fm .p{position:absolute;display:flex;flex-direction:column;align-items:center}.fm .nm{margin-top:12px;font-size:25px}.fm .w{font-size:18px;line-height:1.3;text-align:center;margin-top:4px;width:240px;color:var(--mu)}
.pl{display:flex;gap:26px;align-items:center;padding:24px 0;border-top:1px solid var(--line)}.pl .t{font-size:18px;font-weight:600;letter-spacing:.2px;display:flex;gap:9px;align-items:center}.pl .x{font-size:25px;line-height:1.32;margin-top:3px}
.tag{display:inline-flex;align-items:center;gap:7px;font-size:16px;color:var(--mu)}
.qk{border-radius:16px;border:1px solid #3a3744;background:var(--sf);height:92px;display:flex;align-items:center;gap:16px;padding:0 28px;font-size:24px;font-weight:600}.qk.on{border:2px solid var(--gold);background:#231f1a}`;
const P=(id,k,w,why,x,y,sure)=>`<div class="p" style="left:${x}px;top:${y}px">${hex(id,w,{c:'var(--gold)',b:4,k:`<span class="go">${k}</span>`})}<div class="nm ser" style="margin-top:20px">${n(id)}</div><div class="w">${why?`<b style="color:${sure?'var(--gold2)':'var(--mu)'}">${sure?'Skill':'Habit'}:</b> <span style="${sure?'color:var(--tx)':''}">${why}</span>`:''}</div></div>`;
const form=(W,HH,w,c)=>`<div class="fm" style="width:${W}px;height:${HH}px"><svg class="abs" width="${W}" height="${HH}" style="left:0;top:0"><path d="M${c.b[0]+w/2} ${c.b[1]+w*.56} L${c.u[0]+w/2} ${c.u[1]+w*.56} L${c.f[0]+w/2} ${c.f[1]+w*.56} L${c.d[0]+w/2} ${c.d[1]+w*.56}Z" fill="#d8b24a0c" stroke="#5c4a20" stroke-width="2"/></svg>
${P('maelis','Back',w,'healers stand at the back',...c.b)}${P('oriane','Top',w,'',...c.u)}${P('kestrin','Bottom',w,'',...c.d)}${P('brannoch','Front',w,'takes single hits for the others',...c.f,1)}
<div class="abs row vi b" style="right:0;top:${c.f[1]+w*.56-16}px;gap:8px;font-size:20px">${c.e||'Enemy'} ${ic('right',26,'currentColor',2.4)}</div></div>`;
const plan=[['corvane','var(--vio)','warn','Danger','#e59aa1','Corvane hits your whole team with the third skill.',''],['quill','var(--vio)','target','Go for first','#ecca6c','Sister Quill heals them and falls quickly.',''],['oriane','var(--gold)','bolt','Your start','#ecca6c','Oriane probably moves first.','A guess: 268 speed, and theirs is usually 230 to 255'],['harrow','var(--vio)','ban','Careful','#e59aa1','Do not hit Dusk Harrow with attacks on all: Harrow strikes back.','']];
const lines=(w,fs)=>plan.map(([h,c,i,t,tc,x,g])=>`<div class="pl">${hex(h,w,{c,b:3})}<div style="flex:1"><div class="t" style="color:${tc}">${ic(i,20,'currentColor',2.2)}${t}</div><div class="x" style="font-size:${fs}px">${x}</div>${g?`<div class="mu s" style="margin-top:4px">${g}</div>`:''}</div></div>`).join('');
const lt=(t)=>`<div class="lt"><a class="btn sm">${ic('back',20)} Home</a><span class="sp"></span><a class="btn" style="height:56px;border-color:#57515f">${ic('undo',24)} Undo</a></div>`;
const wl=(h)=>`<a class="btn" style="flex:1;height:${h}px;font-size:30px;border:2px solid var(--gold)">${ic('check',30,'#ecca6c',2.6)} Won</a><a class="btn" style="flex:1;height:${h}px;font-size:30px;border:2px solid #7c4a52">${ic('cross',30,'#e59aa1',2.6)} Lost</a>`;
const Q=[['Good draft, I misplayed',1],['Bad draft',0],['Wrong ban',0],['Unlucky',0]];
const qs=Q.map(([t,o])=>`<div class="qk ${o?'on':''}">${o?ic('check',26,'#ecca6c',2.6):''}${t}</div>`).join('');
const me=['maelis','brannoch','oriane','ysmere','kestrin'],th=['corvane','thessaly','harrow','quill','ferrow'];
const team=(l,c,out,w)=>`<div class="row" style="gap:8px">${l.map((i,k)=>hex(i,w,{c,cls:i===out?'out':'',x:i===out,sh:k===2,shc:c})).join('')}</div>`;
const field=(h)=>`<div class="field" style="height:${h}px;align-items:flex-start;padding:22px 26px;font-size:22px;border:2px solid var(--vio)"><span>For example: I sent Oriane into Dusk Harrow, and she died.</span></div>`;
const learn=(w)=>`<div style="border-radius:20px;background:#1f1a2c;border:1px solid #4a3d6c;padding:32px 34px"><h2 style="font-size:27px">Next time against Dusk Harrow</h2><div class="l mu" style="margin:8px 0 26px">Dusk Harrow stood in third place, and that one cannot be banned. These of yours do well there:</div><div class="row" style="gap:44px">${['rooke','ilvane','tollan'].map(i=>`<div class="row" style="gap:16px">${hex(i,w,{c:'var(--gold)'})}<span class="ser" style="font-size:24px">${n(i)}</span></div>`).join('')}</div></div>`;
module.exports=[
page('04_after_draft_plan_1080x1920',1080,1920,`${lt()}
<div style="padding:22px 48px 0"><h1 style="font-size:56px">Place them like this</h1></div>
<div style="padding:26px 48px 0">${form(984,770,196,{b:[24,218],u:[330,0],d:[330,410],f:[636,218]})}</div>
<div style="padding:14px 48px 0"><h2 style="font-size:32px;margin-bottom:18px">How to play it</h2>${lines(92,26)}</div>
<div style="position:absolute;left:48px;right:48px;bottom:44px"><div class="row" style="gap:20px"><span style="font-size:26px;font-weight:600;margin-right:18px">How did it end?</span>${wl(88)}</div></div>`,css),
page('04_after_draft_plan_1920x1080',1920,1080,`${lt()}
<div class="row" style="align-items:flex-start;padding:0 72px;gap:90px"><div style="width:880px"><h1 style="font-size:54px">Place them like this</h1><div style="margin-top:30px">${form(900,790,204,{b:[10,212],u:[285,0],d:[285,418],f:[560,212]})}</div></div>
<div style="flex:1"><h2 style="font-size:32px;margin:16px 0 40px">How to play it</h2>${lines(88,25)}</div></div>
<div class="row" style="gap:20px;position:absolute;left:72px;right:72px;bottom:40px"><span class="sp"></span><span style="font-size:26px;font-weight:600;margin-right:18px">How did it end?</span><div class="row" style="gap:20px;width:560px">${wl(84)}</div></div>`,css),
page('05_after_draft_result_1080x1920',1080,1920,`${lt()}
<div style="padding:22px 48px 0"><h1 style="font-size:76px;color:#e8a4aa">Lost</h1><div class="mu l" style="margin-top:8px">That is noted. One question, then you are done.</div>
<div class="col" style="gap:34px;margin:56px 0 0"><div class="row"><b class="go l" style="width:150px">You</b>${team(me,'var(--gold)','ysmere',132)}</div><div class="row"><b class="vi l" style="width:150px">Opponent</b>${team(th,'var(--vio)','thessaly',132)}</div></div>
<h2 style="font-size:34px;margin:84px 0 22px">How did it go?</h2><div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">${qs}</div><div style="margin-top:16px">${field(190)}</div><div class="mu s" style="margin:12px 4px 0">Only for you. It stays on this PC.</div>
<div style="margin-top:64px">${learn(92)}</div></div>
<div class="row" style="gap:20px;position:absolute;left:48px;right:48px;bottom:48px"><a class="btn gold" style="height:88px;font-size:28px;flex:1">Next draft</a><a class="btn" style="height:88px">See every step</a></div>`,css),
page('05_after_draft_result_1920x1080',1920,1080,`${lt()}
<div class="row" style="align-items:flex-start;padding:0 72px;gap:90px"><div style="width:830px"><h1 style="font-size:76px;color:#e8a4aa">Lost</h1><div class="mu l" style="margin-top:8px">That is noted. One question, then you are done.</div>
<div class="col" style="gap:30px;margin:44px 0 52px"><div class="row"><b class="go l" style="width:130px">You</b>${team(me,'var(--gold)','ysmere',126)}</div><div class="row"><b class="vi l" style="width:130px">Opponent</b>${team(th,'var(--vio)','thessaly',126)}</div></div>${learn(80)}</div>
<div style="flex:1;padding-top:20px"><h2 style="font-size:34px;margin:0 0 22px">How did it go?</h2><div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">${qs}</div><div style="margin-top:16px">${field(250)}</div><div class="mu s" style="margin:12px 4px 0">Only for you. It stays on this PC.</div></div></div>
<div class="row" style="gap:20px;position:absolute;right:72px;width:856px;bottom:48px"><a class="btn gold" style="height:84px;font-size:26px;flex:1">Next draft</a><a class="btn" style="height:84px">See every step</a></div>`,css)];
