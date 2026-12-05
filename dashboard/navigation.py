"""Shared TactiCore navigation for the stadium and Analyst routes."""

import base64
from pathlib import Path

HERE = Path(__file__).parent
ART = "data:image/webp;base64," + base64.b64encode((HERE / "assets" / "ref_bg.webp").read_bytes()).decode()
CSS = (HERE / "navigation.css").read_text(encoding="utf-8")
CONTROLS = (HERE / "focus.js").read_text(encoding="utf-8")
ROOT_TABS = (
    ("home", "Home"), ("analytics", "Analytics"), ("data", "Data"),
    ("projects", "Projects"), ("settings", "Settings"), ("analyst", "Analyst"),
)
_CONTROLLER_BADGE = """
    <div class="tc-pad" data-state="idle" role="status"
         title="Focus this page and press a button on your controller">
      <svg class="tc-pad-frame" viewBox="0 0 490 96" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <linearGradient id="tc-pad-bg">
            <stop stop-color="#09111b"/>
            <stop offset="1" stop-color="#24334a"/>
          </linearGradient>
        </defs>
        <path d="M33 3H469L488 22L477 73L458 93H19L2 75L12 23Z"
              fill="url(#tc-pad-bg)" stroke="#95a8c0" stroke-width="2.5" stroke-linejoin="round"/>
      </svg>
      <svg class="tc-pad-icon" viewBox="0 0 48 32" fill="none" stroke="currentColor"
           stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M15 5h18c5 0 7 3 9 7l4 12c1 4-3 6-6 3l-6-6H14l-6 6c-3 3-7 1-6-3l4-12c2-4 4-7 9-7Z"/>
        <path d="M12 13h8m-4-4v8"/>
        <circle cx="31" cy="13" r="1" fill="currentColor"/>
        <circle cx="35" cy="9" r="1" fill="currentColor"/>
        <circle cx="39" cy="13" r="1" fill="currentColor"/>
        <circle cx="35" cy="17" r="1" fill="currentColor"/>
      </svg>
      <span class="tc-pad-dot" aria-hidden="true"></span>
      <span class="tc-pad-label">No Controller</span>
    </div>
"""

def header(active=None):
    links = []
    for route, title in ROOT_TABS:
        current = ' aria-current="page"' if route == active else ""
        links.append(f'<a href="?page={route}" data-route="{route}"{current}>{title}</a>')
    return f'''
<header class="tc-header">
  <a class="tc-brand" href="?page=home" data-route="home" aria-label="TactiCore Home"></a>
  <nav class="tc-header-nav" aria-label="Main navigation">{"".join(links)}</nav>
  {_CONTROLLER_BADGE}
</header>
'''
