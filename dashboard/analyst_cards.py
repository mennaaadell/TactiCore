"""Profile cards opened from the Analyst's player and club columns."""

from html import escape
import math

import pandas as pd
import streamlit as st

import analyst_data as data
from badge_assets import data_url as badge_url, portrait_catalog, portrait_data_url


ENTITIES = {
    'Player': ('player_id', ('Player', 'Player_Name', 'player')),
    'Club': ('team_id', ('Team', 'Team_Name', 'team')),
}
PLAYER_SEASON = (
    ('Appearances', 'Appearances', ',.0f', ''),
    ('Total_Minutes', 'Minutes', ',.0f', ''),
    ('Event_Goals', 'Goals', ',.0f', ''),
    ('Event_xG', 'Expected goals', ',.2f', ''),
    ('Passing_Accuracy', 'Pass accuracy', ',.1f', '%'),
    ('Event_Progressive_Passes', 'Progressive passes', ',.0f', ''),
)
CLUB_SEASON = (
    ('Matches_Played', 'Matches', ',.0f', ''),
    ('Points_Per_Match', 'Points per match', ',.2f', ''),
    ('Total_Goals_For_90', 'Goals for', ',.0f', ''),
    ('Total_Goals_Against_90', 'Goals against', ',.0f', ''),
    ('Passing_Accuracy', 'Pass accuracy', ',.1f', '%'),
    ('Event_xG', 'Expected goals', ',.2f', ''),
)


def _name(row, kind):
    return next((str(row[c]) for c in ENTITIES[kind][1] if pd.notna(row.get(c))), '')


def _card(kind, row):
    name = _name(row, kind)
    if name and pd.notna(row.get(ENTITIES[kind][0])):
        return kind, name, row
    return None


def _select_card(rows, key, kind):
    click = st.session_state[key]
    if click is not None and 0 <= click.row < len(rows):
        card = _card(kind, rows[click.row])
        if card:
            st.session_state['analyst_profile_card'] = card


def _pick_card(options, key):
    selected = st.session_state[key]
    if selected is not None:
        st.session_state['analyst_profile_card'] = options[selected]
        st.session_state[key] = None


def profile_actions(frame, table_key):
    columns = {}
    rows = frame.to_dict('records')
    available = {}
    for kind, (id_column, names) in ENTITIES.items():
        column = next((name for name in names if name in frame), None)
        if column and id_column in frame and frame[id_column].notna().any():
            available[kind] = id_column
            key = f'{table_key}.card.{id_column}'
            columns[column] = st.column_config.ButtonColumn(
                kind, width='medium', alignment='left',
                help=f'Open the {kind.lower()} card', key=key, on_click=_select_card,
                args=(rows, key, kind),
            )
    options = {}
    for row in rows:
        for kind, id_column in available.items():
            card = _card(kind, row)
            if card:
                identity = (kind, row[id_column], row.get('team_id') if kind == 'Player' else None,
                            row.get('comp'), row.get('season'))
                options.setdefault(tuple(part if pd.notna(part) else None for part in identity), card)
    if options:
        key = f'{table_key}.card-picker'
        st.selectbox('Open a profile card', options, index=None, placeholder='Choose a player or club',
                     width=375, key=key, format_func=lambda item: _option_label(options[item]),
                     on_change=_pick_card, args=(options, key))
    return columns


def _option_label(card):
    kind, name, row = card
    return ' · '.join(str(part) for part in (name, kind, _name(row, 'Club') if kind == 'Player' else None,
                      row.get('Competition', row.get('comp')), row.get('Season label', row.get('season')))
                      if pd.notna(part) and part)


def _lookup(source, columns, filters):
    schema = data.inventory().get(source, (None, None, {}))[2]
    if not schema or any(key not in schema for key in filters):
        return {}
    select = ', '.join(data.identifier(column) for column in columns if column in schema)
    if not select:
        return {}
    where, params = data.where(filters)
    found = data.query(source, f'SELECT {select} FROM source{where} LIMIT 1', params)
    return found.iloc[0].to_dict() if len(found) else {}


def _stats(metrics, values):
    entries = []
    for column, label, fmt, unit in metrics:
        value = values.get(column)
        if pd.notna(value) and math.isfinite(float(value)):
            entries.append(f'<div><dt>{label}</dt><dd>{float(value):{fmt}}{unit}</dd></div>')
    return f'<dl class="tc-card-stats">{"".join(entries)}</dl>' if entries else ''


@st.dialog('Profile card', width='medium')
def show_card(kind, name, row, competition, season):
    player = kind == 'Player'
    key = ENTITIES[kind][0]
    entity = int(row[key])
    season_keys = ('player_id', 'team_id', 'comp', 'season') if player else ('team_id', 'comp', 'season')
    route = 'player' if player else 'team'
    season_metrics = PLAYER_SEASON if player else CLUB_SEASON
    summary = {}
    if all(pd.notna(row.get(field)) for field in season_keys):
        # Look up the exact combination from the clicked row, including the club for transferred players.
        filters = {field: int(row[field]) if field.endswith('_id') else row[field] for field in season_keys}
        summary = _lookup(f'features/{route}_season_features.parquet',
                          [column for column, *_ in season_metrics], filters)

    if player:
        identity = _lookup('raw/players.parquet',
                           ('main_position', 'n_appearances', 'minutes', 'n_starts'), {key: entity})
        image = portrait_data_url(entity, name)
        crest = badge_url('teams', _name(row, 'Club'))
        position = row.get('Position_Group')
        if pd.isna(position) or position in ('', 'Unknown'):
            position = identity.get('main_position')
        detail = ' · '.join(str(part).replace('_', ' ') for part in (position, _name(row, 'Club'))
                            if pd.notna(part) and part)
        history_metrics = (
            ('n_appearances', 'Appearances', ',.0f', ''),
            ('n_starts', 'Starts', ',.0f', ''),
            ('minutes', 'Minutes', ',.0f', ''),
        )
    else:
        identity = _lookup('raw/teams.parquet', ('country', 'n_matches'), {key: entity})
        image = badge_url('teams', name)
        crest = None
        detail = str(identity['country']) if pd.notna(identity.get('country')) else ''
        history_metrics = (('n_matches', 'Matches', ',.0f', ''),)
    context = ' · '.join(str(part) for part in (competition, season) if pd.notna(part) and part)
    image_tag = f'<img class="tc-card-art" src="{escape(image)}" alt="">' if image else ''
    crest_tag = f'<img src="{escape(crest)}" alt="">' if crest else ''
    stats = _stats(season_metrics, summary)
    scope = 'Season performance' if stats else 'Recorded history'
    if not stats:
        stats = _stats(history_metrics, identity)
    st.html(f'''<section class="tc-entity-card">
        <div class="tc-card-identity">
          {image_tag}
          <div>
            <span class="tc-card-kind">{kind}</span>
            <h2>{escape(name)}</h2>
            <p class="tc-card-detail">{crest_tag}{escape(detail)}</p>
            <p>{escape(context)}</p>
          </div>
        </div>
        <div class="tc-card-performance">
          <h3>{scope}</h3>
          {stats or '<p>No performance figures are available in the local data.</p>'}
        </div>
    </section>''')
    portrait = portrait_catalog().get(str(entity)) if player else None
    if portrait:
        _, credit = portrait
        author = credit['author'] or 'Wikimedia Commons'
        license_name = credit['license']
        license_link = f"[{license_name}]({credit['licenseUrl']})" if credit['licenseUrl'] else license_name
        st.caption(f"Photo by [{author}]({credit['url']}) · {license_link} · Resized")
