// Invented figures, drawn from simple shapes.
const EL={fire:'#d9694a',ice:'#5aa7d6',earth:'#7fae55',light:'#e3cf86',dark:'#9a78cf'};
const hx=c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16));
const mix=(a,b,t)=>'#'+hx(a).map((v,i)=>Math.round(v+(hx(b)[i]-v)*t).toString(16).padStart(2,'0')).join('');
const dk=(c,t=.35)=>mix(c,'#0d0b14',t), lt=(c,t=.25)=>mix(c,'#fff6e0',t);
const P=(d,f,x='')=>`<path d="${d}" fill="${f}" ${x}/>`;
const S=(d,c,w,x='')=>`<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round" ${x}/>`;

const WEAPON={
 sword:(a)=>`<g transform="rotate(24 150 200)">${P('M236 -30 L250 -52 L264 -30 V210 H236Z',lt('#8f93a6'))}${P('M250 -52 L264 -30 V210 H250Z','#6a6d80')}${P('M214 208 H286 L278 226 H222Z',a)}${P('M243 226 H257 V290 H243Z','#3a2c28')}</g>`,
 great:(a)=>`<g transform="rotate(-22 150 200)">${P('M18 -40 L46 -70 L74 -40 V230 H18Z','#8d8894')}${P('M46 -70 L74 -40 V230 H46Z','#5f5b69')}${P('M34 0 L46 -14 L58 0 V200 H34Z',dk(a,.2))}${P('M-6 228 H98 L84 250 H8Z',a)}</g>`,
 staff:(a)=>`<g transform="rotate(10 240 200)">${P('M236 40 H245 V420 H236Z','#6d5138')}${S('M240 40 C205 30 205 -20 240 -26 C275 -20 275 30 240 40',a,9)}${P('M240 -10 L254 8 L240 28 L226 8Z',lt(a,.5))}</g>`,
 spear:(a)=>`<g transform="rotate(-14 60 200)">${P('M52 40 H61 V430 H52Z','#5b4637')}${P('M56 -60 L78 10 L56 46 L34 10Z','#b9bccb')}${P('M56 -60 L78 10 L56 46Z','#7f8296')}${P('M40 44 H72 L66 62 H46Z',a)}</g>`,
 bow:(a)=>`${S('M262 6 C330 90 330 250 250 350',a,11)}${S('M262 6 L250 350','#cfc7d6',2)}`,
 scythe:(a)=>`<g transform="rotate(8 240 200)">${P('M238 0 H247 V430 H238Z','#4a3c46')}${P('M250 -4 C170 -60 90 -30 60 30 C110 0 180 0 246 36Z','#aeb0c2')}${P('M250 -4 C170 -60 90 -30 60 30 C110 -16 180 -20 246 12Z',lt(a,.3))}</g>`,
 orb:(a)=>`<circle cx="248" cy="84" r="34" fill="${dk(a,.3)}"/><path d="M248 50a34 34 0 0 1 0 68z" fill="${dk(a,.5)}"/>${P('M248 62 L264 84 L248 106 L232 84Z',lt(a,.55))}${S('M200 84 A48 20 0 0 0 296 84',a,3)}`,
 wings:(a)=>`${P('M120 210 C60 190 10 120 -10 20 C40 70 60 70 74 72 C60 50 56 30 56 6 C90 60 120 120 140 200Z',lt(a,.35))}${P('M180 210 C240 190 290 120 310 20 C260 70 240 70 226 72 C240 50 244 30 244 6 C210 60 180 120 160 200Z',a)}${S('M112 190 C70 160 40 110 20 70 M188 190 C230 160 260 110 280 70',dk(a,.4),3)}`,
 shield:(a)=>`${P('M196 240 L300 214 V330 C300 380 270 400 248 412 C216 400 196 370 196 330Z',lt(a,.15))}${P('M248 227 L300 214 V330 C300 380 270 400 248 412Z',dk(a,.25))}${P('M248 262 L272 300 L248 346 L224 300Z',lt(a,.6))}`,
 none:()=>''};

const BACK={
 long:(c)=>P('M96 100 C70 190 76 270 60 340 L118 400 H190 L240 340 C224 270 230 190 204 100Z',dk(c,.38)),
 flow:(c)=>P('M100 90 C40 130 60 220 14 292 C60 290 70 280 80 268 C74 310 60 340 46 366 C100 350 130 300 140 240 L200 100Z',dk(c,.3))+P('M200 100 C226 180 220 250 246 300 C216 296 196 276 186 250Z',dk(c,.45)),
 tail:(c)=>P('M160 60 C250 20 300 90 276 190 C270 230 280 250 296 266 C250 268 232 230 236 180 C240 120 210 96 176 96Z',dk(c,.22)),
 short:(c)=>P('M96 96 C88 140 94 176 108 196 H192 C206 176 212 140 204 96Z',dk(c,.38)),
 braids:(c)=>P('M98 110 C80 160 84 180 76 210 L92 236 L74 262 L92 290 L78 318 L98 350 L112 318 L104 290 L116 262 L104 236 L116 206 L112 150Z',dk(c,.2))+P('M202 110 C220 160 216 180 224 210 L208 236 L226 262 L208 290 L222 318 L202 350 L188 318 L196 290 L184 262 L196 236 L184 206 L188 150Z',dk(c,.38)),
 none:()=>''};

const FRONT={
 sweep:(c)=>P('M94 132 C82 60 130 34 164 42 C210 46 220 92 206 138 C202 112 192 98 176 90 C160 112 124 112 108 104 C102 112 98 122 94 132Z',c)+P('M164 42 C210 46 220 92 206 138 C202 112 192 98 176 90 C180 74 176 56 164 42Z',dk(c,.25))+S('M116 92 C122 70 140 58 156 56',lt(c,.35),4),
 bangs:(c)=>P('M92 150 C82 58 120 38 150 38 C186 38 218 58 208 150 L198 112 L186 126 L176 98 L160 124 L148 96 L132 124 L122 100 L110 128 L102 112Z',c)+P('M150 38 C186 38 218 58 208 150 L198 112 L186 126 L176 98 L160 124 L150 98Z',dk(c,.22))+S('M112 84 C122 66 136 60 148 58',lt(c,.35),4),
 spike:(c)=>P('M92 134 L78 92 L98 98 L88 48 L120 64 L128 18 L152 52 L186 14 L186 60 L222 46 L206 92 L226 96 L206 138 L196 108 L178 114 L170 94 L150 116 L136 94 L118 116 L106 104Z',c)+P('M152 52 L186 14 L186 60 L222 46 L206 92 L226 96 L206 138 L196 108 L178 114 L170 94 L152 114Z',dk(c,.25)),
 part:(c)=>P('M92 176 C80 70 116 36 150 40 C186 36 222 70 208 176 C200 150 200 118 182 94 C172 82 160 76 150 72 C140 76 128 82 118 94 C100 118 100 150 92 176Z',c)+P('M150 40 C186 36 222 70 208 176 C200 150 200 118 182 94 C172 82 160 76 150 72Z',dk(c,.22))+S('M108 100 C112 76 126 62 140 56',lt(c,.35),4),
 crop:(c)=>P('M96 118 C90 60 122 44 150 44 C182 44 210 60 204 118 L196 92 C176 84 124 84 104 92Z',c)+P('M150 44 C182 44 210 60 204 118 L196 92 C184 87 166 85 150 85Z',dk(c,.25)),
 none:()=>''};

const HEAD={
 crown:(a)=>P('M104 64 L98 22 L124 44 L150 8 L176 44 L202 22 L196 64 C170 54 130 54 104 64Z',lt(a,.2))+P('M150 8 L176 44 L202 22 L196 64 C182 58 166 56 150 56Z',dk(a,.18))+P('M150 28 L157 40 L150 52 L143 40Z','#fff6e0'),
 horns:(a)=>P('M108 74 C70 66 52 30 66 -8 C76 24 92 40 124 48Z',lt(a,.1))+P('M192 74 C230 66 248 30 234 -8 C224 24 208 40 176 48Z',dk(a,.15)),
 hood:(a)=>P('M150 6 C70 14 66 110 78 214 L112 230 C92 160 96 90 150 74 C204 90 208 160 188 230 L222 214 C234 110 230 14 150 6Z',a)+P('M150 6 C230 14 234 110 222 214 L188 230 C208 160 204 90 150 74Z',dk(a,.3)),
 helm:(a)=>P('M92 146 C82 60 116 34 150 32 C184 34 218 60 208 146 L190 156 L186 116 L150 104 L114 116 L110 156Z',a)+P('M150 32 C184 34 218 60 208 146 L190 156 L186 116 L150 104Z',dk(a,.3))+P('M142 -6 H158 L166 104 H134Z',lt(a,.3)),
 hat:(a)=>P('M36 92 C96 56 204 56 264 92 C214 82 86 82 36 92Z',dk(a,.15))+P('M96 76 C104 30 128 -8 196 -26 C178 4 190 40 204 76 C170 64 130 64 96 76Z',a)+P('M98 66 C130 54 170 54 200 66 L204 78 C170 66 130 66 96 78Z',lt(a,.5)),
 halo:(a)=>S('M92 28 A58 15 0 1 0 208 28 A58 15 0 1 0 92 28',lt(a,.35),7),
 ears:(c)=>P('M98 78 L82 8 L134 48Z',c)+P('M202 78 L218 8 L166 48Z',dk(c,.2))+P('M102 62 L94 28 L120 48Z',dk(c,.45))+P('M198 62 L206 28 L180 48Z',dk(c,.5)),
 band:(a)=>P('M98 88 C130 74 170 74 202 88 L202 100 C170 86 130 86 98 100Z',a)+P('M150 70 L160 86 L150 102 L140 86Z',lt(a,.6)),
 none:()=>''};

const BODY={
 plate:(o,a)=>P('M20 440 C24 300 60 262 116 246 L150 272 L184 246 C240 262 276 300 280 440Z',o)+P('M150 272 L184 246 C240 262 276 300 280 440 H150Z',dk(o,.3))
  +P('M14 330 C10 268 52 240 104 244 L92 300 C64 304 34 312 14 330Z',lt(o,.18))+P('M286 330 C290 268 248 240 196 244 L208 300 C236 304 266 312 286 330Z',dk(o,.1))
  +S('M14 330 C34 312 64 304 92 300',a,5)+S('M286 330 C266 312 236 304 208 300',dk(a,.15),5)+P('M150 296 L172 326 L150 366 L128 326Z',a)+P('M150 296 L172 326 L150 366Z',dk(a,.25)),
 robe:(o,a)=>P('M40 440 C44 310 76 266 118 248 L150 300 L182 248 C224 266 256 310 260 440Z',o)+P('M150 300 L182 248 C224 266 256 310 260 440 H150Z',dk(o,.28))
  +P('M112 246 L150 318 L188 246 L200 256 L150 350 L100 256Z',a)+P('M150 318 L188 246 L200 256 L150 350Z',dk(a,.22)),
 coat:(o,a)=>P('M34 440 C40 306 74 264 112 246 L188 246 C226 264 260 306 266 440Z',o)+P('M150 246 H188 C226 264 260 306 266 440 H150Z',dk(o,.28))
  +P('M112 246 L92 292 L128 340 L150 440 L172 340 L208 292 L188 246 L150 292Z',lt(o,.16))+P('M188 246 L208 292 L172 340 L150 440 V292Z',dk(o,.12))+S('M150 340 V440',a,4)+`<circle cx="128" cy="300" r="7" fill="${a}"/>`,
 light:(o,a,s)=>P('M58 440 C58 316 84 272 122 252 H178 C216 272 242 316 242 440Z',s)+P('M150 252 H178 C216 272 242 316 242 440 H150Z',dk(s,.22))
  +P('M74 440 C78 340 96 312 116 300 C138 316 162 316 184 300 C204 312 222 340 226 440Z',o)+P('M150 312 C162 312 174 308 184 300 C204 312 222 340 226 440 H150Z',dk(o,.28))+S('M116 300 C138 316 162 316 184 300',a,5)+S('M116 300 L122 254 M184 300 L178 254',a,4)};

function figure(h,cut,face){
 const e=EL[h.el],s=h.skin||'#e9c3a2',id=h.id;
 const eye=(x,f)=>`<g transform="translate(${x} 134) scale(${f} 1)">${P('M-14 0 C-8 -8 5 -9 12 -3 C8 5 -6 7 -14 0Z','#f6eee4')}<ellipse cx="1" cy="-1" rx="6.2" ry="6.4" fill="${dk(h.eye||e,.12)}"/><circle cx="1" cy="0" r="2.6" fill="#17131f"/><circle cx="3.4" cy="-3.6" r="1.7" fill="#fff"/>${S('M-17 0 C-9 -11 6 -13 15 -4','#231a24',3.6)}</g>`;
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${face?"52 22 196 226":cut?"-30 -60 360 460":"0 0 300 400"}" preserveAspectRatio="xMidYMin slice">
<defs><linearGradient id="b" x1="0" y1="0" x2=".25" y2="1"><stop offset="0" stop-color="${mix(e,'#17131f',.6)}"/><stop offset=".55" stop-color="${mix(e,'#17131f',.8)}"/><stop offset="1" stop-color="#15121c"/></linearGradient>
<clipPath id="f"><path d="M106 104 C104 160 124 190 150 206 C176 190 196 160 194 104 C194 70 174 58 150 58 C126 58 106 70 106 104Z"/></clipPath></defs>
${cut?"":`<rect x="-300" y="-100" width="900" height="600" fill="url(#b)"/>`}
<g opacity="${cut?0:.17}">${P('M150 -40 L300 46 V218 L150 304 L0 218 V46Z',e)}${P('M150 -4 L268 64 V200 L150 268 L32 200 V64Z','#17131f','opacity=".55"')}</g>
<g transform="translate(0 22)">
${WEAPON[h.weapon||'none'](h.acc)}
${h.cape?P('M112 230 C40 250 20 330 6 420 H294 C280 330 260 250 188 230Z',h.cape)+P('M188 230 C260 250 280 330 294 420 H200Z',dk(h.cape,.35)):''}
${BACK[h.back||'none'](h.hair)}
${P('M130 180 H170 V256 L150 278 L130 256Z',dk(s,.24))}
<g transform="translate(0 -26)">${BODY[h.body](h.out,h.acc,s)}</g>
${P('M106 104 C104 160 124 190 150 206 C176 190 196 160 194 104 C194 70 174 58 150 58 C126 58 106 70 106 104Z',s)}
<g clip-path="url(#f)">${P('M160 50 H210 V220 H146 C166 190 176 150 172 110Z',dk(s,.16))}${P('M96 50 H204 V112 C176 96 124 96 96 112Z',dk(s,.22))}</g>
${eye(130,1)}${h.patch?P('M156 122 L190 118 L188 150 L160 148Z','#1b1620')+S('M156 124 L104 92 M190 120 L204 110','#1b1620',4):eye(170,-1)}
${S('M116 117 L138 '+(h.stern?122:114),dk(h.hair,.2),4)}${S('M184 117 L162 '+(h.stern?122:114),dk(h.hair,.2),4)}
${S('M149 150 L146 162 L151 164',dk(s,.35),2.4)}${S(h.smile?'M138 176 C146 183 156 183 163 175':'M141 178 H160',dk(s,.55),3)}
${h.beard?P('M108 136 C108 196 130 232 150 240 C170 232 192 196 192 136 C186 168 172 170 150 166 C128 170 114 168 108 136Z',h.hair)+P('M150 166 C172 170 186 168 192 136 C192 196 170 232 150 240Z',dk(h.hair,.25))+S('M140 180 H160',dk(h.hair,.6),3):''}
${h.mask?P('M106 146 C128 158 172 158 194 146 C192 180 172 196 150 208 C128 196 108 180 106 146Z',h.mask)+P('M150 155 C172 156 184 152 194 146 C192 180 172 196 150 208Z',dk(h.mask,.3)):''}
${FRONT[h.front||'none'](h.hair)}
${HEAD[h.head||'none'](h.head==='ears'?h.hair:h.headc||h.acc)}
</g></svg>`}

const H=[
{id:'maelis',name:'Maelis',el:'light',cls:'Soul Weaver',hair:'#f0dfb4',back:'long',front:'part',head:'halo',body:'robe',out:'#efe6d6',acc:'#d8b24a',weapon:'staff',smile:1},
{id:'corvane',name:'Corvane',el:'dark',cls:'Warrior',hair:'#2b2438',back:'short',front:'spike',body:'plate',out:'#3a3348',acc:'#b0486a',weapon:'great',cape:'#54243c',stern:1,eye:'#d0485c',skin:'#ddb79c'},
{id:'brannoch',name:'Brannoch',el:'earth',cls:'Knight',hair:'#8a5a34',front:'crop',back:'short',body:'plate',out:'#76806a',acc:'#c9a24a',weapon:'shield',beard:1,skin:'#d9a984',stern:1,cape:'#3d5534'},
{id:'ysmere',name:'Ysmere',el:'ice',cls:'Mage',hair:'#cfe4f2',back:'flow',front:'sweep',body:'light',out:'#35577e',acc:'#9fd0ea',weapon:'orb',head:'band',skin:'#f0d3c0'},
{id:'tollan',name:'Tollan',el:'fire',cls:'Thief',hair:'#b8452c',back:'tail',front:'sweep',body:'coat',out:'#4a2c2a',acc:'#e6a04a',weapon:'sword',mask:'#2b2126',skin:'#c98f68',stern:1},
{id:'vesk',name:'Vesk',el:'dark',cls:'Thief',hair:'#6d5a92',front:'bangs',body:'coat',out:'#2c2638',acc:'#9d82d6',head:'hood',headc:'#40355c',weapon:'scythe',skin:'#e2c6bb',eye:'#b79bf0'},
{id:'oriane',name:'Oriane',el:'fire',cls:'Ranger',hair:'#e08a52',back:'braids',front:'bangs',body:'light',out:'#8c3b2c',acc:'#f0c36a',weapon:'bow',smile:1},
{id:'quill',name:'Sister Quill',el:'light',cls:'Mage',hair:'#4a3640',back:'long',front:'bangs',body:'robe',out:'#33303c',acc:'#e3cf86',head:'hat',headc:'#3c3648',weapon:'orb',skin:'#a9714e',eye:'#e3cf86'},
{id:'harrow',name:'Dusk Harrow',el:'dark',cls:'Knight',hair:'#8d8798',body:'plate',out:'#4b4656',acc:'#8a6fd0',head:'helm',headc:'#5a5468',weapon:'spear',cape:'#2f2547',stern:1,front:'none',skin:'#cfa88f'},
{id:'kestrin',name:'Kestrin',el:'earth',cls:'Ranger',hair:'#5d7a3c',back:'tail',front:'sweep',body:'coat',out:'#4d5b3a',acc:'#d8c070',weapon:'bow',head:'none',skin:'#8b5a3c',eye:'#a6cf6a'},
{id:'nhalia',name:'Nhalia',el:'ice',cls:'Soul Weaver',hair:'#4f86b8',back:'flow',front:'part',body:'robe',out:'#d6e6ee',acc:'#4f8fc0',head:'crown',headc:'#b9d9ea',weapon:'staff',smile:1},
{id:'ferrow',name:'Ferrow',el:'fire',cls:'Warrior',hair:'#d9b06a',back:'short',front:'spike',body:'plate',out:'#8e4030',acc:'#e9b45a',weapon:'great',patch:1,skin:'#b87a54',stern:1},
{id:'ilvane',name:'Ilvane',el:'earth',cls:'Soul Weaver',hair:'#e6b7a4',back:'long',front:'bangs',body:'light',out:'#5c8a5a',acc:'#f1dba0',weapon:'staff',head:'ears',smile:1},
{id:'morrow',name:'Morrow',el:'light',cls:'Warrior',hair:'#f3f0ea',back:'flow',front:'spike',body:'coat',out:'#d8d0c0',acc:'#d8b24a',weapon:'wings',stern:1,skin:'#e8c4a8',eye:'#c79a32'},
{id:'rooke',name:'Rooke',el:'ice',cls:'Knight',hair:'#2f4a68',front:'crop',back:'short',body:'plate',out:'#5b7894',acc:'#cfe0ec',weapon:'shield',cape:'#24405e',skin:'#7c4f38'},
{id:'thessaly',name:'Thessaly',el:'dark',cls:'Mage',hair:'#a83a5e',back:'long',front:'part',body:'light',out:'#3b1f3a',acc:'#d07aa8',head:'horns',headc:'#57405f',weapon:'orb',eye:'#e06a9a'},
{id:'tamsin',name:'Tamsin',el:'fire',cls:'Mage',hair:'#f0c9a0',back:'braids',front:'sweep',body:'robe',out:'#a4502f',acc:'#ffe0a0',head:'hat',headc:'#7c3324',weapon:'staff',smile:1},
{id:'halvard',name:'Halvard',el:'earth',cls:'Warrior',hair:'#c9c4bc',front:'sweep',back:'short',body:'coat',out:'#5a4632',acc:'#a8c06a',weapon:'spear',beard:1,skin:'#d6a583',stern:1},
];
module.exports={H,figure,EL,by:Object.fromEntries(H.map(h=>[h.id,h]))};
if(require.main===module){const fs=require('fs');H.forEach(h=>{fs.writeFileSync('h/'+h.id+'.svg',figure(h));fs.writeFileSync('h/'+h.id+'_c.svg',figure(h,1));fs.writeFileSync('h/'+h.id+'_f.svg',figure(h,0,1))})}
