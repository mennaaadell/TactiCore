"""Display-only badges and licensed player photos bundled with TactiCore."""

import base64
from html import escape
import json
from functools import lru_cache
from pathlib import Path
import re

from streamlit import runtime


ASSETS = Path(__file__).parent / 'assets'


@lru_cache(maxsize=1)
def catalog():
    mapping = json.loads((ASSETS / 'sports_artwork.json').read_text(encoding='utf-8'))
    result = {}
    for category in ('teams', 'competitions'):
        names = {}
        for label, record in mapping[category].items():
            provider_id = record['providerId']
            path = ASSETS / 'badges' / category / f'{provider_id}.webp'
            if path.is_file():
                names[label] = path
        result[category] = names
    return result


@lru_cache(maxsize=512)
def _bytes(path):
    return path.read_bytes()


def browser_urls():
    manager = runtime.get_instance().media_file_mgr
    return {
        category: {
            name: manager.add(_bytes(path), 'image/webp', f'tacticore-badge-{category}-{path.stem}')
            for name, path in names.items()
        }
        for category, names in catalog().items()
    }


@lru_cache(maxsize=256)
def _data_url(path):
    return 'data:image/webp;base64,' + base64.b64encode(_bytes(path)).decode('ascii')


@lru_cache(maxsize=512)
def _initials_url(name):
    words = re.findall(r'[^\W_]+', name)
    if not words:
        return None
    initials = words[0][:3] if len(words) == 1 else ''.join(word[0] for word in words[:3])
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">'
           '<rect x="1" y="1" width="38" height="38" rx="7" fill="#253933" stroke="#627665"/>'
           '<text x="20" y="25" text-anchor="middle" font-family="sans-serif" font-weight="bold" '
           f'font-size="13" fill="#deebd8">{escape(initials.upper())}</text></svg>')
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode('utf-8')).decode('ascii')


def data_url(category, name):
    if not isinstance(name, str):
        return None
    path = catalog()[category].get(name)
    return _data_url(path) if path else _initials_url(name)


@lru_cache(maxsize=1)
def portrait_catalog():
    manifest = ASSETS / 'player_portraits.json'
    if not manifest.is_file():
        return {}
    entries = {}
    for player_id, credit in json.loads(manifest.read_text(encoding='utf-8')).items():
        if player_id.isascii() and player_id.isdigit():
            path = ASSETS / 'portraits' / f'{player_id}.webp'
            if path.is_file():
                entries[player_id] = (path, credit)
    return entries


def player_portraits():
    manager = runtime.get_instance().media_file_mgr
    return {
        player_id: {**credit, 'image': manager.add(_bytes(path), 'image/webp', f'tacticore-portrait-{player_id}')}
        for player_id, (path, credit) in portrait_catalog().items()
    }


def portrait_data_url(player_id, name):
    portrait = portrait_catalog().get(str(player_id))
    if portrait:
        return _data_url(portrait[0])
    return _initials_url(name) if isinstance(name, str) else None
