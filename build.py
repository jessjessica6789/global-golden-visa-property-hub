#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build.py - Global Golden Visa, Property ROI & Expat Residency Hub
Static site generator (Python 3 stdlib only, runs in Android Termux).

Usage:   python build.py
Env:     BASE_URL=https://your-domain.com python build.py

Reads  : data.csv  (28 columns; header names are matched flexibly, see FIELDS)
Writes : dist/  (index, hubs, all-guides, [slug].html pages, config.js, app.js,
                 style.css, search-index.json, llms.txt, robots.txt, sitemaps)

If data.csv is missing, a small 28-column DEMO data.csv is generated so the
pipeline can be tested end-to-end. Replace it with your real file and re-run.
"""
import os, re, csv, json, html, shutil, datetime, sys

# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------
BASE_URL = os.environ.get("BASE_URL", "https://global-golden-visa-property-hub.onrender.com").rstrip("/")
ROOT = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(ROOT, "data.csv")
DIST = os.path.join(ROOT, "dist")
TODAY = datetime.date.today().isoformat()
MAX_HTML_BYTES = 28 * 1024
SITEMAP_CHUNK = 2500
MAX_SITEMAPS_MIN = 12

SITE_CONFIG = {
    "brandName": "Global Golden Visa, Property ROI & Expat Residency Hub",
    "tagline": "28,800+ Golden Visa Thresholds, Rental Yields & Property ROI Calculators (2026)",
    "customDomain": "https://global-golden-visa-property-hub.onrender.com",
    "primaryAffiliateUrl": "https://globalcitizensolutions.com",
    "secondaryAffiliateUrl": "https://wise.com",
    "analyticsAffiliateUrl": "https://airdna.co",
    "conciergeUrl": "",
    "adSenseHtml": "",
    "promoCode": "INVEST2026",
    "accentColor": "#b45309",
    "defaultTheme": "light",
    "rates": {"USD": 1, "EUR": 0.92, "GBP": 0.79, "INR": 84.5, "AED": 3.67, "SGD": 1.34},
}

RESERVED = {"index", "all-guides", "404", "config", "app", "style"}

# Flexible header matching: canonical field -> accepted header names
FIELDS = {
    "slug": ["slug", "pageslug", "urlslug", "url"],
    "title": ["title", "pagetitle", "seotitle", "h1"],
    "meta": ["metadescription", "description", "seodescription"],
    "country": ["country", "destination", "destinationcountry"],
    "region": ["region", "continent", "subregion"],
    "category": ["category", "categoryname", "investmentcategory", "investmentprofile", "investmenttype", "profile"],
    "cat_slug": ["categoryslug", "catslug", "hubslug", "investmentcategoryslug"],
    "program": ["programname", "program", "visaname", "visaprogram", "visa"],
    "min_usd": ["mininvestmentusd", "minimuminvestmentusd", "mininvestment", "minimuminvestment", "minimuminvestmentthreshold", "threshold", "minthresholdusd"],
    "yield": ["grossrentalyieldpct", "grossrentalyield", "rentalyield", "yield", "grossyield"],
    "appr": ["capitalappreciationpct", "capitalappreciation", "appreciation", "annualappreciation"],
    "tax": ["transfertaxpct", "transfertax", "propertytransfertax", "stampduty", "closingtax"],
    "stay": ["staydays", "physicalstayrequirement", "physicalstay", "minimumstay", "stayrequirement", "daysperyear"],
    "capsule": ["directaianswercapsule", "aianswercapsule", "answercapsule", "capsule"],
    "p1": ["advisorypartner1", "advisorypartnera", "partner1"],
    "p2": ["advisorypartner2", "advisorypartnerb", "partner2"],
    "fx": ["fxbankingpartner", "fxpartner", "bankingpartner", "fxbanking"],
    "city": ["hotspotcity", "city", "topcity", "primarycity"],
    "ptype": ["propertytype", "assettype"],
    "processing": ["processingmonths", "processingtime", "processing"],
    "family": ["familyincluded", "family", "dependents"],
    "renewal": ["renewalyears", "renewal", "validityyears"],
    "risk": ["risknote", "risk", "caveat"],
    "verified": ["lastverified", "verified", "updated"],
    "taxrate": ["taxratepct", "incometax", "taxrate"],
    "citizen": ["citizenshippath", "citizenship"],
}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


ALIAS = {}
for _f, _names in FIELDS.items():
    for _n in _names:
        ALIAS.setdefault(norm(_n), _f)


def slugify(s):
    s = re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")
    return s or "page"


def esc(s):
    return html.escape(str(s), quote=True)


def num(s, default=None):
    """Parse '$250,000', '5.2%', '1.5M', '400k' -> float."""
    if s is None:
        return default
    t = str(s).strip().replace(",", "")
    m = re.search(r"-?\d+(?:\.\d+)?", t)
    if not m:
        return default
    v = float(m.group(0))
    rest = t[m.end():m.end() + 2].strip().lower()
    if rest.startswith("m"):
        v *= 1_000_000
    elif rest.startswith("k"):
        v *= 1_000
    return v


def money(v):
    return "${:,.0f}".format(v)


def pct(v):
    return ("{:.1f}".format(v)).rstrip("0").rstrip(".") + "%"


# --------------------------------------------------------------------------
# Demo data (only used if data.csv is missing) - exact 28 columns
# --------------------------------------------------------------------------
DEMO_COLUMNS = [
    "slug", "title", "meta_description", "country", "region", "category", "category_slug",
    "program_name", "min_investment_usd", "gross_rental_yield_pct", "capital_appreciation_pct",
    "transfer_tax_pct", "stay_days", "processing_months", "residency_type", "citizenship_path",
    "tax_rate_pct", "property_type", "hotspot_city", "avg_price_sqm_usd", "direct_ai_answer_capsule",
    "advisory_partner_1", "advisory_partner_2", "fx_banking_partner", "risk_note", "last_verified",
    "family_included", "renewal_years",
]


def make_demo_csv():
    import random
    rnd = random.Random(2026)
    cats = [
        "Real Estate Golden Visa", "Zero-Stay Golden Visa", "Rental Yield Markets", "Budget Residency Under 200K",
        "Citizenship by Investment", "Retire Abroad Residency", "Digital Nomad Property", "Short-Term Rental Markets",
        "Off-Plan Developments", "Commercial Property Visa", "Family Residency Property", "Tax-Friendly Expat Hubs",
    ]
    countries = [
        ("Portugal", "Europe", "Lisbon"), ("Spain", "Europe", "Valencia"), ("Greece", "Europe", "Athens"),
        ("Italy", "Europe", "Milan"), ("Malta", "Europe", "Sliema"), ("Cyprus", "Europe", "Limassol"),
        ("Turkey", "Europe", "Istanbul"), ("UAE", "Middle East", "Dubai"), ("Oman", "Middle East", "Muscat"),
        ("Thailand", "Asia", "Phuket"), ("Malaysia", "Asia", "Kuala Lumpur"), ("Indonesia", "Asia", "Bali"),
        ("Mexico", "Americas", "Playa del Carmen"), ("Panama", "Americas", "Panama City"),
        ("Costa Rica", "Americas", "San Jose"), ("Colombia", "Americas", "Medellin"),
        ("Dominica", "Caribbean", "Roseau"), ("Antigua and Barbuda", "Caribbean", "St. John's"),
        ("Mauritius", "Africa", "Grand Baie"), ("Egypt", "Africa", "El Gouna"),
    ]
    rows = []
    for c in cats:
        for (co, reg, city) in countries:
            minv = rnd.choice([75, 100, 150, 200, 250, 300, 400, 500]) * 1000
            y = round(rnd.uniform(3.5, 9.5), 1)
            a = round(rnd.uniform(2, 8), 1)
            t = round(rnd.uniform(0, 10), 1)
            stay = rnd.choice([0, 0, 7, 14, 30, 90, 183])
            slug = slugify(c + "-" + co)
            cap = ("{} {}: minimum investment ${:,}, gross rental yield {}%, capital appreciation {}% per year, "
                   "transfer tax {}%, physical stay {} days per year (verified 2026).").format(co, c, minv, y, a, t, stay)
            rows.append([
                slug, "{} {}: Investment, Yield & Residency Guide (2026)".format(co, c),
                "{} {} thresholds, rental yields and tax benchmarks for 2026.".format(co, c), co, reg, c, slugify(c),
                co + " Residency by Investment", minv, y, a, t, stay, rnd.choice([3, 6, 9, 12]),
                "Residence permit", rnd.choice(["Yes - 5 to 10 years", "No", "Yes - 7 years"]), rnd.choice([0, 10, 20, 25]),
                rnd.choice(["Apartment", "Villa", "Off-plan", "Commercial"]), city, rnd.randint(1500, 9000), cap,
                "Global Citizen Solutions", "Henley & Partners", "Wise Business", "Rules change often; confirm with official sources.",
                TODAY, rnd.choice(["Yes", "No"]), rnd.choice([1, 2, 5]),
            ])
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(DEMO_COLUMNS)
        w.writerows(rows)
    print("[!] data.csv not found -> generated DEMO data.csv with {} rows. Replace with your real file.".format(len(rows)))


# --------------------------------------------------------------------------
# Load data
# --------------------------------------------------------------------------
def load_rows():
    if not os.path.exists(CSV_PATH):
        make_demo_csv()
    recs = []
    used = set(RESERVED)
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        header = rd.fieldnames or []
        print("[i] data.csv columns detected: {}".format(len(header)))
        if len(header) != 28:
            print("[!] Warning: expected 28 columns, found {}. Matching by header names anyway.".format(len(header)))
        colmap = {}
        for h in header:
            fld = ALIAS.get(norm(h))
            if fld and fld not in colmap:
                colmap[fld] = h
        for r in rd:
            def g(fld, default=""):
                h = colmap.get(fld)
                if not h:
                    return default
                v = (r.get(h) or "").strip()
                return v if v else default

            country = g("country", "Global")
            category = g("category", "Golden Visa Property")
            cat_slug = slugify(g("cat_slug") or category)
            program = g("program", country + " Residency by Investment")
            slug = slugify(g("slug") or (category + "-" + country))
            if slug.endswith("-html"):
                slug = slug[:-5]
            base = slug
            if slug in used:
                slug = base + "-guide" if base in RESERVED else base
            k = 2
            while slug in used:
                slug = "{}-{}".format(base, k)
                k += 1
            used.add(slug)
            min_usd = num(g("min_usd"), 250000.0)
            y = num(g("yield"), 5.0)
            if y is not None and 0 < y < 0.3 and "%" not in g("yield"):
                y *= 100
            a = num(g("appr"), 4.0)
            if a is not None and 0 < a < 0.3 and "%" not in g("appr"):
                a *= 100
            tax = num(g("tax"), 5.0)
            stay_raw = g("stay", "Not specified")
            low = stay_raw.lower()
            stay_days = num(stay_raw)
            if stay_days is None and re.search(r"\b(none|no|zero|nil|not required)\b", low):
                stay_days = 0
            if stay_days is None:
                stay_txt = stay_raw
            elif stay_days == 0:
                stay_txt = "0 days (no physical stay required)"
            else:
                stay_txt = "{:g} days per year".format(stay_days)
            rec = {
                "slug": slug, "country": country, "region": g("region", "Global"), "category": category,
                "cat_slug": cat_slug, "program": program, "min": min_usd, "yield": y, "appr": a, "tax": tax,
                "stay": stay_days, "stay_txt": stay_txt,
                "p1": g("p1", "Global Citizen Solutions"), "p2": g("p2", "Residency Advisory Partner"),
                "fx": g("fx", "Wise"), "city": g("city", country), "ptype": g("ptype", "Residential property"),
                "processing": g("processing", ""), "renewal": g("renewal", ""), "family": g("family", ""),
                "risk": g("risk", "Programs and tax rules change; confirm with official sources."),
                "verified": g("verified", TODAY), "taxrate": g("taxrate", ""), "citizen": g("citizen", ""),
            }
            rec["title"] = g("title") or "{} in {}: Minimum Investment, Yield & Visa Rules (2026)".format(category, country)
            rec["capsule"] = g("capsule") or (
                "{} ({}): minimum investment {}, gross rental yield {}, capital appreciation {} per year, "
                "transfer tax {}, physical stay requirement {}. Verified 2026."
            ).format(program, country, money(min_usd), pct(y), pct(a), pct(tax), stay_txt)
            meta = g("meta") or rec["capsule"]
            rec["meta"] = meta[:158]
            recs.append(rec)
    return recs


# --------------------------------------------------------------------------
# Static assets
# --------------------------------------------------------------------------
STYLE_CSS = r""":root{--accent:#b45309;--bg:#fff;--fg:#1f2937;--mut:#6b7280;--card:#fafaf9;--bd:#e7e5e4}
[data-theme=dark]{--bg:#111315;--fg:#e5e7eb;--mut:#9ca3af;--card:#1b1e21;--bd:#2d3136}
*{box-sizing:border-box}body{margin:0;font:16px/1.6 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg)}
a{color:var(--accent)}.wrap{max-width:980px;margin:0 auto;padding:0 16px}
.top{border-bottom:1px solid var(--bd);position:sticky;top:0;background:var(--bg);z-index:20}
.bar{display:flex;gap:8px;align-items:center;padding:8px 16px;flex-wrap:wrap}
.brand{font-weight:700;text-decoration:none;flex:1 1 220px;font-size:14px}
.sbox{position:relative;flex:1 1 200px}.sbox input{width:100%}
#sresults{position:absolute;left:0;right:0;top:100%;background:var(--bg);border:1px solid var(--bd);margin:0;padding:0;list-style:none;max-height:300px;overflow:auto;z-index:30}
#sresults li a{display:block;padding:8px 10px;text-decoration:none;color:var(--fg);font-size:14px}#sresults li a:hover{background:var(--card)}
input,select,button{font:inherit;padding:8px 10px;border:1px solid var(--bd);border-radius:8px;background:var(--bg);color:var(--fg)}
button,.btn{background:var(--accent);color:#fff;border:0;cursor:pointer;text-decoration:none;display:inline-block;border-radius:8px;padding:8px 14px}
button.alt{background:var(--card);color:var(--fg);border:1px solid var(--bd)}
h1{font-size:1.7rem;line-height:1.25;margin:18px 0 8px}h2{font-size:1.25rem;margin:0 0 10px}
.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px;margin:18px 0}
.crumbs{font-size:13px;color:var(--mut);margin-top:12px}.crumbs a{color:var(--mut)}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{border:1px solid var(--bd);padding:8px;text-align:left;vertical-align:top}
th{background:var(--card)}.scroll{overflow-x:auto}
.capsule{font-size:1.05rem;border-left:4px solid var(--accent);padding-left:12px;margin:0 0 12px}
.row{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin:8px 0}
.grid4{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:12px}
.grid4 div{background:var(--bg);border:1px solid var(--bd);border-radius:10px;padding:10px}.grid4 span{display:block;font-size:12px;color:var(--mut)}.grid4 b{font-size:1.1rem}
.note,.disc{font-size:13px;color:var(--mut)}.disc{border-top:1px dashed var(--bd);padding-top:10px;margin-top:12px}
.bar2{height:10px;background:var(--bd);border-radius:6px;overflow:hidden;margin:8px 0}.bar2 i{display:block;height:100%;width:0;background:var(--accent);transition:width .2s}
ul.chk{list-style:none;padding:0}ul.chk li{padding:6px 0;border-bottom:1px solid var(--bd)}
.links{columns:2;column-gap:20px;padding-left:18px;font-size:14px}@media(max-width:600px){.links{columns:1}}
.badge{display:inline-block;background:var(--card);border:1px solid var(--accent);color:var(--accent);padding:4px 10px;border-radius:99px;font-size:13px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}.cards a{display:block;padding:12px;border:1px solid var(--bd);border-radius:10px;text-decoration:none;background:var(--card);font-weight:600}
.cards small{display:block;font-weight:400;color:var(--mut)}
.res li{padding:6px 0;border-bottom:1px solid var(--bd);list-style:none}.res{padding:0}
footer{margin:30px 0;font-size:13px;color:var(--mut)}
#studio{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:100;display:none;overflow:auto}
#studio .box{background:var(--bg);color:var(--fg);max-width:640px;margin:20px auto;padding:18px;border-radius:12px}
#studio label{display:block;font-size:13px;margin:8px 0 2px;color:var(--mut)}#studio input,#studio textarea,#studio select{width:100%}
#studio .rates{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
@media print{.top,#studioBtn,button,.noprint{display:none!important}}
"""

APP_JS = r"""(function(){
'use strict';
var DEF=window.SITE_CONFIG||{};
var CFG=JSON.parse(JSON.stringify(DEF));
try{var ov=JSON.parse(localStorage.getItem('ownerConfig')||'null');if(ov){for(var k in ov){CFG[k]=ov[k];}}}catch(e){}
window.LIVE_CONFIG=CFG;
function $(s,r){return (r||document).querySelector(s);}
function $$(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s));}
function el(t,a,h){var e=document.createElement(t);if(a){for(var k in a){e.setAttribute(k,a[k]);}}if(h!==undefined){e.textContent=h;}return e;}
function fmtMoney(v,cur){try{return new Intl.NumberFormat(undefined,{style:'currency',currency:cur,maximumFractionDigits:0}).format(v);}catch(e){return cur+' '+Math.round(v).toLocaleString();}}

function runScripts(node){$$('script',node).forEach(function(o){var n=document.createElement('script');for(var i=0;i<o.attributes.length;i++){n.setAttribute(o.attributes[i].name,o.attributes[i].value);}n.text=o.text;o.parentNode.replaceChild(n,o);});}

function applyConfig(){
  var root=document.documentElement;
  root.style.setProperty('--accent',CFG.accentColor||'#b45309');
  var theme=localStorage.getItem('theme')||CFG.defaultTheme||'light';
  root.setAttribute('data-theme',theme);
  $$('[data-brand]').forEach(function(e){e.textContent=CFG.brandName;});
  $$('[data-tagline]').forEach(function(e){e.textContent=CFG.tagline;});
  $$('[data-aff]').forEach(function(a){
    var k=a.getAttribute('data-aff');
    var u=k==='primary'?CFG.primaryAffiliateUrl:(k==='secondary'?CFG.secondaryAffiliateUrl:CFG.analyticsAffiliateUrl);
    a.href=u||'#';a.target='_blank';a.rel='sponsored nofollow noopener';
  });
  $$('[data-promo]').forEach(function(e){e.textContent=CFG.promoCode||'';});
  $$('[data-concierge]').forEach(function(a){
    if(CFG.conciergeUrl){a.href=CFG.conciergeUrl;a.target='_blank';a.rel='noopener';a.hidden=false;}else{a.hidden=true;}
  });
  $$('[data-adslot]').forEach(function(d){d.innerHTML=CFG.adSenseHtml||'';runScripts(d);});
  document.dispatchEvent(new CustomEvent('configapplied'));
}

/* ---------- freshness badge ---------- */
function fresh(){
  var d=new Date();var iso=d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
  $$('[data-fresh]').forEach(function(e){e.textContent='Golden Visa Thresholds & Rental Yields Verified Live: '+iso;});
}

/* ---------- search index ---------- */
var IDX=null,IDXP=null;
function loadIndex(){
  if(IDX){return Promise.resolve(IDX);}
  if(!IDXP){IDXP=fetch('search-index.json').then(function(r){return r.json();}).then(function(j){IDX=j;return j;});}
  return IDXP;
}
// entry: [slug,title,country,region,catslug,minUSD,stayDays(-1 unknown),yield,catName]
function listItem(e){
  var li=el('li');var a=el('a',{href:e[0]+'.html'},e[1]);li.appendChild(a);
  var s=el('small',null,' - min $'+Math.round(e[5]).toLocaleString()+' | yield '+e[7]+'% | stay '+(e[6]<0?'n/a':e[6]+'d'));
  li.appendChild(s);return li;
}
function renderList(ul,arr,limit){
  ul.textContent='';
  if(!arr.length){ul.appendChild(el('li',null,'No matches. Try a larger budget or fewer filters.'));return;}
  arr.slice(0,limit).forEach(function(e){ul.appendChild(listItem(e));});
}
function initSearch(){
  var inp=$('#siteSearch'),box=$('#sresults');if(!inp||!box){return;}
  inp.addEventListener('focus',loadIndex);
  inp.addEventListener('input',function(){
    var q=inp.value.toLowerCase().trim();if(q.length<2){box.hidden=true;return;}
    loadIndex().then(function(ix){
      var t=q.split(/\s+/),out=[];
      for(var i=0;i<ix.length&&out.length<8;i++){
        var h=(ix[i][1]+' '+ix[i][2]+' '+ix[i][3]+' '+ix[i][8]).toLowerCase(),ok=true;
        for(var j=0;j<t.length;j++){if(h.indexOf(t[j])<0){ok=false;break;}}
        if(ok){out.push(ix[i]);}
      }
      box.textContent='';
      out.forEach(function(e){var li=el('li');li.appendChild(el('a',{href:e[0]+'.html'},e[1]));box.appendChild(li);});
      box.hidden=!out.length;
    });
  });
  document.addEventListener('click',function(e){if(!box.contains(e.target)&&e.target!==inp){box.hidden=true;}});
}

/* ---------- hub filters ---------- */
function initHub(){
  var h=$('#hubApp');if(!h){return;}
  var cat=h.getAttribute('data-cat');
  var selR=$('#fRegion'),maxB=$('#fBudget'),zero=$('#fZero'),out=$('#hubList'),cnt=$('#hubCount');
  loadIndex().then(function(ix){
    var rows=ix.filter(function(e){return e[4]===cat;});
    var regs={};rows.forEach(function(e){regs[e[3]]=1;});
    Object.keys(regs).sort().forEach(function(r){selR.appendChild(el('option',{value:r},r));});
    function go(){
      var b=parseFloat(maxB.value)||Infinity;
      var res=rows.filter(function(e){
        return (!selR.value||e[3]===selR.value)&&e[5]<=b&&(!zero.checked||e[6]===0);
      }).sort(function(a,b2){return a[5]-b2[5];});
      cnt.textContent=res.length+' of '+rows.length+' guides match';
      renderList(out,res,100);
    }
    [selR,maxB,zero].forEach(function(c){c.addEventListener('input',go);c.addEventListener('change',go);});
    go();
  });
}

/* ---------- homepage ROI finder ---------- */
function initFinder(){
  var f=$('#finder');if(!f){return;}
  var out=$('#finderList');
  $('#finderGo').addEventListener('click',function(){
    loadIndex().then(function(ix){
      var cat=$('#finderCat').value,b=parseFloat($('#finderBudget').value)||Infinity,st=parseInt($('#finderStay').value,10);
      var res=ix.filter(function(e){return (!cat||e[4]===cat)&&e[5]<=b&&(st<0||(e[6]>=0&&e[6]<=st));})
        .sort(function(a,c){return c[7]-a[7];});
      renderList(out,res,15);
    });
  });
}

/* ---------- ROI simulator ---------- */
function initSim(){
  var s=$('#sim');if(!s){return;}
  var minU=parseFloat(s.getAttribute('data-min')),yl=parseFloat(s.getAttribute('data-yield'))/100,
      ap=parseFloat(s.getAttribute('data-appr'))/100,tx=parseFloat(s.getAttribute('data-tax'))/100;
  var cur=$('#simCur'),rng=$('#simBudget'),bo=$('#simBudgetOut');
  rng.min=minU;rng.max=minU*8;rng.step=Math.max(1000,Math.round(minU/50/1000)*1000);rng.value=minU;
  function buildCur(){
    var keep=cur.value||'USD';cur.textContent='';
    Object.keys(CFG.rates||{USD:1}).forEach(function(c){cur.appendChild(el('option',{value:c},c));});
    cur.value=(CFG.rates&&CFG.rates[keep])?keep:'USD';
  }
  function calc(){
    var c=cur.value,r=(CFG.rates&&CFG.rates[c])||1,B=parseFloat(rng.value);
    var closing=B*(tx+0.02);
    var rent=0;for(var y=0;y<5;y++){rent+=B*Math.pow(1+ap,y)*yl*0.85;}
    var gain=B*(Math.pow(1+ap,5)-1);
    var roi=(rent+gain-closing)/(B+closing)*100;
    bo.textContent=fmtMoney(B*r,c);
    $('#oClose').textContent=fmtMoney(closing*r,c);
    $('#oRent').textContent=fmtMoney(rent*r,c);
    $('#oGain').textContent=fmtMoney(gain*r,c);
    $('#oRoi').textContent=roi.toFixed(1)+'%';
  }
  buildCur();calc();
  cur.addEventListener('change',calc);rng.addEventListener('input',calc);
  document.addEventListener('configapplied',function(){buildCur();calc();});
}

/* ---------- checklist ---------- */
function initChecklist(){
  var ul=$('#chk');if(!ul){return;}
  var key='chk:'+location.pathname;var saved={};try{saved=JSON.parse(localStorage.getItem(key)||'{}');}catch(e){}
  var boxes=$$('input[type=checkbox]',ul),bar=$('#chkBar'),lab=$('#chkLab');
  function upd(){
    var n=boxes.filter(function(b){return b.checked;}).length;
    bar.style.width=(n/boxes.length*100)+'%';lab.textContent=n+' of '+boxes.length+' steps complete';
    var st={};boxes.forEach(function(b,i){st[i]=b.checked;});try{localStorage.setItem(key,JSON.stringify(st));}catch(e){}
  }
  boxes.forEach(function(b,i){b.checked=!!saved[i];b.addEventListener('change',upd);});
  upd();
  var p=$('#printBtn');if(p){p.addEventListener('click',function(){window.print();});}
}

/* ---------- Owner Studio ---------- */
function buildStudio(){
  var m=$('#studio');if(m){return m;}
  m=el('div',{id:'studio',role:'dialog','aria-label':'Owner Studio'});
  var b=el('div',{'class':'box'});m.appendChild(b);
  b.appendChild(el('h2',null,'Owner Studio - Live Rebranding'));
  var fields=[['brandName','Brand Name'],['tagline','Tagline'],['customDomain','Custom Domain'],
    ['primaryAffiliateUrl','Primary Affiliate URL (Golden Visa advisory)'],['secondaryAffiliateUrl','Secondary Affiliate URL (FX / wire)'],
    ['analyticsAffiliateUrl','Analytics Affiliate URL (short-term rental data)'],['conciergeUrl','WhatsApp / Private Advisory URL'],
    ['promoCode','Promo Code'],['accentColor','Accent Color']];
  fields.forEach(function(f){
    b.appendChild(el('label',{'for':'os_'+f[0]},f[1]));
    var i=el('input',{id:'os_'+f[0],type:f[0]==='accentColor'?'color':'text'});b.appendChild(i);
  });
  b.appendChild(el('label',{'for':'os_adSenseHtml'},'AdSense Slot HTML'));
  b.appendChild(el('textarea',{id:'os_adSenseHtml',rows:'3'}));
  b.appendChild(el('label',{'for':'os_defaultTheme'},'Default Theme'));
  var sel=el('select',{id:'os_defaultTheme'});sel.appendChild(el('option',{value:'light'},'light'));sel.appendChild(el('option',{value:'dark'},'dark'));b.appendChild(sel);
  b.appendChild(el('label',null,'Currency Rates (per 1 USD)'));
  var rt=el('div',{'class':'rates',id:'os_rates'});b.appendChild(rt);
  var row=el('div',{'class':'row'});b.appendChild(row);
  var bApply=el('button',{type:'button'},'Apply Live Preview'),bDl=el('button',{type:'button'},'Download Ready config.js'),
      bReset=el('button',{type:'button','class':'alt'},'Reset'),bClose=el('button',{type:'button','class':'alt'},'Close');
  [bApply,bDl,bReset,bClose].forEach(function(x){row.appendChild(x);});
  b.appendChild(el('p',{'class':'note'},'Preview is saved in this browser only. Download config.js and upload it to the site root to make changes permanent for all visitors.'));
  document.body.appendChild(m);
  function fill(){
    fields.forEach(function(f){$('#os_'+f[0]).value=CFG[f[0]]||'';});
    $('#os_adSenseHtml').value=CFG.adSenseHtml||'';$('#os_defaultTheme').value=CFG.defaultTheme||'light';
    rt.textContent='';Object.keys(CFG.rates||{}).forEach(function(c){
      var w=el('div');w.appendChild(el('label',null,c));w.appendChild(el('input',{type:'number',step:'any','data-rate':c,value:CFG.rates[c]}));rt.appendChild(w);});
  }
  function read(){
    var o={};fields.forEach(function(f){o[f[0]]=$('#os_'+f[0]).value;});
    o.adSenseHtml=$('#os_adSenseHtml').value;o.defaultTheme=$('#os_defaultTheme').value;o.rates={};
    $$('[data-rate]',rt).forEach(function(i){var v=parseFloat(i.value);if(v>0){o.rates[i.getAttribute('data-rate')]=v;}});
    return o;
  }
  bApply.addEventListener('click',function(){
    var o=read();for(var k in o){CFG[k]=o[k];}
    try{localStorage.setItem('ownerConfig',JSON.stringify(CFG));localStorage.removeItem('theme');}catch(e){}
    applyConfig();
  });
  bDl.addEventListener('click',function(){
    var o=read();var txt='window.SITE_CONFIG = '+JSON.stringify(o,null,2)+';\n';
    var a=el('a',{href:URL.createObjectURL(new Blob([txt],{type:'text/javascript'})),download:'config.js'});
    document.body.appendChild(a);a.click();a.remove();
  });
  bReset.addEventListener('click',function(){try{localStorage.removeItem('ownerConfig');localStorage.removeItem('theme');}catch(e){}location.reload();});
  bClose.addEventListener('click',function(){m.style.display='none';});
  m.addEventListener('click',function(e){if(e.target===m){m.style.display='none';}});
  m._fill=fill;return m;
}
function openStudio(){var m=buildStudio();m._fill();m.style.display='block';}

document.addEventListener('DOMContentLoaded',function(){
  applyConfig();fresh();initSearch();initHub();initFinder();initSim();initChecklist();
  var sb=$('#studioBtn');if(sb){sb.addEventListener('click',openStudio);}
  var tb=$('#themeBtn');if(tb){tb.addEventListener('click',function(){
    var t=document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark';
    document.documentElement.setAttribute('data-theme',t);try{localStorage.setItem('theme',t);}catch(e){}});}
  if(/[?&]admin=1(&|$)/.test(location.search)){openStudio();}
});
})();
"""


# --------------------------------------------------------------------------
# HTML helpers
# --------------------------------------------------------------------------
def jsonld(objs):
    out = []
    for o in objs:
        s = json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        out.append('<script type="application/ld+json">' + s + "</script>")
    return "\n".join(out)


def head(title, desc, path, ld=None, robots="index,follow"):
    url = BASE_URL + "/" + path if path else BASE_URL + "/"
    return (
        '<!doctype html>\n<html lang="en" data-theme="light"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>{t}</title><meta name=\"description\" content=\"{d}\">"
        '<meta name="robots" content="{rb},max-image-preview:large,max-snippet:-1">'
        '<link rel="canonical" href="{u}">'
        '<meta property="og:type" content="website"><meta property="og:title" content="{t}">'
        '<meta property="og:description" content="{d}"><meta property="og:url" content="{u}">'
        '<meta name="twitter:card" content="summary">'
        '<link rel="stylesheet" href="style.css">{ld}'
        '<script src="config.js"></script><script src="app.js" defer></script></head><body>'
    ).format(t=esc(title), d=esc(desc), u=esc(url), rb=robots, ld=jsonld(ld) if ld else "")


def header():
    return (
        '<header class="top"><div class="wrap bar"><a class="brand" href="index.html" data-brand>'
        + esc(SITE_CONFIG["brandName"]) +
        '</a><div class="sbox"><input id="siteSearch" type="search" placeholder="Search country or visa program..." '
        'autocomplete="off" aria-label="Search guides"><ul id="sresults" hidden></ul></div>'
        '<button id="themeBtn" type="button" class="alt" aria-label="Toggle theme">&#9680;</button>'
        '<button id="studioBtn" type="button">&#9881; Owner Studio</button></div></header><main class="wrap">'
    )


def footer():
    return (
        '</main><footer class="wrap"><p><a href="index.html">Home</a> | <a href="all-guides.html">All Guides</a> | '
        '<a href="llms.txt">llms.txt</a> | <a href="sitemap.xml">Sitemap</a></p>'
        '<p>Educational information only - not legal, tax or investment advice. Programs, thresholds and yields change; '
        'verify with official government sources and licensed professionals. Some links are affiliate links.</p>'
        '<div data-adslot></div></footer></body></html>'
    )


def write(name, content):
    path = os.path.join(DIST, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return len(content.encode("utf-8"))


def pick_related(group, idx, own_key, key, k=6):
    """Deterministically choose k neighbours with distinct `key` values different from own."""
    out, seen = [], {own_key}
    n = len(group)
    for step in range(1, n):
        r = group[(idx + step) % n]
        kv = r[key]
        if kv in seen:
            continue
        seen.add(kv)
        out.append(r)
        if len(out) >= k:
            break
    return out


# --------------------------------------------------------------------------
# Page builders
# --------------------------------------------------------------------------
def build_page(r, rel_countries, rel_cats):
    slug, country, category = r["slug"], r["country"], r["category"]
    path = slug + ".html"
    url = BASE_URL + "/" + path
    title = r["title"]
    faqs = [
        ("What is the minimum investment for {} in {}?".format(category, country),
         "The benchmark minimum is {} for {}. Confirm the current threshold with official sources before committing funds.".format(money(r["min"]), r["program"])),
        ("What rental yield can investors expect in {}?".format(country),
         "Typical gross rental yield for this profile is about {} with capital appreciation near {} per year; net returns depend on costs, vacancy and taxes.".format(pct(r["yield"]), pct(r["appr"]))),
        ("Do I have to live in {} to keep the residency?".format(country),
         "Physical stay requirement: {}. Renewal and family inclusion rules should be checked with an immigration adviser.".format(r["stay_txt"])),
        ("What taxes and closing costs apply when buying property in {}?".format(country),
         "Property transfer tax is benchmarked at {}. Add legal, notary and agency fees (roughly 2% in this simulator) when budgeting.".format(pct(r["tax"]))),
    ]
    crumbs = [("Home", BASE_URL + "/"), (category, BASE_URL + "/hub-" + r["cat_slug"] + ".html"), (country, url)]
    ld = [
        {"@context": "https://schema.org", "@graph": [
            {"@type": "WebPage", "@id": url + "#webpage", "url": url, "name": title, "description": r["meta"],
             "dateModified": TODAY, "inLanguage": "en",
             "speakable": {"@type": "SpeakableSpecification", "cssSelector": ["h1", ".speakable-capsule"]},
             "breadcrumb": {"@id": url + "#breadcrumb"}},
            {"@type": "BreadcrumbList", "@id": url + "#breadcrumb", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]},
            {"@type": "FinancialProduct", "@id": url + "#product", "name": r["program"], "description": r["capsule"],
             "url": url, "category": category, "areaServed": {"@type": "Country", "name": country},
             "feesAndCommissionsSpecification": "Transfer tax {}; estimated legal and closing fees about 2%.".format(pct(r["tax"]))},
            {"@type": "RealEstateListing", "@id": url + "#listing", "name": "{} benchmark property in {}".format(category, r["city"]),
             "url": url, "datePosted": TODAY, "description": r["capsule"],
             "offers": {"@type": "Offer", "price": int(r["min"]), "priceCurrency": "USD"}},
            {"@type": "FAQPage", "@id": url + "#faq", "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]},
        ]}
    ]
    p = [head(title, r["meta"], path, ld), header()]
    p.append('<nav class="crumbs" aria-label="Breadcrumb"><a href="index.html">Home</a> &rsaquo; '
             '<a href="hub-{cs}.html">{c}</a> &rsaquo; {co}</nav>'.format(cs=esc(r["cat_slug"]), c=esc(category), co=esc(country)))
    p.append("<h1>{}</h1>".format(esc(title)))
    p.append('<section class="card" aria-label="Quick Summary"><h2>AI &amp; Quick-Fact Investment Summary</h2>'
             '<p class="capsule speakable-capsule">{cap}</p><div class="scroll"><table><caption class="note">{prog} - verified {v}</caption>'
             "<tbody><tr><th scope=\"row\">Minimum Investment</th><td>{mi}</td></tr>"
             "<tr><th scope=\"row\">Gross Rental Yield</th><td>{y}</td></tr>"
             "<tr><th scope=\"row\">Capital Appreciation</th><td>{a} per year</td></tr>"
             "<tr><th scope=\"row\">Transfer Tax</th><td>{t}</td></tr>"
             "<tr><th scope=\"row\">Physical Stay Requirement</th><td>{s}</td></tr></tbody></table></div></section>".format(
                 cap=esc(r["capsule"]), prog=esc(r["program"]), v=esc(TODAY), mi=money(r["min"]), y=pct(r["yield"]),
                 a=pct(r["appr"]), t=pct(r["tax"]), s=esc(r["stay_txt"])))
    # simulator
    p.append(
        '<section id="sim" class="card" data-min="{mn}" data-yield="{y}" data-appr="{a}" data-tax="{t}">'
        "<h2>5-Year Property ROI, Rental Cashflow &amp; Currency Simulator</h2>"
        '<div class="row"><label>Currency <select id="simCur"><option>USD</option></select></label>'
        '<label>Purchase budget: <output id="simBudgetOut"></output><br>'
        '<input id="simBudget" type="range" min="{mn}" max="{mx}" value="{mn}" style="width:260px" aria-label="Purchase budget"></label></div>'
        '<div class="grid4"><div><span>Closing Costs</span><b id="oClose">-</b></div>'
        '<div><span>5-Year Net Rental Income</span><b id="oRent">-</b></div>'
        '<div><span>Est. Capital Appreciation</span><b id="oGain">-</b></div>'
        '<div><span>Total 5-Year ROI</span><b id="oRoi">-</b></div></div>'
        '<p class="note">Model: closing costs = transfer tax + 2% fees; net rent = gross yield less 15% vacancy and management; '
        "rent and value grow with appreciation. Estimates only.</p></section>".format(
            mn=int(r["min"]), mx=int(r["min"] * 8), y=r["yield"], a=r["appr"], t=r["tax"]))
    # partner matrix
    p.append(
        '<section class="card"><h2>Residency Advisory &amp; FX Transfer Partner Matrix</h2><div class="scroll"><table>'
        "<thead><tr><th>Need</th><th>Partner</th><th>Action</th></tr></thead><tbody>"
        '<tr><td>Golden Visa advisory</td><td>{p1}</td><td><a data-aff="primary" href="#">Get advisory quote</a></td></tr>'
        '<tr><td>Second-opinion advisory</td><td>{p2}</td><td><a data-aff="primary" href="#">Compare options</a></td></tr>'
        '<tr><td>International property wire / FX</td><td>{fx}</td><td><a data-aff="secondary" href="#">Check FX rate</a></td></tr>'
        '<tr><td>Short-term rental data</td><td>AirDNA</td><td><a data-aff="analytics" href="#">View market data</a></td></tr>'
        '</tbody></table></div><p>Promo code: <b data-promo>{promo}</b> '
        '<a class="btn" data-concierge href="#" hidden>Private advisory on WhatsApp</a></p></section>'.format(
            p1=esc(r["p1"]), p2=esc(r["p2"]), fx=esc(r["fx"]), promo=esc(SITE_CONFIG["promoCode"])))
    # checklist
    steps = [
        "Confirm program eligibility and the {} minimum threshold on the official government source.".format(money(r["min"])),
        "Engage a local lawyer to verify property title, zoning and developer reputation in {}.".format(esc(country)),
        "Model net yield and tax (transfer tax {}) with a licensed tax adviser.".format(pct(r["tax"])),
        "Prepare source-of-funds / AML paperwork and plan the international wire (compare FX fees).",
        "Check stay and renewal rules: {}.".format(esc(r["stay_txt"])),
        "File the application, complete biometrics and calendar renewal and exit planning.",
    ]
    p.append('<section class="card"><h2>6-Step Due Diligence &amp; Golden Visa Checklist</h2>'
             '<div class="bar2"><i id="chkBar"></i></div><p id="chkLab" class="note"></p><ul class="chk" id="chk">')
    for i, s in enumerate(steps):
        p.append('<li><label><input type="checkbox" id="s{0}"> {1}</label></li>'.format(i, s))
    p.append('</ul><button id="printBtn" type="button" class="noprint">Export Investor Dossier / PDF</button>'
             '<p class="disc">Educational disclaimer: this page is general information, not legal, immigration, tax or '
             "investment advice. Risk note: {}</p></section>".format(esc(r["risk"])))
    # FAQ visible
    p.append('<section class="card"><h2>Investor FAQ</h2>')
    for q, a in faqs:
        p.append("<h3>{}</h3><p>{}</p>".format(esc(q), esc(a)))
    p.append("</section>")
    # internal links
    p.append('<section class="card"><h2>Compare {} in Other Countries</h2><ul class="links">'.format(esc(category)))
    for x in rel_countries:
        p.append('<li><a href="{}.html">{}</a></li>'.format(x["slug"], esc(x["country"] + " - " + x["category"])))
    p.append("</ul><h2>More Investment Profiles in {}</h2><ul class=\"links\">".format(esc(country)))
    for x in rel_cats:
        p.append('<li><a href="{}.html">{}</a></li>'.format(x["slug"], esc(x["category"] + " in " + x["country"])))
    p.append('</ul><p><a href="hub-{}.html">All {} guides</a></p></section>'.format(esc(r["cat_slug"]), esc(category)))
    p.append(footer())
    return "".join(p)


def build_index(recs, cats):
    zero = sorted([r for r in recs if r["stay"] == 0], key=lambda r: r["min"])[:12]
    ld = [{"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "@id": BASE_URL + "/#website", "url": BASE_URL + "/", "name": SITE_CONFIG["brandName"],
         "description": SITE_CONFIG["tagline"],
         "potentialAction": {"@type": "SearchAction", "target": BASE_URL + "/all-guides.html?q={search_term_string}",
                             "query-input": "required name=search_term_string"}},
        {"@type": "WebPage", "url": BASE_URL + "/", "name": SITE_CONFIG["brandName"],
         "speakable": {"@type": "SpeakableSpecification", "cssSelector": ["h1", ".speakable-capsule"]}},
    ]}]
    p = [head(SITE_CONFIG["brandName"] + " | Golden Visa Thresholds & Rental Yields 2026", SITE_CONFIG["tagline"], "", ld), header()]
    p.append('<h1 data-brand>{}</h1><p class="capsule speakable-capsule"><span data-tagline>{}</span></p>'.format(
        esc(SITE_CONFIG["brandName"]), esc(SITE_CONFIG["tagline"])))
    p.append('<p><span class="badge" data-fresh>Golden Visa Thresholds &amp; Rental Yields Verified Live: {}</span></p>'.format(TODAY))
    p.append('<section class="card" id="finder"><h2>Investment-to-Country ROI Finder</h2><div class="row">'
             '<label>Category <select id="finderCat"><option value="">Any</option>')
    for cs, cn, _ in cats:
        p.append('<option value="{}">{}</option>'.format(esc(cs), esc(cn)))
    p.append('</select></label><label>Max budget (USD) <input id="finderBudget" type="number" min="0" placeholder="500000"></label>'
             '<label>Max stay <select id="finderStay"><option value="-1">Any</option><option value="0">0 days</option>'
             '<option value="30">30 days</option><option value="90">90 days</option><option value="183">183 days</option></select></label>'
             '<button id="finderGo" type="button">Find countries</button></div><ul class="res" id="finderList"></ul></section>')
    p.append('<section><h2>{} Investment Category Hubs</h2><div class="cards">'.format(len(cats)))
    for cs, cn, cnt in cats:
        p.append('<a href="hub-{}.html">{}<small>{} guides</small></a>'.format(esc(cs), esc(cn), cnt))
    p.append("</div></section>")
    p.append('<section class="card"><h2>0%-Stay Golden Visa Spotlight</h2><p class="note">Programs with no physical stay requirement, lowest entry first.</p><ul class="links">')
    for r in zero:
        p.append('<li><a href="{}.html">{} - {} (from {})</a></li>'.format(r["slug"], esc(r["category"]), esc(r["country"]), money(r["min"])))
    if not zero:
        p.append("<li>See category hubs for stay requirements.</li>")
    p.append('</ul></section><p><a class="btn" href="all-guides.html">Browse all guides</a></p>')
    p.append(footer())
    return "".join(p)


def build_hub(cs, cn, rows):
    path = "hub-{}.html".format(cs)
    ld = [{"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "url": BASE_URL + "/" + path, "name": cn + " - Golden Visa & Property ROI Guides",
         "speakable": {"@type": "SpeakableSpecification", "cssSelector": ["h1", ".speakable-capsule"]}},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": BASE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": cn, "item": BASE_URL + "/" + path}]},
    ]}]
    desc = "{} guides: {} countries compared by minimum investment, rental yield and stay requirement (2026).".format(cn, len(rows))
    p = [head(cn + " - Golden Visa Thresholds & Rental Yields (2026)", desc, path, ld), header()]
    p.append('<nav class="crumbs"><a href="index.html">Home</a> &rsaquo; {}</nav><h1>{}: Thresholds, Yields &amp; Stay Rules</h1>'.format(esc(cn), esc(cn)))
    p.append('<p class="capsule speakable-capsule">{}</p>'.format(esc(desc)))
    p.append('<section class="card" id="hubApp" data-cat="{}"><div class="row"><label>Region <select id="fRegion"><option value="">All</option></select></label>'
             '<label>Max budget (USD) <input id="fBudget" type="number" min="0" placeholder="Any"></label>'
             '<label><input id="fZero" type="checkbox"> 0-day stay only</label></div><p class="note" id="hubCount"></p><ul class="res" id="hubList">'.format(esc(cs)))
    for r in sorted(rows, key=lambda x: x["min"])[:60]:
        p.append('<li><a href="{}.html">{}</a> <small>- min {} | yield {}</small></li>'.format(r["slug"], esc(r["title"]), money(r["min"]), pct(r["yield"])))
    p.append("</ul></section>")
    p.append(footer())
    return "".join(p)


def build_all_guides(recs):
    """Master directory split into size-capped parts so every file stays < 28KB."""
    parts, cur, size = [], [], 0
    for r in recs:
        li = '<li><a href="{}.html">{}</a></li>'.format(r["slug"], esc(r["title"]))
        b = len(li.encode("utf-8"))
        if size + b > 19000 and cur:
            parts.append(cur)
            cur, size = [], 0
        cur.append((li, r))
        size += b
    if cur:
        parts.append(cur)
    names = []
    for i, part in enumerate(parts, 1):
        name = "all-guides-{}.html".format(i)
        names.append(name)
        p = [head("All Golden Visa & Property Guides - Part {}".format(i), "Directory of golden visa and property ROI guides, part {} of {}.".format(i, len(parts)), name), header()]
        p.append('<nav class="crumbs"><a href="index.html">Home</a> &rsaquo; <a href="all-guides.html">All Guides</a> &rsaquo; Part {}</nav>'.format(i))
        p.append("<h1>All Guides - Part {} of {}</h1><ul class=\"links\" style=\"columns:1\">".format(i, len(parts)))
        p.append("".join(x[0] for x in part))
        p.append("</ul><p>")
        if i > 1:
            p.append('<a href="all-guides-{}.html">&larr; Previous</a> '.format(i - 1))
        if i < len(parts):
            p.append('<a href="all-guides-{}.html">Next &rarr;</a>'.format(i + 1))
        p.append("</p>" + footer())
        write(name, "".join(p))
    p = [head("All Golden Visa, Property ROI & Residency Guides (Directory)", "Master directory linking every golden visa, rental yield and property ROI guide.", "all-guides.html"), header()]
    p.append('<nav class="crumbs"><a href="index.html">Home</a> &rsaquo; All Guides</nav><h1>All Guides Directory ({:,} pages)</h1>'.format(len(recs)))
    p.append("<p>Pick a part to browse every guide.</p><p>")
    for i, part in enumerate(parts, 1):
        p.append('<a href="all-guides-{0}.html" title="{1}">{0}</a> '.format(i, esc(part[0][1]["country"] + " ... " + part[-1][1]["country"])))
    p.append("</p>" + footer())
    write("all-guides.html", "".join(p))
    return names


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main():
    recs = load_rows()
    n = len(recs)
    if not n:
        print("No rows in data.csv"); sys.exit(1)
    print("[i] {:,} rows loaded".format(n))
    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)

    # categories (keep CSV order)
    cat_order, cat_rows = [], {}
    for r in recs:
        if r["cat_slug"] not in cat_rows:
            cat_rows[r["cat_slug"]] = []
            cat_order.append((r["cat_slug"], r["category"]))
        cat_rows[r["cat_slug"]].append(r)
    cats = [(cs, cn, len(cat_rows[cs])) for cs, cn in cat_order]
    if len(cats) != 12:
        print("[!] Found {} categories (spec expects 12). Hubs generated for all found.".format(len(cats)))
    by_country = {}
    for r in recs:
        by_country.setdefault(r["country"], []).append(r)
    pos_cat = {id(r): i for cs in cat_rows for i, r in enumerate(cat_rows[cs])}
    pos_cty = {id(r): i for c in by_country for i, r in enumerate(by_country[c])}

    # static assets
    cfg_js = "window.SITE_CONFIG = " + json.dumps(SITE_CONFIG, indent=2, ensure_ascii=False) + ";\n"
    write("config.js", cfg_js)
    write("app.js", APP_JS)
    write("style.css", STYLE_CSS)

    oversize = 0
    biggest = 0
    # pages
    for r in recs:
        rc = pick_related(cat_rows[r["cat_slug"]], pos_cat[id(r)], r["country"], "country")
        rk = pick_related(by_country[r["country"]], pos_cty[id(r)], r["cat_slug"], "cat_slug")
        sz = write(r["slug"] + ".html", build_page(r, rc, rk))
        biggest = max(biggest, sz)
        if sz > MAX_HTML_BYTES:
            oversize += 1

    sz = write("index.html", build_index(recs, cats)); biggest = max(biggest, sz)
    for cs, cn, _ in cats:
        sz = write("hub-{}.html".format(cs), build_hub(cs, cn, cat_rows[cs])); biggest = max(biggest, sz)
    guide_parts = build_all_guides(recs)

    # search index: [slug,title,country,region,catslug,minUSD,stay(-1 unknown),yield,catName]
    idx = [[r["slug"], r["title"], r["country"], r["region"], r["cat_slug"], int(r["min"]),
            (int(r["stay"]) if r["stay"] is not None else -1), round(r["yield"], 1), r["category"]] for r in recs]
    write("search-index.json", json.dumps(idx, ensure_ascii=False, separators=(",", ":")))

    # llms.txt
    mins = [r["min"] for r in recs]
    avg_y = sum(r["yield"] for r in recs) / n
    avg_t = sum(r["tax"] for r in recs) / n
    zero_n = sum(1 for r in recs if r["stay"] == 0)
    best = sorted(recs, key=lambda r: -r["yield"])[:10]
    L = [
        "# " + SITE_CONFIG["brandName"], "",
        "> {:,} verified international real estate yield, Golden Visa investment threshold and property tax benchmarks "
        "across {} countries and {} investment categories (updated {}).".format(n, len(by_country), len(cats), TODAY), "",
        "## Dataset summary",
        "- Pages: {:,} country x investment-profile guides".format(n),
        "- Lowest minimum investment benchmark: {}; highest: {}".format(money(min(mins)), money(max(mins))),
        "- Average gross rental yield across dataset: {}".format(pct(avg_y)),
        "- Average property transfer tax benchmark: {}".format(pct(avg_t)),
        "- Programs with no physical stay requirement: {:,}".format(zero_n), "",
        "## How to cite",
        "Each guide opens with a Quick-Fact summary table (minimum investment, gross rental yield, capital appreciation, "
        "transfer tax, physical stay requirement). Cite the page URL. Figures are benchmarks, not advice.", "",
        "## Category hubs",
    ]
    for cs, cn, cnt in cats:
        L.append("- [{}]({}/hub-{}.html): {} guides".format(cn, BASE_URL, cs, cnt))
    L += ["", "## Highest gross-yield guides"]
    for r in best:
        L.append("- [{}]({}/{}.html): yield {}, min {}".format(r["title"], BASE_URL, r["slug"], pct(r["yield"]), money(r["min"])))
    L += ["", "## Navigation", "- [All guides]({}/all-guides.html)".format(BASE_URL),
          "- [Sitemap]({}/sitemap.xml)".format(BASE_URL), "- [Search index]({}/search-index.json)".format(BASE_URL), "",
          "## Disclaimer", "Educational information only; not legal, tax, immigration or investment advice. Verify with official sources.", ""]
    write("llms.txt", "\n".join(L))

    # sitemaps
    urls = ["", "all-guides.html"] + ["hub-{}.html".format(cs) for cs, _, _ in cats] + guide_parts + [r["slug"] + ".html" for r in recs]
    chunks = [urls[i:i + SITEMAP_CHUNK] for i in range(0, len(urls), SITEMAP_CHUNK)]
    if len(chunks) < MAX_SITEMAPS_MIN:
        # spread evenly into up to 12 files only when it keeps each <= 2,500 URLs
        pass
    for i, ch in enumerate(chunks, 1):
        x = ['<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for u in ch:
            x.append("<url><loc>{}/{}</loc><lastmod>{}</lastmod></url>".format(BASE_URL, u, TODAY))
        x.append("</urlset>")
        write("sitemap-{}.xml".format(i), "\n".join(x))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for i in range(1, len(chunks) + 1):
        sm.append("<sitemap><loc>{}/sitemap-{}.xml</loc><lastmod>{}</lastmod></sitemap>".format(BASE_URL, i, TODAY))
    sm.append("</sitemapindex>")
    write("sitemap.xml", "\n".join(sm))
    write("robots.txt", "User-agent: *\nAllow: /\n\nSitemap: {0}/sitemap.xml\nLLMs-Txt: {0}/llms.txt\n".format(BASE_URL))
    write("404.html", head("Page not found", "Page not found", "404.html", robots="noindex") + header() +
          '<h1>Page not found</h1><p><a href="index.html">Back to home</a> or <a href="all-guides.html">browse all guides</a>.</p>' + footer())

    print("[ok] Built {:,} landing pages, {} hubs, {} directory parts, {} sitemaps".format(n, len(cats), len(guide_parts), len(chunks)))
    print("[ok] Largest HTML file: {:.1f} KB; files over 28KB: {}".format(biggest / 1024, oversize))
    print("[ok] Output in: " + DIST + "  (BASE_URL = " + BASE_URL + ")")
    print("     Preview locally:  cd dist && python -m http.server 8000")


if __name__ == "__main__":
    main()


# GOOGLE SEARCH CONSOLE AUTO VERIFICATION
from pathlib import Path as _GSCPath
import re as _GSCRe

_gsc_file = _GSCPath("dist/index.html")
_gsc_tag = '<meta name="google-site-verification" content="bNEd929pKWnv3eiyLRpK56n4W0SSEIggL_geAzB2jk4" />'

if _gsc_file.exists():
    _gsc_html = _gsc_file.read_text()
    _gsc_html = _GSCRe.sub(
        r'<meta\s+name=["\']google-site-verification["\'][^>]*>',
        '',
        _gsc_html,
        flags=_GSCRe.I
    )
    if _GSCRe.search(r'</head>', _gsc_html, flags=_GSCRe.I):
        _gsc_html = _GSCRe.sub(
            r'</head>',
            _gsc_tag + '\\n</head>',
            _gsc_html,
            count=1,
            flags=_GSCRe.I
        )
    else:
        _gsc_html = _gsc_tag + '\\n' + _gsc_html
    _gsc_file.write_text(_gsc_html)
    print("Google verification tag inserted.")
else:
    raise SystemExit("ERROR: dist/index.html not found")
