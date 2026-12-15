"""Build docs/index.html: a static copy of the dashboard with the data built in.

Run: python3 scripts/build_html.py  (after run_all.sh)
The page is served by GitHub Pages from the docs/ folder.
"""
import json, re, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
S = ROOT/'dashboard'
idx = (S/'page.html').read_text()
app = (S/'app.js').read_text()
style = re.search(r'<style>(.*?)</style>', idx, re.S).group(1)
body = idx[idx.index('<div class="rm">'):idx.index('<script>')]
inline = re.search(r'<script>(.*?)</script>', idx, re.S).group(1)
d3 = (S/'d3.min.js').read_text()
app = app.replace("m = { t: 22, r: 10, b: 40, l: 52 }", "m = { t: 22, r: 10, b: 40, l: 64 }")
inline = inline.replace("m = { t: 14, r: 14, b: 46, l: 50 }", "m = { t: 14, r: 14, b: 46, l: 62 }")
assert 'l: 64' in app and 'l: 62' in inline
data = {}
for k in ['farms','monthly','evidence','actions']:
    d = json.load(open(ROOT/'data'/'processed'/f'{k}.json'))
    data[k] = d['rows'] if isinstance(d, dict) else d
data_js = json.dumps(data, separators=(',',':')).replace('</', '<\\/')

# small header changes for the public page
body = body.replace(' · by Hamid Davari</p>',
  ' · by Hamid Davari · <a href="https://github.com/hrdavarii/nsw-renewables-asset-monitor">Code and data on GitHub</a></p>', 1)

base_css = """
:root{color-scheme:light dark;
--font-anthropic-sans:system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
--font-anthropic-serif:Georgia,"Times New Roman",serif;
--color-fg:#1f1e1c;--color-fg-muted:#6b6862;--color-bg:#ffffff;--color-page:#f7f6f3;--color-panel:#ffffff;--color-border-line:#e3e0d9;
--color-bad:#c8402f;--color-warn:#c98a0b;--color-ok:#3b8f55;
--c0:#3366cc;--c1:#16a085;--c2:#8e5cc8;
--cds-text-secondary:#6b6862;--cds-chart-grid:#e9e6df;--cds-chart-axis:#b9b4aa;--cds-chart-reference:#8f8a80;--cds-chart-muted:#b3aea4;
--cds-surface-popover:#ffffff;--cds-border:#dcd8cf;--cds-shadow-popover:0 4px 14px rgba(0,0,0,.12);
--cds-radius:8px;--cds-pad-sm:8px;--cds-pad-lg:18px;--cds-gap-xs:4px;--cds-gap-sm:8px;--cds-gap-md:16px;--cds-gap-xl:28px;
--cds-font-size-title:2rem;--cds-font-size-heading:1.15rem;--cds-font-size-body:.95rem;--cds-font-size-caption:.8rem;--cds-font-weight-medium:600}
@media (prefers-color-scheme:dark){:root{
--color-fg:#ecebe8;--color-fg-muted:#a5a19a;--color-bg:#1c1b19;--color-page:#141412;--color-panel:#1f1e1c;--color-border-line:#3a3835;
--color-bad:#e8695a;--color-warn:#e3a72f;--color-ok:#5fb979;--c0:#6f97e6;--c1:#3cc2a5;--c2:#ad86e0;
--cds-text-secondary:#a5a19a;--cds-chart-grid:#34322f;--cds-chart-axis:#5a5752;--cds-chart-reference:#8a857c;--cds-chart-muted:#6d6961;
--cds-surface-popover:#262522;--cds-border:#45423e;--cds-shadow-popover:0 4px 14px rgba(0,0,0,.5)}}
*{box-sizing:border-box}
body{margin:0;background:var(--color-page);color:var(--color-fg);font-family:var(--font-anthropic-sans)}
.wrap{max-width:1240px;margin:0 auto;padding:28px 20px 48px}
a{color:var(--c0)}
.dash-select{font:inherit;font-size:var(--cds-font-size-body);color:var(--color-fg);background:var(--color-bg);border:1px solid var(--color-border-line);border-radius:var(--cds-radius);padding:6px 8px;max-width:100%}
.rm-foot{margin-top:32px;padding-top:12px;border-top:1px solid var(--color-border-line);color:var(--color-fg-muted);font-size:var(--cds-font-size-caption)}
"""

shim = """
(function(){
  const store = {};
  Object.keys(RM_DATA).forEach((k) => { store[k] = { status: 'ok', data: RM_DATA[k] }; });
  const draws = {};
  window.dash = {
    colors: ['var(--c0)', 'var(--c1)', 'var(--c2)'],
    calc(id, spec) {
      try { store[id] = { status: 'ok', data: spec.fn(...spec.inputs.map((i) => store[i].data)) }; }
      catch (e) { console.error(e); store[id] = { status: 'error', data: null }; }
    },
    data(id) { return store[id] || { status: 'error', data: null }; },
    draw(name, fn) {
      if (fn) { draws[name] = fn; if (dash.ready) dash.render(name); return; }
      dash.render(name);
    },
    render(name) {
      const fn = draws[name]; if (!fn) return;
      document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => { try { fn(el); } catch (e) { console.error(name, e); } });
    },
    renderAll() { Object.keys(draws).forEach((n) => dash.render(n)); },
    ready: false
  };
})();
"""
start = """
dash.ready = true; dash.renderAll();
let rmW = window.innerWidth, rmT;
window.addEventListener('resize', () => { if (window.innerWidth === rmW) return; rmW = window.innerWidth; clearTimeout(rmT);
  rmT = setTimeout(() => ['waterfall','availbars','matrix','trend','ramp'].forEach((n) => dash.render(n)), 150); });
"""
foot = """<footer class="rm-foot">Static copy of the dashboard, with the data built in. Data: AEMO (Nov 2025 – Oct 2026), Open-Meteo (CC BY 4.0), OpenElectricity. Code and method: <a href="https://github.com/hrdavarii/nsw-renewables-asset-monitor">github.com/hrdavarii/nsw-renewables-asset-monitor</a>. Interactive version on Claude: <a href="https://claude.ai/artifact/YcQaVWL68qF92ZTWQPSrq8">claude.ai/artifact/YcQaVWL68qF92ZTWQPSrq8</a>.</footer>"""

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>NSW Renewables Asset Performance Monitor</title>
<meta name="description" content="Asset manager's view of 67 NSW solar and wind farms from public AEMO data: Red/Amber/Green status, losses, risk matrix, contractor scorecard and weather check. By Hamid Davari.">
<style>{base_css}{style}</style>
</head>
<body>
<div class="wrap">
{body}
{foot}
</div>
<script>{d3}</script>
<script>window.RM_DATA = {data_js};</script>
<script>{shim}</script>
<script>{inline}</script>
<script>{app}</script>
<script>{start}</script>
</body>
</html>
"""
out = ROOT/'docs'; out.mkdir(exist_ok=True)
(out/'index.html').write_text(html)
(out/'.nojekyll').write_text('')
print(len(html))
