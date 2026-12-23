"""
Playwright check: wrong-guess feedback in all five games, played by touch.

For each wrong, repeated and too-early guess: the right message shows beside the
controls, stays, is not clipped and does not move the buttons; what was used
shakes and flashes (flash only with reduced motion); the phone buzzes on wrong
and repeated guesses only. Connections cannot send the same four tiles twice.
Game rules are unchanged: repeats cost what they did before.

Run: python3 tests/wrong_guess_feedback.py            (every screen, in parallel)
     python3 tests/wrong_guess_feedback.py 443 896 2 light [reduced] [conn harf ded scr hive]
Same requirements as nav_status.py (server on :8765, Chrome), whose page set-up
it reuses. Screenshots land in $SHOTS, or tests/screenshots/wrong-guess-feedback/.
"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

SCREENS = ["443 896 2 light", "443 896 2 dark", "360 740 2 light", "360 740 2 dark", "443 896 0 light",
           "390 780 1 dark", "1280 800 0 light", "443 896 2 light reduced"]
if len(sys.argv) == 1:
    jobs = [f"{s} {g}".split() for s in SCREENS for g in ("conn", "harf", "ded", "scr", "hive")]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda j: subprocess.run([sys.executable, __file__, *j], capture_output=True, text=True), jobs))
    for r in results:
        if r.returncode:
            print(r.stdout, r.stderr)
    failed = sum(bool(r.returncode) for r in results)
    print(f"{failed} of {len(jobs)} FAILED" if failed else f"All {len(jobs)} wrong-guess feedback checks passed.")
    sys.exit(bool(failed))

import nav_status as nav
from playwright.sync_api import sync_playwright
w,h,fs,theme=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3],sys.argv[4]; red='reduced' in sys.argv; G=[a for a in sys.argv if a in 'conn harf ded scr hive'.split()] or 'conn harf ded scr hive'.split(); touch=w<700
T0=time.time(); tag=f'{w}x{h}-fs{fs}-{theme}'+('-reduced' if red else ''); OUT=(os.environ.get('SHOTS') or os.path.join(os.path.dirname(os.path.abspath(__file__)),'screenshots','wrong-guess-feedback'))+'/'; os.makedirs(OUT,exist_ok=True); bad=[]
def ok(c,m):
    if not c: bad.append(m); print(tag,'FAIL',m)
ST="""([fb,btn,tg])=>{const e=document.getElementById(fb),r=e.getBoundingClientRect(),b=document.getElementById(btn)?.getBoundingClientRect(),
 t=[...document.querySelectorAll('.fb-flash')],c=t[0]&&getComputedStyle(t[0]);const bug=document.querySelector('[id*=bug][class*=tab],#bug-report-btn,.bug-report-tab,.bug-fab')?.getBoundingClientRect();
 return {text:e.innerText.replace(/\\s+/g,' ').trim(),kind:e.className,top:r.top,bot:r.bottom,h:r.height,btnTop:b?.top,btnBot:b?.bottom,vh:innerHeight,flash:t.length,shadow:c?.boxShadow,anim:c?.animationName,
 live:e.getAttribute('aria-live'),cut:e.scrollHeight>e.clientHeight+1||e.scrollWidth>e.clientWidth+1||e.parentElement.scrollWidth>e.parentElement.clientWidth+1,over:document.documentElement.scrollWidth-innerWidth,toast:document.querySelectorAll('.toast').length,vib:window.__vib.splice(0).length}}"""
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=nav.CHROME,args=['--no-sandbox'])
    ctx,p=nav.open_page(b,w,h,fs,theme,touch)
    if red: p.emulate_media(reduced_motion='reduce')
    p.add_init_script("window.__vib=[];Object.defineProperty(Navigator.prototype,'vibrate',{configurable:true,value:x=>{__vib.push(x);return true}})")
    nav.load(p)
    tap=(lambda l:l.tap()) if touch else (lambda l:l.click())
    def press(id):  # raw touch at the button's centre, enabled or not
        l=p.locator('#'+id); l.scroll_into_view_if_needed(); x=l.evaluate('e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y+scrollY,vy:r.y,width:r.width,height:r.height}}'); (p.touchscreen.tap if touch else p.mouse.click)(x['x']+x['width']/2,x['vy']+x['height']/2)
    def st(name,fb,btn,kind,words,vib=None,flash=True,stay=True,view=True):
        p.wait_for_timeout(90); s=p.evaluate(ST,[fb,btn,0]); p.screenshot(path=f'{OUT}{tag}-{name}.png')
        ok(kind in s['kind'].split() and words in s['text'],f'{name}: {s["kind"]} / {s["text"]}')
        if flash: ok(s['flash'] and 'rgb' in s['shadow'],f'{name}: no flash'); ok(s['anim']==('none' if red else 'shake'),f'{name}: anim {s["anim"]}')
        if vib is not None: ok((s['vib']>0)==vib,f'{name}: vibrate {s["vib"]}')
        ok(not s['cut'] and s['over']<=0,f'{name}: clipped={s["cut"]} overflow={s["over"]}'); ok(s['toast']==0,f'{name}: toast'); ok(s['live']=='assertive','live')
        if view: ok(s['top']>=0 and s['bot']<=s['vh']+1,f'{name}: message off screen {s["top"]:.0f}-{s["bot"]:.0f}')
        if s['btnTop']: ok(0<=s['btnTop']-s['bot']<=30 or fb=='harf-message',f'{name}: gap to button {s["btnTop"]-s["bot"]:.0f}')
        if stay:
            p.wait_for_timeout(2200); t=p.evaluate(ST,[fb,btn,0]); ok(t['text']==s['text'],f'{name}: message did not stay'); ok(t['flash']==0,f'{name}: flash stuck')
        print(tag,name,'|',s['text'],'| h',round(s['h']),'y',round(s['top']),'btn',s['btnTop'] and round(s['btnTop']),'-',s['btnBot'] and round(s['btnBot'])); return s
    txt=lambda i:p.locator('#'+i).inner_text().strip()
    if 'conn' in G:
        cats=p.evaluate("conn.puzzle.categories.map(c=>c.items.map(i=>i.ar))")
        tile=lambda k:p.locator('.conn-tile').nth(p.evaluate("k=>conn.items.findIndex(i=>i.ar===k)",k))
        y0=p.locator('#conn-submit').evaluate('e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y+scrollY,vy:r.y,width:r.width,height:r.height}}')
        press('conn-submit'); st('c0-none','conn-feedback','conn-submit','invalid','Choose 4 tiles first',vib=False,flash=False,stay=False)
        W=[cats[0][0],cats[0][1],cats[1][0],cats[2][0]]
        for k in W: tap(tile(k))
        ok(txt('conn-feedback')=='','c: message kept after change'); ok(p.locator('#conn-submit').is_enabled(),'c: submit should be on')
        tap(tile(cats[3][0])); st('c1-fifth','conn-feedback','conn-submit','invalid','4 tiles are already',vib=False,stay=False)
        press('conn-submit'); st('c2-wrong','conn-feedback','conn-submit','wrong','Not a group. 3 mistakes left.',vib=True)
        ok(p.locator('#conn-submit').is_disabled() and txt('conn-submit')=='Already guessed','c: submit not disabled after wrong')
        p.screenshot(path=f'{OUT}{tag}-c2b-wrong-later.png')
        press('conn-submit'); st('c3-repeat-press','conn-feedback','conn-submit','repeat','already tried these 4',vib=True,stay=False)
        ok(p.evaluate('conn.mistakes')==3,'c: repeat cost a mistake')
        tap(tile(W[3])); ok(txt('conn-feedback')=='' and txt('conn-submit')=='Submit','c: not reset'); tap(tile(W[0])); tap(tile(W[0]));
        p.wait_for_timeout(1000); p.evaluate('__vib.length=0'); tap(tile(W[3])); st('c4-repeat','conn-feedback','conn-submit','repeat','already tried these 4',vib=True)
        y1=p.locator('#conn-submit').evaluate('e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y+scrollY,vy:r.y,width:r.width,height:r.height}}'); ok(abs((y1['y']-y0['y']))<1,f'c: submit moved {y0} {y1}')
        ok(p.locator('#conn-submit').is_disabled() and txt('conn-submit')=='Already guessed','c: repeat not prevented')
        tap(p.locator('#conn-deselect')); ok(txt('conn-feedback')=='','c: deselect')
        for k in cats[0][:3]+[cats[2][0]]: tap(tile(k))
        press('conn-submit'); st('c5-oneaway','conn-feedback','conn-submit','near','One away!',vib=True); y2=p.locator('#conn-submit').evaluate('e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y+scrollY,vy:r.y,width:r.width,height:r.height}}'); ok(abs(y2['y']-y0['y'])<1,f'c: one-away moved submit {y0["y"]}->{y2["y"]}')
        nav.load(p); ok(p.evaluate('conn.submittedGuesses.size')==2,'c: saved guesses')
        for k in W: tap(tile(k))
        ok(txt('conn-submit')=='Already guessed','c: repeat after reload')
        tap(p.locator('#conn-deselect'))
        for k in cats[0]: tap(tile(k))
        press('conn-submit'); p.wait_for_timeout(300); ok(p.evaluate('conn.solved.length')==1 and txt('conn-feedback')=='','c: right guess')
    if 'harf' in G:
        nav.load(p,'harf'); key=lambda c:tap(p.locator(f'[id="hk-{c}"]')); L=p.evaluate('harf.wordLen'); 
        wd=p.evaluate("(async()=>{const l=await loadQuranWords();const n=harf.wordLen;const f=l=>[...normalizeArabic(l)];const all=(Array.isArray(l)?l:Object.values(l).flat(3)).filter(x=>typeof x=='string');const t=foldArabicLetters(harf.word);return all.map(x=>f(x)).filter(x=>x.length==n&&x.every(c=>document.getElementById('hk-'+c))&&foldArabicLetters(x.join(''))!=t&&isValidHarfWord(x.join('')))})()")
        good=max(wd[:400],key=lambda x:len(set(x)&set(p.evaluate('harf.word')))-(set(x)==set()))
        p.evaluate('__vib.length=0'); key('ظ'); key('⏎'); st('h1-short','harf-message','harf-keyboard','invalid','Type all',vib=False)
        for _ in range(L-1): key('ظ')
        ok(txt('harf-message')=='','h: cleared by key'); key('ظ'); st('h2-full','harf-message','harf-keyboard','invalid','row is full',stay=False)
        key('⏎'); st('h3-invalid','harf-message','harf-keyboard','invalid','Not in our word list'); ok(p.evaluate('harf.currentRow')==0,'h: turn used')
        for _ in range(L): key('⌫')
        for c in good: key(c)
        key('⏎'); p.wait_for_timeout(L*250+80); st('h4-wrong','harf-message','harf-keyboard','wrong','Not this word. 5 tries left.',vib=True)
        for c in good: key(c)
        st('h5-repeat','harf-message','harf-keyboard','repeat','already tried this word',vib=True); key('⏎'); p.wait_for_timeout(L*250+250); ok(p.evaluate('harf.currentRow')==2,'h: repeat must still take its turn (rules)')
        if touch: k=p.evaluate("(()=>{const r=document.getElementById('harf-keyboard').getBoundingClientRect();return r.bottom-innerHeight})()"); ok(k<=1,f'h: keyboard off screen {k}')
    if 'ded' in G:
        nav.load(p,'deduction'); press('ded-submit'); st('d1-early','ded-feedback','ded-submit','invalid','Choose one answer in every box',vib=False)
        A=p.evaluate("Object.entries(ded.puzzle.categories).map(([k,c])=>[k,ded.order[k].findIndex(o=>o!==c.answer),ded.order[k].indexOf(c.answer)])")
        for i,(k,bad_i,good_i) in enumerate(A): tap(p.locator(f'[data-cat="{k}"] .deduction-opt').nth(good_i if i==0 else bad_i))
        ok(txt('ded-feedback')=='','d: cleared'); press('ded-submit'); st('d2-wrong','ded-feedback','none','wrong','1 of 4 right',vib=True,stay=False)
        ok(p.evaluate("getComputedStyle(document.querySelector('.deduction-opt.wrong'),'::before').content").startswith('"✗'),'d: no cross')
        p.wait_for_timeout(1200); ok(p.evaluate('isResultSheetOpen()'),'d: results'); nav.load(p,'deduction'); ok('1 of 4 right' in txt('ded-feedback'),'d: verdict lost on reload')
    if 'scr' in G:
        nav.load(p,'scramble'); n=p.evaluate('scr.puzzle.words.length'); press('scramble-check'); st('t1-early','scramble-feedback','scramble-check','invalid',f'Place all {n} parts first',vib=False)
        for i in range(n):
            j=(i+1)%n if i<n else i
            tap(p.locator('#scramble-words .scramble-word').nth(p.evaluate("w=>scr.available.indexOf(scr.puzzle.words[w])",j))); p.wait_for_timeout(350); tap(p.locator('.scramble-slot').nth(i)); p.wait_for_timeout(350)
        c0=p.locator('#scramble-check').evaluate('e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y+scrollY,vy:r.y,width:r.width,height:r.height}}'); p.evaluate('__vib.length=0'); press('scramble-check'); st('t2-wrong','scramble-feedback','scramble-check','wrong','Not right yet. 0 of',vib=True)
        ok(p.locator('.scramble-slot.wrong-pos').count()==n,'t: marks lost'); press('scramble-check'); st('t3-repeat','scramble-feedback','scramble-check','repeat','already checked this order',vib=True); ok(p.evaluate('scr.moves')==1,'t: repeat cost')
        tap(p.locator('.scramble-slot').nth(0)); p.wait_for_timeout(300); ok(txt('scramble-feedback')!='','t: picking up is not a move'); tap(p.locator('.scramble-slot').nth(1)); p.wait_for_timeout(300); ok(txt('scramble-feedback')=='','t: cleared by move')
    if 'hive' in G:
        nav.load(p,'roothive'); C=p.evaluate("[hive.puzzle.center,...hive.puzzle.outer]"); w0=p.evaluate("hive.puzzle.words[0].w")
        e0=p.locator('#rh-enter').evaluate('e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y+scrollY,vy:r.y,width:r.width,height:r.height}}')
        def hv(s):
            for c in s: tap(p.locator(f'.rh-cell[data-letter="{c}"]').first)
            press('rh-enter')
        p.evaluate('__vib.length=0'); press('rh-enter'); st('r0-empty','rh-feedback','rh-enter','invalid','Make a word first',vib=False,stay=False)
        hv(C[:2]); st('r1-short','rh-feedback','rh-enter','invalid','Too short',vib=False); hv(C[1:4]); st('r2-centre','rh-feedback','rh-enter','invalid','Use the centre letter',stay=False,vib=False)
        hv(C[0]*3); s=st('r3-wrong','rh-feedback','rh-enter','wrong','not in today',vib=True); ok(p.evaluate('hive.input.length')==0,'r: input kept')
        e1=p.locator('#rh-enter').evaluate('e=>{const r=e.getBoundingClientRect();return{x:r.x,y:r.y+scrollY,vy:r.y,width:r.width,height:r.height}}'); ok(abs(e1['y']-e0['y'])<1,f'r: enter moved {e0["y"]} {e1["y"]}')
        ok(not touch or e1['y']+e1['height']<=h,f'r: enter below fold {e1}')
        hv(w0); p.wait_for_timeout(200); ok(p.evaluate('hive.found.length')==1 and txt('rh-feedback')=='','r: good word'); p.wait_for_timeout(2100); p.evaluate('__vib.length=0'); hv(w0); st('r4-repeat','rh-feedback','rh-enter','repeat','already found',vib=True,stay=False)
        # quick next letter starts a new word
        tap(p.locator('.rh-cell').first); ok(p.evaluate('hive.input.length')==1,'r: quick letter'); p.wait_for_timeout(1000); ok(p.evaluate('hive.input.length')==1,'r: letter wiped')
    ok(not p.errors,f'page errors {p.errors}'); b.close()
print(tag,G,'BAD' if bad else 'PASS',len(bad),f'{time.time()-T0:.0f}s'); sys.exit(bool(bad))
