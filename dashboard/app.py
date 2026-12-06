"""TactiCore dashboard with a shared browser-side navigation and input layer."""
import json
from datetime import datetime, timezone
from dataclasses import asdict
from pathlib import Path
from importlib.resources import files
import streamlit as st
from streamlit import runtime
import importlib
import data_layer
import badge_assets
import profile_data
import workspace_data
import navigation
importlib.reload(profile_data)
importlib.reload(workspace_data)

HERE = Path(__file__).parent
ASSETS = HERE / "assets"
st.set_page_config(page_title="TactiCore", page_icon="⚽", layout="wide")
if st.query_params.get("page") == "analyst":
    import analyst_view

    analyst_view.render()
    st.stop()

boot = st.empty()
boot.html("""
<style>
html,body,.stApp{background:#08111b!important}
.tc-loading{
  position:fixed;inset:0;display:grid;place-content:center;justify-items:center;gap:.75rem;text-align:center;
  background:radial-gradient(ellipse at 75% 0%,#203847,#08111b 68%);
  color:#d6e6eb;font:600 1rem 'Segoe UI',sans-serif;z-index:20;overflow:hidden;
}
.tc-loading::before{
  content:"";position:absolute;width:28rem;height:28rem;border-radius:50%;
  background:radial-gradient(circle,rgba(186,253,67,.16),transparent 68%);
  animation:tc-glow 2.4s ease-in-out infinite alternate;pointer-events:none;
}
.tc-boot-word{
  display:flex;gap:.06em;font-size:clamp(2.2rem,5vw,3.4rem);font-weight:900;font-style:italic;
  letter-spacing:.08em;color:#bafd43;text-shadow:0 0 22px rgba(186,253,67,.35);
}
.tc-boot-word span{
  display:inline-block;opacity:0;transform:translateY(-42px) scale(1.25) skewX(-8deg);
  animation:tc-drop .55s cubic-bezier(.16,1,.3,1) forwards;
  animation-delay:calc(var(--i) * 55ms);
}
.tc-boot-bar{
  width:min(14rem,62vw);height:3px;border-radius:99px;background:rgba(214,230,235,.14);overflow:hidden;
  opacity:0;animation:tc-fade .4s ease forwards .45s;
}
.tc-boot-bar i{
  display:block;width:45%;height:100%;border-radius:99px;
  background:linear-gradient(90deg,transparent,#bafd43,#e8ff6e,transparent);
  animation:tc-sweep 1.15s ease-in-out infinite;
}
.tc-boot-sub{
  font-size:.82rem;letter-spacing:.22em;text-transform:uppercase;color:#9eb7c7;
  opacity:0;animation:tc-fade .5s ease forwards .5s;
}
@keyframes tc-drop{
  0%{opacity:0;transform:translateY(-46px) scale(1.3) skewX(-10deg);filter:blur(6px)}
  70%{opacity:1;transform:translateY(4px) scale(.97) skewX(-4deg);filter:blur(0)}
  100%{opacity:1;transform:translateY(0) scale(1) skewX(0);filter:blur(0)}
}
@keyframes tc-sweep{
  0%{transform:translateX(-110%)}
  100%{transform:translateX(260%)}
}
@keyframes tc-fade{
  from{opacity:0;transform:translateY(6px)}
  to{opacity:1;transform:translateY(0)}
}
@keyframes tc-glow{
  from{transform:scale(.92);opacity:.6}
  to{transform:scale(1.12);opacity:1}
}
</style>
<div class="tc-loading" role="status">
  <div class="tc-boot-word" aria-label="TACTICORE">
    <span style="--i:0">T</span><span style="--i:1">A</span><span style="--i:2">C</span><span style="--i:3">T</span><span style="--i:4">I</span><span style="--i:5">C</span><span style="--i:6">O</span><span style="--i:7">R</span><span style="--i:8">E</span>
  </div>
  <div class="tc-boot-bar" aria-hidden="true"><i></i></div>
  <span class="tc-boot-sub">Loading dashboard</span>
</div>
""")
MODULES = (
    ("Player Intelligence", "Review player performance, roles, and strengths."),
    ("Tactical Lab", "Explore recorded team results, passing, and expected threat."),
    ("Pattern Discovery", "Look for recurring sequences and combinations in match events."),
    ("Scouting Center", "Build shortlists by player role and performance profile."),
    ("Replay Lab", "Follow the sequence of events leading to key match moments."),
    ("Big Data Lab", "Explore event coverage, processing results, and data quality."),
)
METRICS = (
    ("records", "Records", 362, [(310, 281), (480, 281), (461, 345), (295, 345)]),
    ("matches", "Matches", 537, [(493, 281), (620, 281), (601, 345), (473, 345)]),
    ("players", "Players", 677, [(633, 281), (760, 281), (741, 345), (613, 345)]),
    ("teams", "Teams", 814, [(769, 281), (883, 281), (867, 345), (751, 345)]),
    ("competitions", "Competitions", 933, [(892, 281), (1018, 281), (997, 345), (872, 345)]),
)
home_polygons = json.loads((ASSETS / "polys.json").read_text())
items = [home_polygons[key] for key in sorted(home_polygons, key=int)]
items.extend(points for _, _, _, points in METRICS)


@st.cache_data(ttl=600, show_spinner=False)
def _load_home_stats():
    return {stat.key: asdict(stat) for stat in data_layer.home_stats()}


@st.cache_data(ttl=600, show_spinner=False)
def _home_overview():
    seasons = {}
    try:
        rows = data_layer.load('raw/competitions.parquet', columns_=['competition', 'seasons'])
        if rows is not None:
            seasons = {name: value.replace(',', ' · ') for name, value in rows.itertuples(index=False, name=None) if isinstance(value, str)}
    except (data_layer.duckdb.Error, KeyError):
        pass
    recent = []
    for title, folder, section in (
        ('Benchmarking', 'benchmarking', 'players'), ('Tactical mining', 'tactical_sequences', 'tactics'),
        ('Expected Threat', 'expected_threat', 'xt'), ('Recommendations', 'recommendations', 'recommendations'),
    ):
        paths = list((data_layer.data_dir() / folder).rglob('*.parquet'))
        if paths:
            updated = max(path.stat().st_mtime for path in paths)
            recent.append((updated, title, section))
    return {'seasons': seasons, 'recent': [(title, section, datetime.fromtimestamp(when, timezone.utc).date().isoformat())
            for when, title, section in sorted(recent, reverse=True)]}


@st.cache_data(ttl=600, show_spinner=False)
def _load_workspace_payload(_version=5):
    result = workspace_data.load_workspace()
    return {key: result[key] for key in ("tables", "projects")}


@st.cache_data(ttl=600, show_spinner=False)
def _load_profile_snapshot():
    try:
        return profile_data.load_profiles()
    except data_layer.duckdb.Error:
        profile_data.LOG.exception("Could not load the profile catalogs")
        return {}, {}, {}


def _profile_catalog():
    catalog, players, clubs = _load_profile_snapshot()
    # Keep the initial component payload small and load individual files through MediaFileManager.
    manager = runtime.get_instance().media_file_mgr
    for category, files in (("players", players), ("clubs", clubs)):
        catalog[category] = {
            key: manager.add(blob, "application/gzip", f"tacticore-{category}-{key}")
            for key, blob in files.items()
        }
    return catalog


@st.cache_data(show_spinner=False)
def _plotly_library():
    return files('plotly').joinpath('package_data', 'plotly.min.js').read_bytes()


metrics_data = _load_home_stats()
live_count = sum(stat["live"] for stat in metrics_data.values())
data_badge = "LOCAL DATA" if live_count == 5 else f"{live_count}/5 METRICS AVAILABLE"

cards = []
for i, pts in enumerate(items):
    xs, ys = zip(*pts)
    left, top = min(xs), min(ys)
    width, height = max(xs) - left, max(ys) - top
    clip = "polygon(" + ",".join(
        f"{(x - left) / width:.3%} {(y - top) / height:.3%}" for x, y in pts
    ) + ")"
    placement = f"left:{left/16:.3f}%;top:{top/9:.3f}%;width:{width/16:.3f}%;height:{height/9:.3f}%"
    svgpts = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    cx, cy = left + width / 2, top + height / 2
    metric = i >= len(MODULES)
    if metric:
        key, label, text_x, _ = METRICS[i - len(MODULES)]
        number = metrics_data[key]["value"]
        value = f"{number:,}" if number is not None else "—"
        metadata = f' data-metric="{key}" data-label="{label}"'
        text_left = f"{(text_x - left) / width:.3%}"
        value_top = f"{(303 - top) / height:.3%}"
        label_top = f"{(326 - top) / height:.3%}"
        hit_area = (
            f'<button type="button" class="art" aria-haspopup="dialog" aria-label="{label}, {value}"'
            f' style="clip-path:{clip}">'
            f'<span class="num" style="left:{text_left};top:{value_top}">{value}</span>'
            f'<span class="lab" style="left:{text_left};top:{label_top}">{label}</span></button>'
        )
    else:
        name, description = MODULES[i]
        metadata = f' data-module="{name}" data-description="{description}"'
        hit_area = f'<button type="button" class="art" aria-label="{name}" style="clip-path:{clip}"></button>'
    outline = f'<polygon class="outline" points="{svgpts}"/>' if not metric else ""
    cards.append(
        f'<div class="tc-card{" on" if i == 0 else ""}" data-i="{i}" data-c="{cx:.0f},{cy:.0f}"{metadata} style="{placement}">'
        f'{hit_area}<svg class="frame" viewBox="{left:.1f} {top:.1f} {width:.1f} {height:.1f}"'
        f' preserveAspectRatio="none" aria-hidden="true">{outline}'
        f'<polygon class="focus-halo" points="{svgpts}"/>'
        f'<polygon class="focus-edge" points="{svgpts}"/></svg></div>'
    )

ACTIONS = [
    ("select", "Select", "Enter"),
    ("back", "Back", "Esc"),
    ("compare", "Compare", "C"),
    ("tabs", "Tabs", "T"),
    ("prev", "Prev tab", "["),
    ("next", "Next tab", "]"),
]
action_buttons = "".join(
    f'<button type="button" data-action="{action}"><kbd aria-hidden="true">{key}</kbd><span>{label}</span></button>'
    for action, label, key in ACTIONS
)
controls = f"""
<nav class="tc-controls" aria-label="Dashboard controls">{action_buttons}</nav>
<p class="tc-control-status" role="status" hidden></p>
"""
close_button = '''<button class="tc-dialog-close" type="button" data-action="back" aria-keyshortcuts="Escape" title="Close (Esc or PlayStation Circle)">
    <span class="tc-close-ring" aria-hidden="true"></span><span>Close</span></button>'''
dialog = f"""
<dialog class="tc-dialog" aria-labelledby="tc-dialog-title">
  <div class="tc-dialog-header">
    <h2 id="tc-dialog-title"></h2>
    {close_button}
  </div>
  <div class="tc-dialog-body"></div>
</dialog>
"""
workspace = """
<div class="tc-workspace" hidden>
  <main class="tc-work-main" tabindex="-1"></main>
</div>
"""

CSS = """
#MainMenu, header[data-testid="stHeader"], footer[data-testid="stFooter"], [data-testid="stToolbar"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] {display:none !important;}
html, body, .stApp {background:#04080a !important; overflow:hidden;}
[data-testid="stAppViewContainer"] > .main {padding:0 !important;}
.block-container, [data-testid="stMainBlockContainer"] {padding:0 !important; max-width:100% !important; margin:0 !important;}
[data-testid="stVerticalBlock"] {gap:0 !important;}
.tc-wrap{
  --tc-art:url('__BG__');
  --tc-canvas-width:min(100vw, 177.777778dvh);
  --tc-type-unit:calc(var(--tc-canvas-width) / 100);
  --tc-font-family:'Barlow','Segoe UI',sans-serif;
  --tc-text-meta:clamp(8px,calc(.76 * var(--tc-type-unit)),15px);
  --tc-text-label:clamp(9px,calc(.88 * var(--tc-type-unit)),17px);
  --tc-text-body:clamp(12px,calc(1.02 * var(--tc-type-unit)),19px);
  --tc-text-navigation:clamp(11px,calc(1.2 * var(--tc-type-unit)),22px);
  --tc-text-controls:clamp(9px,calc(.99 * var(--tc-type-unit)),19px);
  --tc-text-stat:clamp(12px,calc(1.34 * var(--tc-type-unit)),25px);
  --tc-text-section:clamp(15px,calc(1.25 * var(--tc-type-unit)),23px);
  --tc-text-title:clamp(24px,calc(3.15 * var(--tc-type-unit)),54px);
  --tc-controls-width:56%;
  position:fixed; inset:0; display:grid; place-items:center; overflow:hidden;
  background:radial-gradient(ellipse at 50% 100%, #172c25, transparent 47%),
    radial-gradient(ellipse at 50% 0%, #162b44, #070e15 76%);
  font-family:var(--tc-font-family); font-size:var(--tc-text-body); line-height:1.4; color:#f2f8f2;
}
.tc-canvas{
  position:relative; width:var(--tc-canvas-width); aspect-ratio:16 / 9; container-type:size;
  --tc-header-height:max(2.15rem, 8.4cqh);
}
.tc-stage,.tc-workspace{position:absolute; inset:0; min-width:0; min-height:0; container-type:size;}
.tc-stage::before{
  content:""; position:absolute; inset:0; pointer-events:none;
  background:var(--tc-art) center/100% 100% no-repeat;
  filter:saturate(1.2) contrast(1.045) brightness(1.055);
}
.tc-stage[data-theme='midnight']::before{filter:saturate(1.18) contrast(1.08) brightness(.83);}
.tc-stage[data-theme='classic']::before{filter:saturate(.66) contrast(1.04);}
.tc-stage > *{position:absolute;}
.tc-stadium{inset:12.5% auto auto 21.5%;width:42%;height:17%;z-index:2;cursor:grab;touch-action:none;
  background:radial-gradient(ellipse at 50% 90%,#183c36,#0b1e27 67%,#081820);border:1px solid #5a806e;
  border-radius:.42rem;box-shadow:0 8px 16px #030912b8;}
.tc-stadium:active{cursor:grabbing;}
.tc-stadium:focus-visible{outline:2px solid var(--tc-user-accent,#bafd43);outline-offset:2px;border-radius:.5rem;}
.tc-home-activity{inset:auto 4.3% 5% auto;z-index:8;padding:.34em .65em;color:#f0f5f5;background:#101f2b;
  border:1px solid #4f685f;border-radius:.35em;font:inherit;cursor:pointer;}
.badge{left:50%; top:97.4%; transform:translate(-50%,-50%); z-index:6; font-size:var(--tc-text-meta); letter-spacing:.18em; color:#9fd36a; text-shadow:0 1px 5px #000;}
.num,.lab{white-space:nowrap; z-index:6; transform:translateY(-50%);}
.num{font-weight:600; font-size:var(--tc-text-stat); line-height:1; text-shadow:0 1px 6px rgba(0,0,0,.6);}
.lab{font-weight:400; font-size:var(--tc-text-label); line-height:1; color:#b7c4bf;}
.tc-card{position:absolute; z-index:3; pointer-events:none;}
.tc-card .art{position:absolute; inset:0; pointer-events:auto; cursor:pointer;}
.tc-card button.art{border:0; padding:0; background:transparent;}
.tc-card[data-metric] .art{color:inherit; text-align:left;}
.tc-card[data-metric] .art .num,.tc-card[data-metric] .art .lab{position:absolute; pointer-events:none;}
.tc-card[data-metric='competitions'] .lab{font-size:var(--tc-text-meta);}
.tc-card[data-metric].on .art{background:#9ee63914;}
.tc-card .frame{position:absolute; inset:0; width:100%; height:100%; pointer-events:none; overflow:visible;}
.tc-card .frame polygon{fill:none; stroke-linejoin:round;}
.tc-card .outline{stroke:#c8e1d78c; stroke-width:1.6;}
.tc-card .focus-halo,.tc-card .focus-edge{display:none;}
.tc-card.on{z-index:5;}
.tc-card.on .outline{display:none;}
.tc-card.on .focus-halo{display:inline; stroke:#83ff303d; stroke-width:10;}
.tc-card.on .focus-edge{display:inline; stroke:var(--tc-user-accent,#adff3a); stroke-width:3.5;}
.tc-card[data-compare] .focus-edge{display:inline; stroke:#79d6ff; stroke-width:3.5;}
.tc-card[data-compare].on .focus-edge{stroke:var(--tc-user-accent,#adff3a);}
.tc-controls{position:absolute; left:4.3%; top:90.75%; width:var(--tc-controls-width); min-height:5.5%; z-index:7;
  display:flex; align-items:center; gap:.4em; padding:.34em .63em; box-sizing:border-box;
  background:#08141a; border:1px solid #516273; border-radius:.45em;
  font-size:var(--tc-text-controls);}
.tc-controls button,.tc-dialog button{display:flex; align-items:center; gap:.4em; justify-content:center;
  border:1px solid transparent; border-radius:.32em; padding:.32em .45em; background:#12222e;
  color:#eff5fa; font:inherit; white-space:nowrap; cursor:pointer;}
.tc-controls button{flex:1;}
.tc-controls button[hidden]{display:none;}
.tc-controls button:not(:disabled):hover,.tc-controls button:focus-visible,.tc-dialog button:hover,.tc-dialog button:focus-visible{
  border-color:#adff3a; background:#203521; outline:none;}
.tc-controls button:disabled{opacity:.5; cursor:default;}
.tc-controls kbd{min-width:1.55em; padding:.12em .28em; border:1px solid #8497aa; border-radius:.30em;
  font:700 .92em/1.1 'Segoe UI',sans-serif; text-align:center; color:#e7f2fc;}
.tc-controls [data-action='select'] kbd{color:#c6ff69; border-color:#9bd950;}
.tc-controls [data-action='back'] kbd{color:#ffb6b9; border-color:#df787e;}
.tc-controls [data-action='compare'] kbd{color:#a2e4ff; border-color:#66b7e0;}
.tc-controls [data-action='tabs'] kbd{color:#ffe49c; border-color:#d7b964;}
.tc-control-status{left:4.3%; bottom:10%; z-index:7; margin:0; padding:.4em .65em;
  background:#08141a; border:1px solid #516273; border-radius:.4em; color:#bdeaff;
  font-size:var(--tc-text-body);}
.tc-wrap > .tc-dialog{position:fixed; inset:0; width:min(34rem,90vw); max-height:85vh;
  margin:auto; padding:1.15rem; color:#eff5fa; background:#101d29; border:1px solid #647b8f;
  border-radius:.6rem; box-shadow:0 .75rem 2.5rem #0009; font:inherit;}
.tc-dialog::backdrop{background:#02060abb;}
.tc-dialog-header{display:flex; justify-content:space-between; align-items:center; gap:1rem;
  position:sticky; top:0; z-index:4; background:#101d29; margin:-1.15rem -1.15rem 0;
  padding:.9rem 1.15rem .65rem; border-bottom:1px solid #304858;}
.tc-dialog .tc-dialog-close{flex:none; min-height:2.6rem; border-color:#da8492; color:#ffced7; background:#251e2c;}
.tc-close-ring{width:.9rem; height:.9rem; border:2px solid currentColor; border-radius:50%;}
.tc-dialog h2,.tc-dialog h3{margin:0; color:#fff; font-size:var(--tc-text-section);}
.tc-dialog p{margin:.45rem 0 0; color:#c2d0dc;}
.tc-dialog-body{display:grid; gap:.55rem; margin-top:.7rem;}
.tc-dialog-item{padding:.65rem; border:1px solid #3d5366; border-radius:.4rem;}
.tc-dialog-body button{justify-content:flex-start;}
.tc-dialog-body button[aria-current='page']{border-color:#7ab64b;}
.tc-metric-total{font-size:var(--tc-text-title); font-weight:700; color:#c5ff6a;}
.tc-metric-list{list-style:none; margin:0; padding:0;}
.tc-metric-list li{display:flex; justify-content:space-between; gap:1rem; padding:.36rem 0; border-bottom:1px solid #314554;}
.tc-metric-list li strong{font-variant-numeric:tabular-nums;}
@container (max-width:700px) {
  .tc-controls{left:2%; width:96%;}
}
@container (max-width:380px) {
  .tc-controls button span{position:absolute; width:1px; height:1px; padding:0; overflow:hidden;
    clip-path:inset(50%); white-space:nowrap;}
}
"""
workspace_css = (HERE / "workspace.css").read_text(encoding="utf-8")
html = (f"<style>{CSS.replace('__BG__', navigation.ART)}{navigation.CSS}{workspace_css}</style>"
        f'<div class="tc-wrap"><div class="tc-canvas">{navigation.header()}<div class="tc-stage" hidden>'
        '<canvas class="tc-stadium" tabindex="0" aria-label="3D stadium. Drag or use arrow keys to rotate"></canvas>'
        '<button type="button" class="tc-home-activity" aria-haspopup="dialog">Recent analysis</button>'
        f'<div class="badge">{data_badge}</div>{"".join(cards)}{controls}</div>{workspace}</div>{dialog}</div>')

script = """
export default function({ parentElement, data }) {
  const P = window, D = document;
  const wrapper = parentElement.querySelector('.tc-wrap');
  if (!wrapper) return;
  plotlySource = data.plotly;
  sportsBadgeUrls = data.badges || {};
  const stage = wrapper.querySelector('.tc-stage');
  const header = wrapper.querySelector('.tc-header');
  const tabLinks = Array.from(header.querySelectorAll('.tc-header-nav a[data-route]'));
  const badge = header.querySelector('.tc-pad');
  const listeners = new AbortController();
  const listenerOptions = {signal: listeners.signal};
  const work = makeWorkspace(wrapper, data, (title, content) => showDialog(title, content, null, 'player'));
  const cards = Array.from(stage.querySelectorAll('.tc-card'));
  const centers = cards.map(card => card.dataset.c.split(',').map(Number));
  const bar = stage.querySelector('.tc-controls');
  const status = stage.querySelector('.tc-control-status');
  const dialog = wrapper.querySelector('.tc-dialog');
  const dialogTitle = dialog.querySelector('h2');
  const dialogBody = dialog.querySelector('.tc-dialog-body');
  dialog.addEventListener('close', () => {
    if (!dialog.open) discardPlots(dialogBody);
  }, listenerOptions);
  const metrics = data?.metrics || {};
  const homeOverview = data?.overview || {};
  stage.querySelector('.tc-home-activity').addEventListener('click', () => {
    const list = D.createElement('ul');
    list.className = 'tc-metric-list';
    for (const [name, section, date] of homeOverview.recent || []) {
      const row = D.createElement('li');
      const link = D.createElement('a');
      link.href = '?page=analyst&section=' + section;
      link.textContent = name;
      row.append(link, date);
      list.append(row);
    }
    const note = D.createElement('p');
    note.textContent = list.children.length ? 'Dates reflect the latest local artifact modification (UTC).' : 'No saved notebook outputs were found.';
    showDialog('Recent analytical outputs', [note, list]);
  }, listenerOptions);
  const numberFormat = new Intl.NumberFormat('en-US');
  let route;
  let lastWorkspaceControl;
  const tabKeys = tabLinks.map(anchor => anchor.dataset.route);
  const rootTabIndex = () => tabKeys.indexOf(moduleRoutes.includes(route) ? 'analytics' : route);
  const actionButtons = Object.fromEntries(
    Array.from(bar.querySelectorAll('[data-action]')).map(button => [button.dataset.action, button])
  );
  const keyHints = {
    keyboard: {select: 'Enter', back: 'Esc', compare: 'C', tabs: 'T', prev: '[', next: ']'},
    playstation: {select: '✕', back: '○', compare: '□', tabs: '△', prev: 'L1', next: 'R1'},
    gamepad: {select: 'A', back: 'B', compare: 'X', tabs: 'Y', prev: 'LB', next: 'RB'},
  };
  let compareAnchor;
  let selectedIndex = 0;
  function refreshControls() {
    const card = cards[selectedIndex];
    actionButtons.select.disabled = false;
    actionButtons.back.disabled = route === 'home' && !compareAnchor;
    actionButtons.compare.hidden = route !== 'home';
    actionButtons.compare.disabled = !card.dataset.module;
    actionButtons.compare.setAttribute('aria-pressed', String(Boolean(compareAnchor)));
  }
  function sel(index) {
    if (index === selectedIndex) return;
    cards[selectedIndex].classList.remove('on');
    cards[index].classList.add('on');
    selectedIndex = index;
    refreshControls();
  }
  const picker = D.createElement('dialog');
  picker.className = 'tc-dialog tc-picker';
  picker.innerHTML = '<div class="tc-dialog-header"><h2 id="tc-picker-title">Choose option</h2>' + __CLOSE_BUTTON__ + '</div><div class="tc-dialog-body"></div>';
  picker.setAttribute('aria-labelledby', 'tc-picker-title');
  wrapper.append(picker);
  const pickerTitle = picker.querySelector('h2');
  const pickerBody = picker.querySelector('.tc-dialog-body');
  let pickerTarget = null;
  function showPicker(selectEl) {
    pickerTarget = selectEl;
    const labelText = selectEl.closest('label, .tc-work-field')?.querySelector('span')?.textContent || 'Choose option';
    pickerTitle.textContent = labelText;
    const buttons = [...selectEl.options].map((opt, idx) => {
      const btn = D.createElement('button');
      btn.type = 'button';
      btn.append(choiceLabel(opt));
      if (idx === selectEl.selectedIndex) btn.setAttribute('aria-current', 'page');
      btn.addEventListener('click', () => {
        selectEl.selectedIndex = idx;
        selectEl.dispatchEvent(new Event('change', {bubbles: true}));
        picker.close();
      });
      return btn;
    });
    pickerBody.replaceChildren(...buttons);
    picker.showModal();
    const current = buttons[selectEl.selectedIndex] || buttons[0];
    current?.focus({preventScroll: true});
    current?.scrollIntoView({block: 'center'});
  }
  picker.addEventListener('close', () => {
    if (pickerTarget?.isConnected) pickerTarget.focus({preventScroll: true});
    pickerTarget = null;
  }, listenerOptions);
  function move(dx,dy,fromGamepad=false){
    if (picker.open) {
      const options = [...pickerBody.querySelectorAll('button')];
      if (!options.length) return;
      const index = options.indexOf(D.activeElement);
      const next = options[(index < 0 ? 0 : index + (dy || dx) + options.length) % options.length];
      next.focus({preventScroll: true});
      next.scrollIntoView({block: 'nearest'});
      return;
    }
    if (dialog.open) {
      const options = [...dialogBody.querySelectorAll('[data-target-tab]')];
      if (options.length) {
        const index = options.indexOf(D.activeElement);
        options[(index + (dx || dy) + options.length) % options.length].focus();
        return;
      }
      const controls = [...dialog.querySelectorAll('button:not(:disabled),select:not(:disabled),a[href],summary')]
        .filter(node => node.getClientRects().length);
      if (!moveFocus(controls, D.activeElement, dx, dy) && dy) {
        dialog.scrollBy(0, dy * 56);
      }
      return;
    }
    const active = D.activeElement;
    if (route !== 'home') {
      if (fromGamepad && route === 'clubs' && dx) {
        const heroCard = active?.closest?.('.tc-club-hero');
        if (heroCard) {
          heroCard.querySelector(dx < 0 ? '.tc-club-crest-row button:first-child' : '.tc-club-crest-row button:last-child')?.click();
          return;
        }
        const countryBar = active?.closest?.('.tc-club-country');
        if (countryBar) {
          countryBar.querySelector(dx < 0 ? '.tc-club-country-nav:first-child' : '.tc-club-country-nav:last-child')?.click();
          return;
        }
        const leagueBar = active?.closest?.('.tc-club-league');
        if (leagueBar) {
          leagueBar.querySelector(dx < 0 ? '.tc-club-league-nav:first-child' : '.tc-club-league-nav:last-child')?.click();
          return;
        }
      }
      if (fromGamepad && dx && active instanceof HTMLInputElement && active.type === 'range') {
        if (dx < 0) active.stepDown();
        else active.stepUp();
        active.dispatchEvent(new Event('input', {bubbles: true}));
        active.dispatchEvent(new Event('change', {bubbles: true}));
        return;
      }
      const focusable = [...header.querySelectorAll('a[href]:not(.tc-brand)'),
        ...work.workspace.querySelectorAll('a[href],button:not(:disabled):not([tabindex="-1"]),input:not(:disabled),select:not(:disabled),summary,.tc-club-country[tabindex],.tc-club-hero[tabindex],.tc-club-league[tabindex]')]
        .filter(node => node.getClientRects().length && !bar.contains(node));
      const start = focusable.includes(active) ? active : lastWorkspaceControl;
      moveFocus(focusable, start, dx, dy);
      return;
    }
    if (header.contains(active)) {
      const links = [...header.querySelectorAll('a[href]:not(.tc-brand)')];
      if (dx) links[links.indexOf(active) + dx]?.focus();
      else if (dy > 0) cards[selectedIndex].querySelector('.art').focus({preventScroll: true});
      return;
    }
    const cur = centers[selectedIndex];
    var best=-1, bs=Infinity, bestAligned=false;
    centers.forEach(function(p,k){ if(k===selectedIndex) return;
      var ddx=p[0]-cur[0], ddy=p[1]-cur[1], along=ddx*dx+ddy*dy; if(along<=4) return;
      var side=Math.abs(dx? ddy: ddx), aligned=side<=along, sc=along+side*2.2;
      if((aligned&&!bestAligned)||(aligned===bestAligned&&sc<bs)){bs=sc; best=k; bestAligned=aligned;} });
    if (best >= 0) {
      sel(best);
      cards[best].querySelector('.art').focus({preventScroll: true});
    } else if (dy < 0) tabLinks[rootTabIndex()]?.focus();
  }
  function changeChoice(select, direction) {
    if (!select.options.length) return;
    select.selectedIndex = (select.selectedIndex + direction + select.options.length) % select.options.length;
    select.dispatchEvent(new Event('change', {bubbles: true}));
  }
  function navigate(requested, push = true) {
    if (requested === 'analyst') {
      P.location.assign(tabLinks.find(link => link.dataset.route === requested).href);
      return;
    }
    const next = requested === 'home' || Object.hasOwn(pageTitles, requested) ? requested : 'home';
    if (picker.open) picker.close();
    if (dialog.open) dialog.close();
    if (route === next) return;
    if (push) {
      const url = new URL(P.location.href);
      url.searchParams.set('page', next);
      P.history.pushState({...P.history.state, tcPrevious: route}, '', url);
    }
    route = next;
    lastWorkspaceControl = null;
    discardPlots(work.main);
    tabLinks.forEach((anchor, index) => {
      if (index === rootTabIndex()) anchor.setAttribute('aria-current', 'page');
      else anchor.removeAttribute('aria-current');
    });
    stage.hidden = route !== 'home';
    work.workspace.hidden = route === 'home';
    if (route === 'home') stage.prepend(bar);
    else {
      work.workspace.append(bar);
      work.render(route);
      const firstControl = work.main.querySelector(
        '.tc-club-hero[tabindex],a[href],button:not(:disabled),select:not(:disabled),input:not(:disabled)'
      );
      if (firstControl) firstControl.focus({preventScroll: true});
      else work.main.focus({preventScroll: true});
    }
    refreshControls();
  }
  function goToTab(index) {
    navigate(tabKeys[index]);
  }
  function showDialog(title, content, focusTarget, view = '') {
    dialog.dataset.view = view;
    dialogTitle.textContent = title;
    discardPlots(dialogBody);
    dialogBody.replaceChildren(...content);
    if (!dialog.open) dialog.showModal();
    (focusTarget || dialog.querySelector('[data-action="back"]')).focus();
    dialog.scrollTop = 0;
  }
  function showTabs() {
    const activeTab = rootTabIndex();
    const options = tabLinks.map((anchor, index) => {
      const button = D.createElement('button');
      button.type = 'button';
      button.dataset.targetTab = index;
      button.textContent = anchor.textContent;
      if (index === activeTab) button.setAttribute('aria-current', 'page');
      return button;
    });
    showDialog('Switch tabs', options, options[activeTab]);
  }
  function showMetric(card) {
    const metric = metrics[card.dataset.metric];
    if (!metric) return;
    const total = D.createElement('div');
    total.className = 'tc-metric-total';
    total.textContent = metric.live ? numberFormat.format(metric.value) : 'Unavailable';
    const source = D.createElement('p');
    source.textContent = metric.live ? 'From ' + metric.source : 'No usable local source is available.';
    const content = [total, source];
    if (card.dataset.metric === 'teams') {
      const explore = D.createElement('a');
      explore.href = '?page=clubs';
      explore.dataset.route = 'clubs';
      explore.className = 'tc-work-button';
      explore.textContent = 'Explore clubs';
      content.push(explore);
    }
    if (metric.by_competition?.length) {
      const listTitle = D.createElement('h3');
      const isCompetitionCount = card.dataset.metric === 'competitions';
      listTitle.textContent = isCompetitionCount ? 'Covered competitions' : 'By competition';
      const list = D.createElement('ul');
      list.className = 'tc-metric-list';
      for (const [name, count] of metric.by_competition) {
        const row = D.createElement('li');
        const label = D.createElement('span');
        const entry = badgeLabel('competitions', name);
        label.append(entry);
        if (isCompetitionCount && homeOverview.seasons?.[name]) {
          label.append(' · ' + homeOverview.seasons[name]);
        }
        row.append(label);
        if (!isCompetitionCount) {
          const value = D.createElement('strong');
          value.textContent = numberFormat.format(count);
          row.append(value);
        }
        list.append(row);
      }
      content.push(listTitle);
      if (['players', 'teams'].includes(card.dataset.metric)) {
        const note = D.createElement('p');
        note.textContent = 'A ' + (card.dataset.metric === 'players' ? 'player' : 'team') + ' can appear in several competitions.';
        content.push(note);
      }
      content.push(list);
      if (list.querySelector('.tc-sports-badge img')) content.push(badgeCredit());
    }
    showDialog(card.dataset.label, content);
    dialog.scrollTop = 0;
  }
  function moduleDescription(card) {
    const paragraph = D.createElement('p');
    paragraph.textContent = card.dataset.description;
    return paragraph;
  }
  function clearCompare() {
    delete compareAnchor.dataset.compare;
    compareAnchor = null;
    status.hidden = true;
    refreshControls();
  }
  function compareSelected() {
    const card = cards[selectedIndex];
    if (!card.dataset.module || dialog.open) return;
    if (!compareAnchor) {
      compareAnchor = card;
      card.dataset.compare = 'pinned';
      status.textContent = 'Comparing ' + card.dataset.module + '. Select another module.';
      status.hidden = false;
      refreshControls();
    } else if (compareAnchor !== card) {
      const entries = [compareAnchor, card].map(moduleCard => {
        const entry = D.createElement('div');
        entry.className = 'tc-dialog-item';
        const name = D.createElement('h3');
        name.textContent = moduleCard.dataset.module;
        entry.append(name, moduleDescription(moduleCard));
        return entry;
      });
      clearCompare();
      showDialog('Compare modules', entries);
    }
  }
  function runAction(action) {
    const card = cards[selectedIndex];
    switch (action) {
      case 'select':
        if (picker.open) {
          if (picker.contains(D.activeElement)) D.activeElement.click();
        } else if (dialog.open) {
          if (dialog.contains(D.activeElement)) {
            if (D.activeElement instanceof HTMLSelectElement) showPicker(D.activeElement);
            else D.activeElement.click();
          }
        } else if (header.contains(D.activeElement)) {
          D.activeElement.click();
        } else if (route !== 'home') {
          const activeEl = D.activeElement;
          if (activeEl && work.main.contains(activeEl) && activeEl.matches('.tc-club-hero,.tc-club-country,.tc-club-league')) {
            return;
          }
          const selectable = 'a[href],button:not(:disabled),select:not(:disabled),summary,input[type="checkbox"]:not(:disabled)';
          const target = activeEl && work.workspace.contains(activeEl) && !bar.contains(activeEl) && activeEl.matches(selectable)
            ? activeEl
            : (lastWorkspaceControl?.isConnected && lastWorkspaceControl.matches(selectable)
              ? lastWorkspaceControl : work.main.querySelector(selectable));
          if (target instanceof HTMLSelectElement) showPicker(target);
          else target?.click();
        } else if (card.dataset.metric) showMetric(card);
        else if (compareAnchor) compareSelected();
        else navigate(moduleRoutes[selectedIndex]);
        break;
      case 'back':
        if (picker.open) picker.close();
        else if (dialog.open) dialog.close();
        else if (route === 'home' && compareAnchor) clearCompare();
        else if (route !== 'home' && P.history.state?.tcPrevious) P.history.back();
        else if (route !== 'home') goToTab(0);
        break;
      case 'compare':
        if (route === 'home') compareSelected();
        else if (route === 'clubs') work.main.querySelector('.tc-club-toolbar button[aria-pressed]')?.click();
        break;
      case 'tabs': showTabs(); break;
      case 'prev': goToTab((rootTabIndex() + tabKeys.length - 1) % tabKeys.length); break;
      case 'next': goToTab((rootTabIndex() + 1) % tabKeys.length); break;
    }
  }
  function selectCardUnderPointer(event) {
    const art = event.target.closest('.tc-card .art');
    if (art) sel(Number(art.parentElement.dataset.i));
  }
  stage.addEventListener('pointermove', selectCardUnderPointer, listenerOptions);
  stage.addEventListener('focusin', selectCardUnderPointer, listenerOptions);
  work.workspace.addEventListener('focusin', event => {
    const target = event.target;
    if (target.matches('a[href],button,input,select,summary,.tc-club-country,.tc-club-hero,.tc-club-league') && !bar.contains(target)) {
      lastWorkspaceControl = target;
    }
  }, listenerOptions);
  wrapper.addEventListener('click', event => {
    const routeLink = event.target.closest('a[data-route]');
    if (routeLink && !(event.ctrlKey || event.metaKey || event.shiftKey || event.altKey)) {
      event.preventDefault();
      navigate(routeLink.dataset.route);
      return;
    }
    const button = event.target.closest('button');
    if (button?.dataset.action) {
      runAction(button.dataset.action);
    } else if (button?.dataset.targetTab !== undefined) {
      goToTab(Number(button.dataset.targetTab));
    } else if (route === 'home') {
      selectCardUnderPointer(event);
      if (button?.matches('.tc-card .art')) runAction('select');
    }
  }, listenerOptions);
  const directions = {ArrowLeft: [-1,0], ArrowRight: [1,0], ArrowUp: [0,-1], ArrowDown: [0,1]};
  const keyboardActions = {Enter: 'select', Escape: 'back', KeyC: 'compare', KeyT: 'tabs', BracketLeft: 'prev', BracketRight: 'next'};
  P.addEventListener('keydown', event => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    if (event.key === 'Escape' && event.target.closest?.('.tc-sports-select')?.matches(':open')) return;
    if (event.target.matches?.('.tc-stadium') && event.key.startsWith('Arrow')) return;
    if (event.target.closest?.('input,select,textarea,[contenteditable]') && event.key !== 'Escape') return;
    const direction = directions[event.key];
    const action = keyboardActions[event.code] || keyboardActions[event.key];
    const focusedControl = event.target.closest?.('button,a');
    if (direction) {
      event.preventDefault();
      event.stopPropagation();
      move(...direction);
    } else if (action && !(action === 'select' && wrapper.contains(focusedControl))) {
      event.preventDefault();
      event.stopPropagation();
      if (!event.repeat) runAction(action);
    }
  }, {...listenerOptions, capture: true});
  function setControlHints(input) {
    if (bar.dataset.input === input) return;
    bar.dataset.input = input;
    for (const [action, button] of Object.entries(actionButtons)) {
      const hint = keyHints[input][action];
      button.querySelector('kbd').textContent = hint;
      button.title = button.querySelector('span').textContent + ' (' + hint + ')';
    }
  }
  const showControllerFocus = controllerFocus();
  let gamepadFrame, previous;
  const repeatTimers = {left: 0, right: 0, up: 0, down: 0};
  let gamepadAvailable = typeof P.navigator.getGamepads === 'function';
  function setBadge(state, label) {
    if (badge.dataset.state === state) return;
    badge.dataset.state = state;
    badge.querySelector('.tc-pad-label').textContent = label;
    badge.title = state === 'idle' ? 'Focus this page and press a button on your controller' : label;
  }
  function updateGamepad() {
    P.cancelAnimationFrame(gamepadFrame);
    if (D.hidden) {
      previous = null;
      showControllerFocus();
      return;
    }
    let pad;
    if (gamepadAvailable) {
      try {
        pad = Array.from(P.navigator.getGamepads()).find(candidate => candidate?.connected);
      } catch (error) {
        if (error.name !== 'SecurityError') throw error;
        gamepadAvailable = false;
      }
    }
    if (!pad) {
      previous = null;
      showControllerFocus();
      setControlHints('keyboard');
      if (gamepadAvailable) setBadge('idle', 'No Controller');
      else setBadge('unavailable', 'Controller Unavailable');
      return;
    }

    setBadge('connected', 'Controller Connected');
    setControlHints(isPlayStation(pad) ? 'playstation' : 'gamepad');
    const active = D.activeElement;
    const focusScope = picker.open ? picker : dialog.open ? dialog : wrapper;
    if (active === work.main || active === focusScope || !focusScope.contains(active)) {
      const initial = focusScope === wrapper
        ? (route === 'home' ? cards[selectedIndex].querySelector('.art') : tabLinks[rootTabIndex()])
        : focusScope.querySelector('.tc-dialog-close');
      initial?.focus({preventScroll: true});
    }
    const [x = 0, y = 0, , ry3 = 0, , ry5 = 0] = pad.axes;
    const ry = Math.abs(ry3) > 0.15 ? ry3 : (pad.axes.length > 5 && Math.abs(ry5) > 0.15 ? ry5 : 0);
    const preferences = work.preferences();
    const deadzone = Number(preferences.deadzone) || .6;
    const vertical = preferences.invertY ? -y : y;
    const rightY = preferences.invertY ? -ry : ry;
    if (Math.abs(rightY) > 0.18) {
      const scrollStep = Math.sign(rightY) * Math.pow(Math.abs(rightY), 1.3) * 22;
      if (dialog.open) {
        dialog.scrollBy(0, scrollStep);
      } else if (route !== 'home' && work.workspace.scrollHeight > work.workspace.clientHeight + 4) {
        work.workspace.scrollBy(0, scrollStep);
      } else {
        let node = D.activeElement || wrapper;
        while (node && node !== D.body) {
          if (node.scrollHeight > node.clientHeight + 4 && /(auto|scroll)/.test(P.getComputedStyle(node).overflowY)) {
            node.scrollBy(0, scrollStep);
            break;
          }
          node = node.parentElement;
        }
        P.scrollBy(0, scrollStep);
      }
    }
    const pressed = button => Boolean(pad.buttons[button]?.pressed);
    const input = {
      index: pad.index,
      left: pressed(14) || x < -deadzone,
      right: pressed(15) || x > deadzone,
      up: pressed(12) || vertical < -deadzone,
      down: pressed(13) || vertical > deadzone,
      select: pressed(0),
      back: pressed(1),
      compare: pressed(2),
      tabs: pressed(3),
      prev: pressed(4),
      next: pressed(5),
      l2: pressed(6),
      r2: pressed(7),
    };
    const now = performance.now();
    if (previous?.index === input.index) {
      const dirs = [
        ['left', -1, 0], ['right', 1, 0], ['up', 0, -1], ['down', 0, 1],
      ];
      for (const [key, dx, dy] of dirs) {
        if (input[key]) {
          if (!previous[key]) {
            move(dx, dy, true);
            repeatTimers[key] = now + 340;
          } else if (now >= repeatTimers[key]) {
            move(dx, dy, true);
            repeatTimers[key] = now + 150;
          }
        } else {
          repeatTimers[key] = 0;
        }
      }
      if (input.l2 && !previous.l2) {
        if (route === 'clubs') {
          const heroes = [...work.main.querySelectorAll('.tc-club-hero[tabindex]')];
          heroes[0]?.focus({preventScroll: true});
        } else {
          work.main.querySelector('.tc-work-pager button:first-child')?.click();
        }
      }
      if (input.r2 && !previous.r2) {
        if (route === 'clubs') {
          const heroes = [...work.main.querySelectorAll('.tc-club-hero[tabindex]')];
          (heroes[1] || heroes[0])?.focus({preventScroll: true});
        } else {
          work.main.querySelector('.tc-work-pager button:last-child')?.click();
        }
      }
      for (const action of Object.keys(keyHints.keyboard)) {
        if (input[action] && !previous[action]) runAction(action);
      }
    }
    showControllerFocus(wrapper.contains(D.activeElement) ? D.activeElement : null);
    previous = input;
    gamepadFrame = P.requestAnimationFrame(updateGamepad);
  }

  P.addEventListener('gamepadconnected', updateGamepad, listenerOptions);
  P.addEventListener('gamepaddisconnected', updateGamepad, listenerOptions);
  P.addEventListener('focus', updateGamepad, listenerOptions);
  D.addEventListener('visibilitychange', updateGamepad, listenerOptions);
  const readRoute = () => new URLSearchParams(P.location.search).get('page') || 'home';
  mountStadium(stage.querySelector('.tc-stadium'), listenerOptions);
  P.addEventListener('popstate', () => navigate(readRoute(), false), listenerOptions);
  navigate(readRoute(), false);
  updateGamepad();
  return () => {
    discardPlots(wrapper);
    listeners.abort();
    P.cancelAnimationFrame(gamepadFrame);
    showControllerFocus();
  };
}
""".replace('__CLOSE_BUTTON__', json.dumps(close_button))
workspace_script = (HERE / "workspace.js").read_text(encoding="utf-8")
charts_script = (HERE / "charts.js").read_text(encoding="utf-8")
profiles_script = (HERE / "profiles.js").read_text(encoding="utf-8")
stadium_script = (HERE / "stadium.js").read_text(encoding="utf-8")
stage_component = st.components.v2.component(
    "tacticore_stage", html=html, js=f"{navigation.CONTROLS}\n{charts_script}\n{profiles_script}\n{workspace_script}\n{stadium_script}\n{script}", isolate_styles=False
)
stage_component(
    key="tacticore-stage",
    data={"metrics": metrics_data, "workspace": _load_workspace_payload(),
          "profiles": _profile_catalog(), "overview": _home_overview(), "badges": badge_assets.browser_urls(),
          "portraits": badge_assets.player_portraits(),
          "plotly": runtime.get_instance().media_file_mgr.add(_plotly_library(), "text/javascript", "tacticore-plotly")},
)
boot.empty()
