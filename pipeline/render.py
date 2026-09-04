#!/usr/bin/env python3
"""Render the current issue + archive + RSS/JSON feeds from data/issues/*.json
into static site/ (gitignored). Pure Python string templating, UTF-8, lang=el.

Usage:
    python3 pipeline/render.py
"""
import html as _html
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import config

_ATHENS = ZoneInfo("Europe/Athens")

_REPO = Path(__file__).resolve().parent.parent
DATA = _REPO / "data"
ISSUES = DATA / "issues"
DAILY = DATA / "daily"
SITE = _REPO / "site"

STYLE = """\
:root{
  --bg:#0b0e14;--bg-2:#0e1219;
  --text:#e9ecf2;--muted:#9aa6b8;--dim:#66707f;
  --accent:#e8b04a;            /* single warm "signal" accent — amber eye */
  --accent-ink:#12100a;
  --line:rgba(233,236,242,.10);
  --card:linear-gradient(160deg, rgba(24,31,45,.66), rgba(11,14,20,.46));
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:
  radial-gradient(75% 45% at 50% -6%, rgba(232,176,74,.13), transparent 62%),
  radial-gradient(130% 95% at 50% -12%, #171e2c 0%, var(--bg) 64%);
  color:var(--text);
  font-family:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  line-height:1.7;overflow-x:hidden;min-height:100vh;
  text-rendering:optimizeLegibility;-webkit-font-smoothing:antialiased}
#stars{position:fixed;inset:0;width:100%;height:100%;z-index:-1;pointer-events:none;opacity:.85}
.wrap{max-width:700px;margin:0 auto;padding:0 1.4rem}
.wrap.wide{max-width:1080px}
/* browser surfaces carry the design */
::selection{background:var(--accent);color:var(--accent-ink)}
a:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:2px}
h1,h2,h3,a,button,input{scroll-margin-top:4.5rem}
::-webkit-scrollbar{width:12px;height:12px}
::-webkit-scrollbar-track{background:var(--bg)}
::-webkit-scrollbar-thumb{background:#2a3140;border-radius:6px;border:3px solid var(--bg)}
::-webkit-scrollbar-thumb:hover{background:#3a4356}
/* header: functional sticky, quiet */
header{position:sticky;top:0;z-index:10;background:rgba(11,14,20,.82);
  backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
@supports not (backdrop-filter:blur(1px)){header{background:rgba(11,14,20,.98)}}
header::after{content:"";display:block;height:2px;background:linear-gradient(90deg,var(--accent),rgba(232,176,74,.25) 55%,transparent)}
header .wrap{display:flex;justify-content:space-between;align-items:center;padding:.8rem 1.4rem;gap:.5rem}
.eye{position:relative;width:9px;height:9px;border-radius:50%;background:var(--accent);
  display:inline-block;flex:none;color:var(--accent);
  animation:eye 2.4s ease-in-out infinite}
.eye::after{content:"";position:absolute;inset:-4px;border-radius:50%;border:1px solid var(--accent);
  opacity:.5;animation:eyeRing 2.4s ease-in-out infinite}
@keyframes eye{0%,100%{opacity:.55}50%{opacity:1}}
@keyframes eyeRing{0%,100%{transform:scale(.7);opacity:.55}50%{transform:scale(1.15);opacity:0}}
.logo{font-weight:800;letter-spacing:.14em;font-size:1.02rem;color:var(--text);text-decoration:none;
  white-space:nowrap}
.logo i{color:var(--accent);font-style:normal}
nav{display:flex;align-items:center;gap:1.1rem}
nav a{color:var(--muted);text-decoration:none;font-size:.82rem;letter-spacing:.04em;transition:color .2s}
nav a:hover{color:var(--text)}
/* main */
main{padding:2.6rem 0 3.4rem;opacity:0;transform:translateY(10px);transition:opacity .7s ease,transform .7s ease}
html.js-ready main{opacity:1;transform:none}
/* scroll progress — gold signal (injected by site.js) */
#pbar{position:fixed;top:0;left:0;height:2px;width:0;z-index:60;pointer-events:none;
  background:linear-gradient(90deg,var(--accent),#f6d693);box-shadow:0 0 12px rgba(232,176,74,.75)}
/* hero — the signal moment */
.hero{position:relative;margin-bottom:2.6rem;padding-top:.4rem;will-change:transform}
.hero::before{content:"";position:absolute;top:-120px;right:-140px;width:360px;height:360px;border-radius:50%;
  background:conic-gradient(from 0deg,transparent 0deg,rgba(232,176,74,.32) 42deg,transparent 84deg);
  -webkit-mask:radial-gradient(farthest-side,transparent calc(100% - 2.5px),#000 calc(100% - 1.5px));
  mask:radial-gradient(farthest-side,transparent calc(100% - 2.5px),#000 calc(100% - 1.5px));
  animation:heroSpin 16s linear infinite;pointer-events:none;opacity:.55}
@keyframes heroSpin{to{transform:rotate(360deg)}}
.bootline{font-family:var(--mono);font-size:.75rem;letter-spacing:.16em;color:var(--accent);
  margin:0 0 .9rem;min-height:1.3em;opacity:.9}
.hero time{display:block;color:var(--muted);font-size:.9rem;margin:0 0 .7rem}
.hero h1{margin:0;font-size:clamp(2.1rem,6.5vw,3.4rem);line-height:1.06;font-weight:800;
  letter-spacing:-.035em;text-wrap:balance;
  background:linear-gradient(180deg,#ffffff 6%,#f3d79a 46%,var(--accent) 96%);
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;
  filter:drop-shadow(0 2px 26px rgba(232,176,74,.16))}
.hero .lede{color:var(--muted);max-width:62ch;margin:1rem 0 0}
/* editorial — signal panel */
.editorial{border:1px solid rgba(232,176,74,.14);border-left:2px solid var(--accent);border-radius:12px;
  padding:1.4rem 1.5rem;margin:0 0 .9rem;background:rgba(23,30,44,.42);
  backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)}
.editorial h2{font-family:var(--mono);font-size:.82rem;font-weight:700;letter-spacing:.22em;
  text-transform:uppercase;color:var(--accent);margin:0 0 .8rem}
.editorial p{font-size:1.12rem;line-height:1.75;margin:0;color:var(--text)}
/* items — glass cards on the starfield */
article.item{padding:1.35rem 1.45rem;margin:0 0 1.1rem;border:1px solid rgba(233,236,242,.08);
  border-radius:16px;background:var(--card);position:relative;
  backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);
  display:block;transition:transform .24s cubic-bezier(.2,.7,.3,1),border-color .24s,box-shadow .24s}
article.item::before{content:"";position:absolute;left:0;top:12%;bottom:12%;width:2px;border-radius:2px;
  background:linear-gradient(var(--accent),transparent);opacity:0;transition:opacity .24s}
article.item:hover{transform:translateY(-4px);border-color:rgba(232,176,74,.4);
  box-shadow:0 18px 44px rgba(0,0,0,.5)}
article.item:hover::before{opacity:1}
article.item:focus-within{transform:translateY(-4px);border-color:rgba(232,176,74,.4)}
.item .meta{display:flex;flex-wrap:wrap;align-items:baseline;gap:.55rem;color:var(--dim);
  font-family:var(--mono);font-size:.74rem;letter-spacing:.05em;margin:0 0 .55rem}
.item .meta .src{color:var(--accent);font-weight:700;letter-spacing:.08em}
.item .meta .tech{color:var(--accent);font-weight:650;letter-spacing:.05em}
.item .meta .dot{color:var(--dim)}
.item h2{margin:0 0 .6rem;font-size:1.28rem;line-height:1.3;letter-spacing:-.015em;font-weight:650}
.item h2 a{color:var(--text);text-decoration:none;
  background-image:linear-gradient(var(--accent),var(--accent));
  background-size:0% 1px;background-repeat:no-repeat;background-position:0 100%;
  transition:color .18s,background-size .26s ease}
.item h2 a:hover{color:var(--accent);background-size:100% 1px}
.item p.summary{margin:0 0 .5rem;color:var(--muted);font-size:.98rem;max-width:72ch}
/* grid: one column on small screens, two on wide */
.grid{display:grid;grid-template-columns:1fr;position:relative}
@media (min-width:880px){
  .grid{grid-template-columns:1fr 1fr;column-gap:1.5rem}
  .grid .item{margin-bottom:1.5rem}
  .grid .item h2{font-size:1.12rem}
}
footer{border-top:1px solid var(--line);padding:1.9rem 0 2.6rem}
footer .foot{display:flex;flex-wrap:wrap;gap:.8rem;justify-content:space-between;color:var(--dim);
  font-size:.82rem;letter-spacing:.02em}
footer .foot .brand{font-weight:700;letter-spacing:.1em;color:var(--muted)}
footer .foot .brand i{color:var(--accent);font-style:normal}
footer .foot nav a{color:var(--dim);margin-left:.9rem}
footer .foot nav a:hover{color:var(--text)}
/* scroll reveal (site.js adds .reveal, then .in) */
.reveal{opacity:0;transform:translateY(16px)}
article.item.reveal,.editorial.reveal{transition:opacity .55s ease,transform .55s ease}
.reveal.in{opacity:1;transform:none}
@media (prefers-reduced-motion:reduce){
  html{scroll-behavior:auto}
  main{opacity:1;transform:none;transition:none}
  article.item{transform:none;transition:none}
  .hero::before,.bootline,#pbar,#stars{display:none}
  .eye,.eye::after{animation:none}
  .reveal{opacity:1;transform:none;transition:none}
}
"""

SITE_JS = """\
(function(){
  var reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var doc=document.documentElement;

  // Scroll progress bar (decorative gold signal).
  var pbar=document.createElement('div');pbar.id='pbar';document.body.appendChild(pbar);

  // Hero boot line (decorative mono signal, reads the existing title).
  var hero=document.querySelector('.hero');
  if(hero&&!reduce){
    var bl=document.createElement('div');bl.className='bootline';bl.setAttribute('aria-hidden','true');
    hero.insertBefore(bl,hero.firstChild);
    var h1=(hero.querySelector('h1')||{}).textContent||'ARGUS';
    var txt='// ΣΗΜΑ ΕΝΕΡΓΟ — '+h1.trim().slice(0,46);
    var i=0;
    (function type(){
      bl.textContent=txt.slice(0,++i);
      if(i<txt.length)setTimeout(type,16);
    })();
  }

  // Immersive depth starfield: stars live in (x,y,z), perspective-projected,
  // and stream toward the viewer as you scroll.
  var cv=document.getElementById('stars');
  var scrollZ=0;
  if(cv&&!reduce){
    var ctx=cv.getContext('2d'),W,H,px0,py0,stars=[],N=150;
    var DPR=Math.min(window.devicePixelRatio||1,2);
    function size(){W=cv.width=window.innerWidth*DPR;H=cv.height=window.innerHeight*DPR;px0=W/2;py0=H/2;}
    size();window.addEventListener('resize',size);
    function spawn(anywhere){
      return {x:(Math.random()-.5)*W*1.7,y:(Math.random()-.5)*H*1.7,
        z:anywhere?Math.random()*5+.5:5.2+Math.random()*2,
        r:(Math.random()*1.3+.35)*DPR,g:Math.random()<.18,p:Math.random()*6.28};
    }
    for(var i=0;i<N;i++)stars.push(spawn(true));
    function frame(t){
      if(!document.hidden){
        ctx.clearRect(0,0,W,H);
        var v=1+scrollZ*1.7;
        for(var i=0;i<N;i++){
          var s=stars[i];
          s.z-=.016*v;s.x+=Math.sin(t/9000+s.p)*.09;
          if(s.z<=.18){var n=spawn(false);s.x=n.x;s.y=n.y;s.z=n.z;s.g=n.g;s.p=n.p;}
          var f=1.2/s.z;
          var x=px0+s.x*f,y=py0+s.y*f;
          if(x<-40||x>W+40||y<-40||y>H+40)continue;
          var a=Math.min(.85,f*.32);
          ctx.beginPath();ctx.arc(x,y,Math.max(.3,s.r*f*.45),0,6.283);
          ctx.fillStyle='rgba('+(s.g?'232,176,74':'214,224,240')+','+a.toFixed(3)+')';
          ctx.fill();
        }
      }
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  // Scroll: progress bar + hero parallax + starfield stream speed.
  function onScroll(){
    var y=window.scrollY,max=Math.max(1,doc.scrollHeight-window.innerHeight);
    scrollZ=Math.min(2.4,y/window.innerHeight);
    pbar.style.width=(y/max*100).toFixed(2)+'%';
    if(hero&&!reduce){
      hero.style.transform='translateY('+(y*.14).toFixed(1)+'px)';
      hero.style.opacity=Math.max(0,1-(y/window.innerHeight)*1.5).toFixed(3);
    }
  }
  window.addEventListener('scroll',onScroll,{passive:true});onScroll();

  // Reveal items + editorial as they enter (class removed after, so hover
  // transitions stay snappy).
  if(!reduce&&'IntersectionObserver' in window){
    var els=document.querySelectorAll('article.item, .editorial');
    var io=new IntersectionObserver(function(es){
      es.forEach(function(e){
        if(e.isIntersecting){
          e.target.classList.add('in');
          io.unobserve(e.target);
          setTimeout(function(){e.target.classList.remove('reveal','in');},650);
        }
      });
    },{threshold:.1});
    els.forEach(function(el){el.classList.add('reveal');io.observe(el);});
  }
  doc.classList.add('js-ready');
})();
"""

def esc(s):
    return _html.escape(s or "", quote=True)


def week_title(issue):
    return f"Τεύχος #{issue['number']} — {issue['week']}"


MONTHS_EL = ["Ιαν","Φεβ","Μάρ","Απρ","Μάι","Ιούν","Ιούλ","Αύγ","Σεπ","Οκτ","Νοέ","Δεκ"]


def _fmt_date(iso):
    if not iso:
        return ""
    try:
        import datetime as _dt
        d = _dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(_ATHENS)
        return f"{d.day} {MONTHS_EL[d.month-1]} {d.year}"
    except Exception:
        return iso or ""


def item_block(it):
    title = it.get("greek_title") or it.get("title") or ""
    link = it.get("url") or "#"
    meta = f"<span class='src'>{esc(it.get('source',''))}</span>"
    if it.get("technical"):
        meta += "<span class='tech'>τεχνικό</span>"
    meta += f"<span class='dot'>·</span><span>{esc(_fmt_date(it.get('published_at')))}</span>"
    for t in (it.get("topics") or [])[:3]:
        meta += f"<span class='dot'>·</span><span>{esc(t)}</span>"
    if (it.get("media") or {}).get("video_id"):
        meta += f"<span class='dot'>·</span><span>βίντεο</span>"
    return (
        f"<article class='item'><div class='meta'>{meta}</div>"
        f"<h2><a href='{esc(link)}'>{esc(title)}</a></h2>"
        f"<p class='summary'>{esc(it.get('greek_summary') or '')}</p></article>"
    )


def _head(title):
    return (
        "<!DOCTYPE html><html lang='el'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{esc(title)}</title>"
        "<link rel='icon' href=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Ccircle cx='12' cy='12' r='9' fill='%230b0e14'/%3E%3Ccircle cx='12' cy='12' r='6' fill='none' stroke='%23e8b04a' stroke-width='2'/%3E%3Ccircle cx='12' cy='12' r='2.2' fill='%23e8b04a'/%3E%3C/svg%3E\">"
        "<link rel='apple-touch-icon' href='/apple-touch-icon.png'>"
        "<meta name='apple-mobile-web-app-title' content='Argus'>"
        "<link rel='stylesheet' href='/style.css'>"
        "<script defer src='/site.js'></script></head><body>"
        "<canvas id='stars'></canvas>"
    )


def _nav(num_issues=None, has_dailies=True):
    archive = f"<a href='/archive.html'>Αρχείο ({num_issues})</a>" if num_issues is not None else "<a href='/archive.html'>Αρχείο</a>"
    daily = "<a href='/daily.html'>Καθημερινά</a>" if has_dailies else ""
    return (
        "<header><div class='wrap'><span style='display:inline-flex;align-items:center;gap:.55rem'>"
        "<a class='logo' href='/'>ARG<i>U</i>S</a><span class='eye' aria-hidden='true'></span></span>"
        f"<nav>{daily}{archive}<a href='https://toolbout.com' target='_blank' rel='noopener'>Σύγκριση εργαλείων</a><a href='/feed.xml'>RSS</a><a href='/feed.json'>JSON</a></nav></div></header>"
    )


def _footer():
    return (
        "<footer><div class='wrap'><div class='foot'>"
        "<span class='brand'>ARG<i>U</i>S</span><span>Καθημερινά & εβδομαδιαία νέα τεχνητής νοημοσύνης</span>"
        "<nav><a href='https://toolbout.com' target='_blank' rel='noopener'>Σύγκριση εργαλείων</a><a href='/feed.xml'>RSS</a><a href='/feed.json'>JSON</a></nav>"
        "</div></div></footer>"
    )


def _hero(latest):
    return (
        "<div class='hero'>"
        f"<time>{esc(latest.get('date_from',''))} → {esc(latest.get('date_to',''))}</time>"
        f"<h1>{esc(week_title(latest))}</h1>"
        "</div>"
    )


def _editorial(latest):
    return (
        "<section class='editorial'><h2>Editorial</h2>"
        f"<p>{esc(latest.get('editorial',''))}</p></section>"
    )


# --- daily brief renderers -------------------------------------------------


def daily_title(daily):
    return f"Σημερινή σύνοψη #{daily['number']} — {_fmt_date(daily.get('day'))}"


def daily_hero(daily):
    return (
        "<div class='hero'>"
        f"<time>{esc(_fmt_date(daily.get('day')))} · σημερινή ενημέρωση</time>"
        f"<h1>{esc(daily_title(daily))}</h1>"
        "</div>"
    )


def daily_editorial(daily):
    return (
        "<section class='editorial'><h2>Σύνοψη</h2>"
        f"<p>{esc(daily.get('editorial',''))}</p></section>"
    )


def weekly_tease(latest):
    if not latest:
        return ""
    return (
        "<section class='editorial' style='border-top:2px solid var(--line);margin-top:2.4rem'>"
        "<h2>Εβδομαδιαίο τεύχος</h2>"
        f"<p><a href='/issues/{esc(latest['week'])}.html'>{esc(week_title(latest))}</a> — "
        f"{len(latest.get('items', []))} θέματα (πλήρης ανάλυση στο τεύχος).</p></section>"
    )


def render_index(dailies, latest, num_issues):
    if not dailies and not latest:
        out = [_head("Argus"), _nav(num_issues, has_dailies=False)]
        out.append("<main><div class='wrap'>")
        out.append("<div class='hero'><h1>Argus</h1></div>")
        out.append("</div></main>")
        out.append(_footer())
        out.append("</body></html>")
        return "\n".join(out)
    title = f"{daily_title(dailies[0])} | Argus" if dailies else f"{week_title(latest)} | Argus"
    out = [_head(title), _nav(num_issues, has_dailies=bool(dailies))]
    if not dailies:
        # no daily brief yet -> fall back to the weekly issue as the homepage
        out.append("<main><div class='wrap'>")
        out.append(_hero(latest))
        out.append(_editorial(latest))
        out.append("</div><div class='wrap wide grid'>")
        for it in latest.get("items", []):
            out.append(item_block(it))
        out.append("</div></main>")
        out.append(_footer())
        out.append("</body></html>")
        return "\n".join(out)

    latest_d = dailies[0]
    out.append("<main><div class='wrap'>")
    out.append(daily_hero(latest_d))
    out.append(daily_editorial(latest_d))
    out.append("</div><div class='wrap wide grid'>")
    for it in latest_d.get("items", []):
        out.append(item_block(it))
    out.append("</div>")
    out.append("<div class='wrap'>")
    out.append(weekly_tease(latest))
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_daily_page(daily):
    out = [_head(f"{daily_title(daily)} | Argus"), _nav()]
    out.append("<main><div class='wrap'>")
    out.append(daily_hero(daily))
    out.append(daily_editorial(daily))
    out.append("</div><div class='wrap wide grid'>")
    for it in daily.get("items", []):
        out.append(item_block(it))
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_daily_index(dailies):
    out = [_head("Καθημερινές | Argus"), _nav()]
    out.append("<main><div class='wrap'>")
    out.append("<div class='hero'><time>Καθημερινά δελτία</time><h1>Καθημερινές</h1></div>")
    for d in dailies:
        out.append(
            f"<article class='item'><div class='meta'><span class='src'>ΚΑΘΗΜΕΡΙΝΑ #{d['number']}</span>"
            f"<span class='dot'>·</span><span>{esc(_fmt_date(d['day']))}</span>"
            f"<span class='dot'>·</span><span>{len(d.get('items', []))} items</span></div>"
            f"<h2><a href='/daily/{esc(d['day'])}.html'>{esc(daily_title(d))}</a></h2></article>"
        )
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_archive(issues, dailies):
    out = [_head("Αρχείο | Argus"), _nav(len(issues) if issues else None, has_dailies=bool(dailies))]
    out.append("<main><div class='wrap'>")
    out.append("<div class='hero'><time>Όλα τα τεύχη</time><h1>Αρχείο</h1></div>")
    if dailies:
        out.append("<section class='editorial'><h2>Καθημερινά</h2></section>")
        for d in dailies:
            out.append(
                f"<article class='item'><div class='meta'><span class='src'>ΚΑΘΗΜΕΡΙΝΑ #{d['number']}</span>"
                f"<span class='dot'>·</span><span>{esc(_fmt_date(d['day']))}</span>"
                f"<span class='dot'>·</span><span>{len(d.get('items', []))} items</span></div>"
                f"<h2><a href='/daily/{esc(d['day'])}.html'>{esc(daily_title(d))}</a></h2></article>"
            )
    out.append("<section class='editorial'><h2>Εβδομαδιαία τεύχη</h2></section>")
    for issue in issues:
        out.append(
            f"<article class='item'><div class='meta'><span class='src'>ΤΕΥΧΟΣ {issue['number']}</span>"
            f"<span class='dot'>·</span><span>{esc(issue['week'])}</span>"
            f"<span class='dot'>·</span><span>{len(issue.get('items', []))} items</span></div>"
            f"<h2><a href='/issues/{esc(issue['week'])}.html'>{esc(week_title(issue))}</a></h2></article>"
        )
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_issue_html(issue, index, has_dailies=True):
    out = [_head(f"{week_title(issue)} | Argus"), _nav(has_dailies=has_dailies)]
    out.append("<main><div class='wrap'>")
    out.append(_hero(issue))
    out.append(_editorial(issue))
    out.append("</div><div class='wrap wide grid'>")
    for it in issue.get("items", []):
        out.append(item_block(it))
    out.append("</div></main>")
    out.append(_footer())
    out.append("</body></html>")
    return "\n".join(out)


def render_rss(latest):
    def pub_date(s):
        try:
            return datetime.fromisoformat(s).strftime("%a, %d %b %Y %H:%M:%S +0000")
        except Exception:
            return datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S +0000")
    items_xml = ""
    for it in latest.get("items", []):
        guid = it.get("url") or it.get("id")
        title = it.get("greek_title") or it.get("title") or ""
        items_xml += (
            "<item>"
            f"<title>{esc(title)}</title>"
            f"<link>{esc(it.get('url', ''))}</link>"
            f"<guid>{esc(guid)}</guid>"
            f"<pubDate>{pub_date(it.get('published_at'))}</pubDate>"
            f"<description>{esc(it.get('greek_summary') or '')}</description>"
            "</item>"
        )
    base = config.get_env("SITE_BASE_URL", "http://46.225.237.118").rstrip("/")
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<rss version='2.0'><channel>"
        "<title>Argus</title>"
        f"<link>{base}/</link>"
        "<description>Εβδομαδιαία νέα τεχνητής νοημοσύνης στα ελληνικά</description>"
        f"<lastBuildDate>{pub_date(latest.get('published_at'))}</lastBuildDate>"
        f"{items_xml}</channel></rss>"
    )


def render_rss_daily(daily):
    def pub_date(s):
        try:
            return datetime.fromisoformat(s).strftime("%a, %d %b %Y %H:%M:%S +0000")
        except Exception:
            return datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S +0000")
    items_xml = ""
    for it in daily.get("items", []):
        guid = it.get("url") or it.get("id")
        title = it.get("greek_title") or it.get("title") or ""
        items_xml += (
            "<item>"
            f"<title>{esc(title)}</title>"
            f"<link>{esc(it.get('url', ''))}</link>"
            f"<guid>{esc(guid)}</guid>"
            f"<pubDate>{pub_date(it.get('published_at'))}</pubDate>"
            f"<description>{esc(it.get('greek_summary') or '')}</description>"
            "</item>"
        )
    base = config.get_env("SITE_BASE_URL", "http://46.225.237.118").rstrip("/")
    return (
        "<?xml version='1.0' encoding='UTF-8'?>"
        "<rss version='2.0'><channel>"
        "<title>Argus — Καθημερινά</title>"
        f"<link>{base}/daily.html</link>"
        "<description>Ημερήσια νέα τεχνητής νοημοσύνης στα ελληνικά</description>"
        f"<lastBuildDate>{pub_date(daily.get('published_at'))}</lastBuildDate>"
        f"{items_xml}</channel></rss>"
    )


def render_jsonfeed(latest):
    base = config.get_env("SITE_BASE_URL", "http://46.225.237.118").rstrip("/")
    items = []
    for it in latest.get("items", []):
        items.append({
            "id": it.get("id") or it.get("url"),
            "url": it.get("url"),
            "title": it.get("greek_title") or it.get("title"),
            "summary": it.get("greek_summary"),
            "date_published": it.get("published_at"),
            "tags": it.get("topics", []),
        })
    return json.dumps({
        "version": "https://jsonfeed.org/version/1.1",
        "title": "Argus",
        "home_page_url": f"{base}/",
        "feed_url": f"{base}/feed.json",
        "description": "Εβδομαδιαία νέα τεχνητής νοημοσύνης στα ελληνικά",
        "items": items,
    }, ensure_ascii=False, indent=2)


def main():
    issues, dailies = [], []

    if ISSUES.is_dir():
        for p in sorted(ISSUES.glob("*.json")):
            try:
                issues.append(json.loads(p.read_text()))
            except Exception as exc:
                print(f"[render] skip {p.name}: {exc}", file=sys.stderr)
    if DAILY.is_dir():
        for p in sorted(DAILY.glob("*.json")):
            try:
                dailies.append(json.loads(p.read_text()))
            except Exception as exc:
                print(f"[render] skip {p.name}: {exc}", file=sys.stderr)

    if not issues and not dailies:
        sys.exit("[render] nothing to render (no weekly issues, no daily briefs)")

    issues.sort(key=lambda i: i.get("number", 0))
    dailies.sort(key=lambda d: d.get("day", ""), reverse=True)  # newest first
    latest = issues[-1] if issues else None
    n = len(issues)

    SITE.mkdir(parents=True, exist_ok=True)
    _icon = _REPO / "assets" / "apple-touch-icon.png"
    if _icon.is_file():
        shutil.copyfile(_icon, SITE / "apple-touch-icon.png")
    (SITE / "index.html").write_text(render_index(dailies, latest, n))
    (SITE / "archive.html").write_text(render_archive(issues, dailies))
    if dailies:
        (SITE / "daily.html").write_text(render_daily_index(dailies))
        (SITE / "feed-daily.xml").write_text(render_rss_daily(dailies[0]))
    if latest:
        (SITE / "feed.xml").write_text(render_rss(latest))
        (SITE / "feed.json").write_text(render_jsonfeed(latest))
    (SITE / "style.css").write_text(STYLE)
    (SITE / "site.js").write_text(SITE_JS)

    # Weekly per-issue pages under site/issues/
    (SITE / "issues").mkdir(parents=True, exist_ok=True)
    for i, issue in enumerate(issues, 1):
        (SITE / "issues" / f"{issue['week']}.html").write_text(render_issue_html(issue, i, has_dailies=bool(dailies)))

    # Daily per-day pages under site/daily/
    if dailies:
        (SITE / "daily").mkdir(parents=True, exist_ok=True)
        for daily in dailies:
            (SITE / "daily" / f"{daily['day']}.html").write_text(render_daily_page(daily))

    print(
        f"[render] wrote {len(issues)} weekly issue(s) + {len(dailies)} daily brief(s) + index/archive/feeds -> {SITE}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
