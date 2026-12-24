const {ic,hex,page,n}=require('./lib');
const steps=['Your heroes','Check them','Your style','Practice','Done'];
const bar=(at)=>`<div class="row stp">${steps.map((t,i)=>`<div class="col">${hex('',54,{t:i<at?'✓':i+1,c:i<=at?'var(--gold)':'var(--line2)',cls:i===at?'now':i<at?'was':''})}<span class="${i===at?'b':'mu'}">${t}</span></div>${i<4?'<u></u>':''}`).join('')}</div>`;
const css=`.top0{height:96px;padding:0 48px;gap:12px}.top0 img{width:44px}
.stp{justify-content:center;gap:0}.stp .col{align-items:center;gap:10px;width:120px;font-size:17px}.stp u{height:2px;background:var(--line2);flex:0 0 52px;margin:0 -8px 32px;text-decoration:none}
.hex.now b{background:var(--gold)}.hex.now em{color:#171307}.hex.was em{color:var(--gold2)}
.way{position:relative;border-radius:20px;background:var(--sf);border:1px solid var(--line);overflow:hidden}
.way.g{border:2px solid var(--gold)}
.dl{height:6px;border-radius:3px;background:#2b2933;overflow:hidden}.dl i{display:block;height:100%;width:44%;background:var(--vio)}
.sty{border-radius:18px;background:var(--sf);border:2px solid var(--line);padding:26px 28px;display:flex;gap:22px;align-items:center;position:relative}.sty.on{border-color:var(--gold);background:#231f1a}
.sty .tick{position:absolute;right:22px;top:22px}
.win{border-radius:12px;background:#0c0b10;border:1px solid #37343f;overflow:hidden}
.win .bar{height:${0||52}px;background:#24222c;display:flex;align-items:center;padding:0 14px;font-size:18px;color:var(--mu)}
.win .f{display:flex;gap:12px;align-items:center;padding:16px 16px;font-size:20px;color:var(--mu)}.win .f.on{background:#3a2d5c;color:var(--tx)}`;
const file=`<div class="win"><div class="bar">Documents › FribbelsOptimizerSaves</div><div class="f on">${ic('file',20)} autosave.json <span class="sp"></span><b class="go">this one</b></div></div>`;
const fan=(ids,w)=>`<div class="row bleed" style="justify-content:center">${ids.map((id,i)=>`<span style="margin:${i%2?w*.44:0}px ${-w*.03}px 0">${hex(id,w,{b:3})}</span>`).join('')}</div>`;
const quiet=`<div class="col" style="gap:12px"><div class="row s mu"><span>Getting heroes and pictures in the background. You can go on.</span><span class="sp"></span><span>62 of 140 MB</span></div><div class="dl"><i></i></div></div>`;
const head=`<div class="row top0"><img src="logo.svg"><span class="b go" style="font-size:22px;letter-spacing:.4px">DRAFTIQ<sup style="font-size:12px;line-height:0;vertical-align:7px">E7</sup></span><span class="sp"></span><a class="mu l">Skip for now</a></div>`;
const A=(v)=>`<div class="way g" style="padding:${v?34:38}px 38px;flex:${v?'none':1}"><div class="col" style="gap:14px;height:100%"><h2 style="font-size:30px">I use the Fribbels Optimizer</h2><div class="mu l">Pick its save file. Your heroes, gear and speeds come over in one go.</div><div style="margin:14px 0 18px">${file}</div><div class="row l" style="gap:32px;margin-bottom:${v?14:0}px">${["Heroes","Gear","Speeds"].map(t=>`<span class="row" style="gap:9px">${ic("check",22,"#ecca6c",2.6)}${t}</span>`).join("")}<span class="mu">Nothing in the game is touched.</span></div><div class="sp"></div><div class="row"><a class="btn gold" style="height:72px;font-size:23px;padding:0 38px">Choose the file</a><a class="row mu l" style="gap:10px;margin-left:30px">${ic('play',22)} Show me how</a></div></div></div>`;
const B=(v)=>`<div class="way" style="padding:${v?34:38}px 38px;flex:${v?'none':1}"><div class="col" style="gap:14px;height:100%"><h2 style="font-size:30px">I tap my heroes myself</h2><div class="mu l">You start with the heroes used in RTA right now. About five minutes.</div><div style="margin:${v?14:22}px 0">${fan(['oriane','rooke','nhalia','ferrow','vesk'],v?104:118)}</div><div class="sp"></div><div class="row" style="margin-top:12px"><a class="btn" style="height:72px;font-size:23px;padding:0 38px">Show me the heroes</a></div></div></div>`;
const S=[['scale','Balanced','A bit of everything',1],['shield','Turn two','Survive the first hit, then win',0],['bolt','Fast','Move first and hit first',0],['lock','Control','Stop them from acting',0],['fist','Hit back','Counterattack and outlast',1],['mix','Whatever fits','Let the draft decide',0]];
module.exports=[
page('01_first_start_1080x1920',1080,1920,`${head}<div class="col" style="padding:34px 56px 0;height:1824px">${bar(0)}
<div style="margin:44px 0 0">${fan(['ysmere','brannoch','maelis','corvane','tamsin'],180)}</div>
<h1 style="font-size:62px;margin-top:46px;text-align:center">Which heroes do you have?</h1><div class="mu l" style="text-align:center;margin:14px 0 30px">Everything else is worked out from them.</div>
<div class="col" style="gap:26px;margin-top:20px;flex:1">${A(1)}${B(1)}</div><div style="padding:36px 6px 44px">${quiet}</div></div>`,css),
page('01_first_start_1920x1080',1920,1080,`${head}<div class="col" style="padding:0 200px;height:984px">${bar(0)}
<h1 style="font-size:58px;margin-top:38px;text-align:center">Which heroes do you have?</h1><div class="mu l" style="text-align:center;margin:12px 0 36px">Everything else is worked out from them.</div>
<div class="row" style="gap:28px;flex:1;align-items:stretch">${A(0)}${B(0)}</div><div style="padding:32px 6px 38px">${quiet}</div></div>`,css),
page('01b_first_start_style_1080x1920',1080,1920,`${head}<div class="col" style="padding:34px 56px 0;height:1824px">${bar(2)}
<h1 style="font-size:62px;margin-top:84px">How do you like to win?</h1><div class="mu l" style="margin:16px 0 44px">Tap one or more. Your picks and pre-bans follow it. You can change it in every draft.</div>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:20px">${S.map(([i,t,d,on])=>`<div class="sty ${on?'on':''}" style="height:262px;flex-direction:column;align-items:flex-start;justify-content:center;gap:12px"><span class="${on?'go':'vi'}">${ic(i,46,'currentColor',1.6)}</span><div style="font-size:30px;font-weight:600">${t}</div><div class="mu l">${d}</div>${on?`<span class="tick go">${ic('check',32,'currentColor',2.6)}</span>`:''}</div>`).join('')}</div>
<h2 style="margin:60px 0 20px;font-size:34px">Which league are you in?</h2><div class="row" style="gap:12px;flex-wrap:wrap">${['Bronze','Silver','Gold','Master','Challenger','Champion','Warlord','Emperor','Legend',"I don't know"].map((t,i)=>`<a class="btn" style="${i===3?'border:2px solid var(--gold);background:#231f1a':''}">${i===3?ic('check',22,'#ecca6c',2.6):''}${t}</a>`).join('')}</div>
<div class="sp"></div><div class="row" style="padding-bottom:56px"><a class="btn line" style="height:76px">${ic('back',22)} Back</a><span class="sp"></span><a class="btn gold" style="height:76px;font-size:24px;padding:0 48px">Next: a practice draft</a></div></div>`,css)];
