import json, html, os, re
from content import *
S=json.load(open("screens.json"))
E=lambda t: html.escape(t)
LOGO=open("../../src/draftiqe7/assets/logo.svg").read().replace("<svg ","<svg class='logo' ",1)
NAMES={p[0]:(i+1,p[1],p[2]) for i,p in enumerate(PARTS)}
pages=[]   # (anchor, html, kind)
def add(anchor,body,cls=""): pages.append((anchor,body,cls))

def say(lines): return "<div class='say'><div class='tag'>SAY <em>read aloud</em></div>"+"".join(f"<p>{E(l)}</p>" for l in lines)+"</div>"
def check(c,n):
    h="<div class='check'><div class='tag'>CHECK <em>before going on</em></div>"
    h+="".join(f"<div class='box'><span class='sq'></span><span>{E(x)}</span></div>" for x in c)
    if n: h+="<div class='ifnot'><b>If not:</b><ul>"+"".join(f"<li>{E(x)}</li>" for x in n)+"</ul></div>"
    return h+"</div>"
def table(t):
    return "<table class='t'><tr>"+"".join(f"<th>{E(x)}</th>" for x in t[0])+"</tr>"+"".join("<tr>"+"".join(f"<td>{E(x)}</td>" for x in r)+"</tr>" for r in t[1:])+"</table>"
def screen(key,n):
    s=S[key]; f=s["file"]
    if os.path.exists(f):
        m="".join(f"<span class='mk' style='left:{x}%;top:{y}%'>{i+1}</span>" for i,(x,y) in enumerate(s["markers"]))
        note=f"<div class='cap'>{E(s['note'])}</div>" if s.get("note") else ""
        return f"<figure><div class='shot'><img src='{f}'>{m}</div>{note}</figure>"
    return f"<figure><div class='frame'><b>{E(s['label'])}</b><span>No drawing exists yet.<br>Follow the numbered steps.</span></div></figure>"

def head(part,sub,qlink=True):
    n,name,_=NAMES[part]
    q=f"<a class='pill' href='#q-{part}'>Questions &#8594;</a>" if qlink else ""
    return f"<header><div><div class='kick'>Part {n} &#183; {E(name)}</div><h2>{E(sub)}</h2></div><nav>{q}<a class='pill' href='#contents'>Contents</a></nav></header>"

# cover
add("cover",f"""<div class='cover'>{LOGO}<h1>DRAFTIQ<sup>E7</sup></h1><h3>Your guide for the call</h3>
<div class='draft'>Draft. Will be checked against the finished tester version</div>
<p>For you only. Keep it open here. The call runs on your other machine. Your friends do not see it, so tell them where to look.</p>
<div class='legend'>
<div class='say'><div class='tag'>SAY <em>read aloud</em></div><p>Read these words as they are written.</p></div>
<div class='doleg'><div class='tag dt'>DO <em>what they click</em></div><p><span class='n'>1</span> The number is also on the picture.</p></div>
<div class='check'><div class='tag'>CHECK <em>before going on</em></div><div class='box'><span class='sq'></span><span>Everybody must see this. Otherwise help them first.</span></div></div>
</div>
<p class='small'>The pictures are drawings of the approved design. Their heroes and numbers are invented. The real app will show real heroes.</p></div>""")

add("contents","@@TOC@@")

add("before",f"""<header><div><div class='kick'>Before the call</div><h2>Get ready</h2></div><nav><a class='pill' href='#contents'>Contents</a></nav></header>
<h4>Have ready</h4><ul class='chk'>{''.join(f'<li>{E(x)}</li>' for x in BEFORE_HAVE)}</ul>
<h4>Send your friends this, with the zip</h4><div class='msg'>{E(BEFORE_SEND)}</div>
<h4>What each friend needs</h4><ul class='chk'>{''.join(f'<li>{E(x)}</li>' for x in BEFORE_NEED)}</ul>""")

counts={}
for p in PAGES:
    part=p["part"]; counts[part]=counts.get(part,0)+1
    anchor=part if counts[part]==1 else f"{part}-{counts[part]}"
    h=head(part,p["title"])
    if p.get("game"):
        h+=f"<div class='game'><div class='gtext'><div class='tag'>IN THE GAME NOW</div><p>{E(p['game'])}</p></div><div class='gframe'>Picture from the game:<br><b>{E(p['gshot'])}</b></div></div>"
    do=""
    if p.get("do"):
        do="<div class='do'><div class='tag dt'>DO <em>what they click</em></div><ol>"+"".join(f"<li><span class='n'>{i+1}</span><span>{E(x)}</span></li>" for i,x in enumerate(p["do"]))+"</ol></div>"
    extra=f"<p class='extra'>{E(p['extra'])}</p>" if p.get("extra") else ""
    ck=check(p["check"],p.get("ifnot"))
    if p.get("screen"):
        if p.get("do"): assert len(S[p["screen"]]["markers"]) in (0,len(p["do"])),(p["screen"],len(p["do"]))
        has=os.path.exists(S[p["screen"]]["file"])
        cls="cols" + (" g" if p.get("game") else "") + ("" if has else " nopic")
        h+=say(p["say"]) if (not p.get("game") and len(p["say"])>4) else ""
        inside=(say(p["say"]) if (p.get("game") or len(p["say"])<=4) else "")+do+extra
        h+=f"<div class='{cls}'>{screen(p['screen'],0)}<div class='right'>{inside}</div></div>"
    else:
        h+=say(p["say"])+(table(p["table"]) if p.get("table") else "")+extra
    h+=ck
    add(anchor,h)

# questions
for part,name,_ in PARTS:
    n=NAMES[part][0]
    qs=Q[part]
    body=f"<header><div><div class='kick'>Questions they may ask &#183; Part {n}</div><h2>{E(name)}</h2></div><nav><a class='pill' href='#{part}'>&#8592; Back to Part {n}</a><a class='pill' href='#contents'>Contents</a></nav></header>"
    body+="".join(f"<div class='qa'><div class='q'>{E(q)}</div><div class='a'>{E(a)}</div></div>" for q,a in qs)
    add(f"q-{part}",body,"qp dense" if len(qs)>=8 else "qp")

rows="".join(f"<tr><td><a href='#{p}'>{NAMES[p][0]}. {E(NAMES[p][1])}</a></td><td>{E(k)}</td></tr>" for p,k in CHEAT)
add("cheat",f"<header><div><div class='kick'>One page</div><h2>The whole call in keywords</h2></div><nav><a class='pill' href='#contents'>Contents</a></nav></header><table class='t cheat'>{rows}</table>")

body="<header><div><div class='kick'>For Abmos only. Do not read aloud.</div><h2>Check once it is built</h2></div><nav><a class='pill' href='#contents'>Contents</a></nav></header>"
body+="<div class='checks'>"+"".join(f"<div class='grp'><h4>{E(t)}</h4><ul class='chk'>"+"".join(f"<li>{E(x)}</li>" for x in l)+"</ul></div>" for t,l in CHECKS)+"</div>"
add("abmos",body,"last")

num={a:i+1 for i,(a,_,_) in enumerate(pages)}
def li(a,t,extra=""): return f"<tr><td><a href='#{a}'>{E(t)}</a>{extra}</td><td class='pg'><a href='#{a}'>{num[a]}</a></td></tr>"
toc="<header><div><div class='kick'>DRAFTIQ call guide</div><h2>Contents</h2></div></header><table class='toc'>"
toc+=li("before","Before the call")
toc+="<tr><th>The call</th><th class='pg'>Page</th></tr>"
for p,name,_ in PARTS:
    toc+=li(p,f"{NAMES[p][0]}. {name}",f" <a class='ql' href='#q-{p}'>questions p. {num['q-'+p]}</a>")
toc+="<tr><th>After</th><th></th></tr>"+li("q-p1","Questions they may ask")+li("cheat","Cheat sheet: the whole call")+li("abmos","For Abmos only: what to check")+"</table>"
CSS=open("style.css").read()
out=f"<!doctype html><html><head><meta charset='utf-8'><title>DRAFTIQ call guide</title><style>{CSS}</style></head><body>"
for a,b,c in pages:
    b=b.replace("@@TOC@@",toc)
    out+=f"<section class='page {c}' id='{a}'>{b}<footer><span>DRAFTIQ<sup>E7</sup> call guide &#183; draft</span><span>{num[a]} / {len(pages)}</span></footer></section>"
open("guide.html","w").write(out+"</body></html>")
print(len(pages),"pages")
