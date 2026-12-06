"""Streamlit analyst tools for the existing TactiCore notebook outputs."""

import math
from html import escape
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st
from plotly import graph_objects as go

import analyst_data as data
import analyst_cards as cards
import analyst_insights as insights
import analyst_storage as local
import insight_charts
import navigation
from badge_assets import catalog as badge_catalog, data_url as badge_url, portrait_catalog, portrait_data_url


MATCHES = 'raw/matches.parquet'
TEAMS = 'raw/teams.parquet'
PLAYERS = 'raw/players.parquet'
COMPETITIONS = 'raw/competitions.parquet'
EVENTS = 'features/events_features.parquet'
DNA = 'benchmarking/player_dna.parquet'
CLUSTERS = 'clustering/player_clusters.parquet'
CONTEXT = 'marts/contextual_performance/player_context.parquet'
PLAYER_SPATIAL = 'marts/spatial_performance/player_spatial.parquet'
TEAM_SPATIAL = 'marts/spatial_performance/team_spatial.parquet'
ROLLUP = 'marts/olap/passing_rollup.parquet'
TRANSITIONS = 'marts/tactical_performance/action_transitions.parquet'
FINDINGS = 'analytics/analytical_findings.parquet'

SECTIONS = {
    'coursework': 'Coursework Overview',
    'players': 'Player Intelligence', 'comparison': 'Player Comparison Lab',
    'explain': 'Explainable Analytics', 'teams': 'Team Intelligence', 'matches': 'Match Center',
    'history': 'Historical Match Intelligence', 'tactics': 'Tactical Investigation Lab', 'whatif': 'What-If Analysis',
    'xt': 'Expected Threat Explorer', 'scouting': 'Smart Scouting', 'recommendations': 'Recommendation Center',
    'olap': 'Analyst Lab · OLAP', 'data': 'Data Explorer', 'workspace': 'My Workspace', 'reports': 'Report Builder',
}

INSIGHT_HEADERS = {
    'whatif': ('Adjust the way a team plays and compare the scenario with its observed match averages.', '?page=analyst&section=tactics'),
    'explain': ('See what went into a player’s rating, with position benchmarks and match evidence.', '?page=analyst&section=players'),
    'history': ('Find fixtures by game state, opponent strength and the result after 90 minutes.', '?page=analyst&section=matches'),
}

_SHELL = st.components.v2.component(
    'tacticore_analyst_shell',
    isolate_styles=False,
    html=f'<div class="tc-analyst-shell">{navigation.header("analyst")}'
         '<div class="tc-analyst-bar"><details class="tc-analyst-sections">'
         '<summary>Analyst workspace <strong></strong></summary>'
         '<nav aria-label="Analyst sections"></nav></details>'
         '<div class="tc-analyst-hints">'
         '<span><kbd>↔ ↑↓</kbd> Move</span><span><kbd>Enter</kbd> Select</span>'
         '<span><kbd>Esc</kbd> Back</span><span><kbd>T</kbd> Sections</span>'
         '</div></div></div>',
    js=navigation.CONTROLS + '\n' + Path(__file__).with_name('analyst_controls.js').read_text(encoding='utf-8'),
)

NAMES = {
    'comp': ('Competition', COMPETITIONS, 'comp', 'competition'), 'season': ('Season', None, None, None),
    'player_id': ('Player', PLAYERS, 'player_id', 'player'), 'team_id': ('Team', TEAMS, 'team_id', 'team'),
    'Position_Group': ('Position', None, None, None), 'Cluster_ID': ('Cluster', None, None, None),
    'Context_Type': ('Context type', None, None, None), 'Context_Value': ('Context', None, None, None),
    'Pitch_Zone': ('Pitch zone', None, None, None),
}


def available(source):
    if source in data.inventory():
        return True
    st.info(f'Unavailable locally · {source}')
    return False


@st.cache_data(ttl=600, show_spinner=False)
def labels(source, key, value):
    if source not in data.inventory():
        return {}
    return dict(data.query(source, f'SELECT {data.identifier(key)}, {data.identifier(value)} FROM source').itertuples(index=False, name=None))


def season_name(value):
    code = str(value)
    return f'20{code[:2]}/{code[2:]}' if len(code) == 4 and code.isdigit() and int(code[2:]) == int(code[:2]) + 1 else code


@st.cache_data(ttl=600, show_spinner=False)
def calendar_competitions():
    if 'competition_type' not in data.inventory().get(COMPETITIONS, (None, None, {}, None))[2]:
        return set()
    return set(data.query(COMPETITIONS, "SELECT comp FROM source WHERE competition_type IN ('international_tournament','intercontinental_club')").comp)


def season_scope(source, filters):
    clause, params = data.where(filters)
    excluded = sorted(calendar_competitions()) if 'season' in filters and 'comp' not in filters else []
    if excluded and 'comp' in data.inventory()[source][2]:
        clause += ' AND comp NOT IN (' + ','.join('?' for _ in excluded) + ')'
        params += tuple(excluded)
    return clause, params


def readable_entities(frame):
    for column in ('comp','team_id','player_id'):
        title, ref, pk, label = NAMES[column]
        if column in frame and title not in frame and f'{title}_Name' not in frame:
            frame.insert(0, title, frame[column].map(labels(ref, pk, label)))
    if 'season' in frame and 'comp' in frame:
        values = frame.season.map(season_name).where(~frame.comp.isin(calendar_competitions()), frame.season)
        frame.insert(min(3, len(frame.columns)), 'Season label', values)
    return frame


def filters_for(source, names, key):
    columns = data.inventory()[source][2]
    filters = {}
    supported = [column for column in names if column in columns]
    saved = st.session_state.get('restored_filters', {}).get(source, {})
    groups = st.columns(min(4, len(supported))) if supported else []
    for index, column in enumerate(supported):
        title, ref, pk, label = NAMES.get(column, (column.replace('_', ' '), None, None, None))
        names_by_id = labels(ref, pk, label) if ref else {}
        lookup = data.options(source, column, filters, limit=30_000 if column == 'player_id' else 600)
        if column == 'season':
            lookup = [code for code in lookup if season_name(code) != str(code) and filters.get('comp') not in calendar_competitions()]
        elif names_by_id:
            lookup.sort(key=lambda value: (str(names_by_id.get(value, value)).casefold(), str(value)))
        choices = [None, *lookup]
        def display(value, field=column, mapping=names_by_id):
            if value is None:
                return 'All'
            if field in ('player_id', 'team_id'):
                return f'{mapping.get(value, "Unknown")} · {value}'
            return season_name(value) if field == 'season' else str(mapping.get(value, value))
        widget_key = f'{key}.{source}.{column}.{st.session_state.get("filter_revision", 0)}'
        value = groups[index % len(groups)].selectbox(title, choices, format_func=display,
            index=choices.index(saved[column]) if saved.get(column) in lookup else 0, key=widget_key)
        if value is not None:
            filters[column] = value
    return filters


def evidence(source, method, filters=None):
    active = ', '.join(f'{key}={value}' for key, value in (filters or {}).items()) or 'All available records'
    summary = f'{method} Filters: {active}.'
    st.caption(f'Source · `{source}`. {summary}')
    return summary


def frame_table(frame, title, *, profile_key=None):
    if frame.empty:
        st.info('No records for the current selection.')
    else:
        preview = frame
        config = {}
        player_column = next((column for column in ('Player', 'Player_Name', 'player') if column in frame), None)
        if player_column is not None and 'player_id' in frame and 'Portrait' not in frame:
            portraits = [portrait_data_url(pid, name) for pid, name in zip(frame['player_id'], frame[player_column])]
            if any(portraits):
                preview = frame.copy()
                preview.insert(frame.columns.get_loc(player_column), 'Portrait', portraits)
                config['Portrait'] = st.column_config.ImageColumn('Portrait', width='small',
                    help='Bundled Wikimedia Commons photos. See the player profile for credit and license.')
        for category, columns, heading in (
            ('teams', ('Team', 'Team_Name', 'team'), 'Crest'),
            ('competitions', ('Competition', 'competition'), 'Badge'),
        ):
            column = next((name for name in columns if name in preview.columns), None)
            if column is None or heading in preview.columns:
                continue
            images = preview[column].map(lambda name: badge_url(category, name))
            if images.notna().any():
                if preview is frame:
                    preview = frame.copy()
                preview.insert(preview.columns.get_loc(column), heading, images)
                config[heading] = st.column_config.ImageColumn(heading, width='small',
                    help='Artwork via TheSportsDB. Initials indicate unavailable artwork.')
        if profile_key:
            config.update(cards.profile_actions(frame, profile_key))
        st.dataframe(preview, hide_index=True, width='stretch', alt=title, column_config=config)


def capture(title, source, frame, method, key, filters=None, kind='Analysis'):
    if frame.empty:
        return
    snapshot = {'title': title, 'source': source, 'method': method, 'table': frame.to_json(orient='split', date_format='iso', default_handler=str)}
    cols = st.columns(3 if filters is not None else 2)
    if cols[0].button('Save to workspace', key=f'{key}.save'):
        local.save(kind, title, snapshot)
        st.toast('Saved locally')
    cols[1].download_button('Export CSV', local.csv_bytes(frame), file_name='tacticore.csv', mime='text/csv', key=f'{key}.csv')
    if filters is not None and cols[2].button('Save filters', key=f'{key}.filter-save'):
        local.save('Saved filter', title, {'source': source, 'filters': filters, 'section': st.session_state['active_analyst_area']})
        st.toast('Filters saved locally')


def explorer(source, title, method, fields=(), key='explorer', default_sort=None, minimum=None):
    if not available(source):
        return
    filters = filters_for(source, fields, key)
    clause, params = season_scope(source, filters)
    if minimum:
        clause += (' AND ' if clause else ' WHERE ') + f'{data.identifier(minimum[0])} >= ?'
        params = (*params, minimum[1])
    total = int(data.query(source, f'SELECT count(*) FROM source{clause}', params).iat[0, 0]) if clause else data.count(source)
    controls = st.columns([3, 1, 1])
    columns = list(data.inventory()[source][2])
    sortable = [c for c in columns if not data.inventory()[source][2][c].startswith(('list', 'struct', 'map'))]
    sort = controls[0].selectbox('Sort by', [None, *sortable], format_func=lambda value: value or 'Stored order',
        index=sortable.index(default_sort) + 1 if default_sort in sortable else 0, key=f'{key}.sort')
    descending = controls[1].checkbox('High to low', value=bool(default_sort and default_sort != 'Similarity_Rank'), key=f'{key}.descending')
    page = controls[2].number_input('Page', 1, max(1, math.ceil(total / 25)), 1, key=f'{key}.page.{total}')
    order = f' ORDER BY {data.identifier(sort)} {"DESC" if descending else "ASC"} NULLS LAST' if sort else ''
    frame = readable_entities(data.query(source, f'SELECT * FROM source{clause}{order} LIMIT 25 OFFSET ?', (*params, (page - 1) * 25)))
    st.caption(f'{total:,} matching records · 25 rows per page')
    frame_table(frame, title, profile_key=key)
    conditions = {**filters, **({f'{minimum[0]} minimum': minimum[1]} if minimum else {})}
    summary = evidence(source, method + ' Saved findings capture the displayed page.', conditions)
    capture(title, source, frame, summary, key, filters if minimum is None and fields else None)


def family(title, sources, methods, key):
    if not sources:
        st.info('No tables in this analysis family are available locally.')
        return
    restored = st.session_state.get('restored_filters', {})
    choices = list(sources)
    choice = st.selectbox('Analysis table', choices, key=f'{key}.family',
        index=next((i for i, name in enumerate(choices) if sources[name] in restored), 0))
    explorer(sources[choice], f'{title} · {choice}', methods.get(choice, 'Persisted notebook result. Column labels follow the notebook schema.'),
             (*NAMES, 'Split', 'Pattern_ID', 'Rule_ID'), f'{key}.{choice}')


def family_files(*prefixes):
    return {path.removesuffix('.parquet').replace('/', ' / ').replace('_', ' '): path
            for path in data.inventory() if path.startswith(prefixes)}


def pitch(frame):
    outlines = [[(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)], [(50, 0), (50, 100)],
        [(0, 21), (17, 21), (17, 79), (0, 79)], [(100, 21), (83, 21), (83, 79), (100, 79)],
        [(50 + 9 * math.cos(i * math.pi / 16), 50 + 14 * math.sin(i * math.pi / 16)) for i in range(33)]]
    lines = pd.DataFrame([(x,y,index,order) for index, path in enumerate(outlines) for order,(x,y) in enumerate(path)],
                         columns=['x','y','line','order'])
    scales = dict(x=alt.X('x:Q', scale=alt.Scale(domain=[0,100]), axis=None),
                  y=alt.Y('y:Q', scale=alt.Scale(domain=[0,100]), axis=None))
    field = alt.Chart(lines).mark_line(color='#759b88').encode(**scales, detail='line:N', order='order:Q')
    events = alt.Chart(frame).mark_circle(size=38, opacity=.65, color='#bafd43').encode(**scales,
        tooltip=['team','player','expanded_minute','x','y'])
    st.altair_chart((field + events).properties(height=310, title='Recorded pitch locations'), width='stretch')


def player_views(scouting=False):
    restored = next(iter(st.session_state.get('restored_filters', {})), '')
    if scouting:
        default = 'Similar players' if restored == 'recommendations/similar_players.parquet' else 'Benchmarks' if restored.startswith('benchmarking/') else 'Search profiles'
        tabs = st.tabs(['Search profiles', 'Similar players', 'Benchmarks'], default=default, on_change='rerun', key='scouting-tabs')
        if tabs[0].open:
            with tabs[0]:
                if available(CLUSTERS):
                    minutes = st.number_input('Minimum minutes', min_value=0, step=90, value=900)
                    explorer(CLUSTERS, 'Scouting profile search', 'Persisted archetypes and technical ratings for eligible player-season profiles.',
                             ('comp','season','Position_Group','Cluster_ID','player_id'), 'scout', 'Technical_Rating', ('Total_Minutes', minutes))
                    names = labels(PLAYERS, 'player_id', 'player')
                    shortlisted = st.selectbox('Shortlist a player', sorted(names, key=lambda i:str(names[i]).casefold()),
                                              index=None, format_func=lambda i:f'{names[i]} · {i}')
                    if shortlisted is not None and st.button('Add to scouting shortlist'):
                        local.save('Scouting shortlist', names[shortlisted], {'id':shortlisted, 'source':PLAYERS})
                        st.toast('Added to scouting shortlist')
                    st.markdown('[Player Comparison Lab](?page=analyst&section=comparison) · [My Workspace](?page=analyst&section=workspace) · [Scouting reports](?page=analyst&section=reports)')
        if tabs[1].open:
            with tabs[1]:
                explorer('recommendations/similar_players.parquet','Similar player matches',
                         'Ranks and style distances are the persisted recommendation output. Lower distance indicates more similar recorded style.',
                         ('player_id','team_id','comp','season'), 'scout-sim', 'Similarity_Rank')
        if tabs[2].open:
            with tabs[2]:
                family('Scouting benchmarks', family_files('benchmarking/'), {}, 'scout-bench')
        return
    default = next((name for prefix, name in [('benchmarking/','Benchmarking'), ('clustering/','Clusters'),
        ('marts/','Spatial & contextual'), ('recommendations/','Similar players')] if restored.startswith(prefix)), 'Player seasons')
    tabs = st.tabs(['Player seasons', 'Benchmarking', 'Clusters', 'Spatial & contextual', 'Similar players'], default=default, on_change='rerun', key='player-tabs')
    if tabs[0].open:
        with tabs[0]:
            explorer('features/player_season_features.parquet', 'Player season history', 'One row per player, team, competition and season.',
                     ('comp','season','player_id','team_id','Position_Group'), 'p-history')
            st.markdown('[Open detailed player profiles](?page=players)')
    if tabs[1].open:
        with tabs[1]:
            family('Player benchmarks', family_files('benchmarking/'), {}, 'p-bench')
    if tabs[2].open:
        with tabs[2]:
            family('Clustering', family_files('clustering/'), {}, 'p-cluster')
    if tabs[3].open:
        with tabs[3]:
            family('Player evidence', {'Pitch zones':PLAYER_SPATIAL, 'Match context':CONTEXT}, {}, 'p-evidence')
    if tabs[4].open:
        with tabs[4]:
            explorer('recommendations/similar_players.parquet', 'Similar players', 'Published notebook style distance and rank.',
                     ('player_id','team_id','comp','season'), 'p-sim')

def compare_players():
    if not available(DNA):
        return
    filters = filters_for(DNA, ('comp', 'season', 'Position_Group'), 'compare')
    term, params = season_scope(DNA, filters)
    metrics = ['Passing_Percentile', 'Shooting_Percentile', 'Tackling_Percentile', 'Aerial_Percentile', 'Dribbling_Percentile']
    fields = ['player_id', 'team_id', 'comp', 'season', 'Player_Name', 'Team_Name', 'Position_Group', 'Total_Minutes', *metrics]
    profiles = data.query(DNA, f'SELECT {", ".join(fields)} FROM source{term} ORDER BY Player_Name, season DESC, comp, team_id', params)
    profile_labels = [f'{r.Player_Name} · {r.Team_Name} · {r.comp} {season_name(r.season)} · {r.player_id}' for r in profiles.itertuples()]
    picks = st.multiselect('Player-season profiles', range(len(profiles)), format_func=lambda i: profile_labels[i], max_selections=6)
    if len(picks) < 2:
        st.info('Select at least two player-season profiles.')
        return
    selected = profiles.iloc[picks]
    fig = go.Figure()
    spokes = [metric.removesuffix('_Percentile') for metric in metrics]
    for index, row in selected.iterrows():
        values = [float(row[name]) if pd.notna(row[name]) else None for name in metrics]
        fig.add_trace(go.Scatterpolar(r=values + values[:1], theta=spokes + spokes[:1], mode='lines+markers', name=profile_labels[index]))
    fig.update_layout(template='plotly_dark', height=380, polar=dict(radialaxis=dict(range=[0, 100])))
    st.plotly_chart(fig, width='stretch')
    frame_table(selected, 'Comparison of selected player-season benchmarks', profile_key='player-compare')
    method = evidence(DNA, 'Persisted percentiles compare players against their position cohorts. Missing attributes remain missing. Percentiles from different cohorts compare relative standing.', filters)
    capture('Player comparison', DNA, selected, method, 'player-comparison', kind='Comparison')
    evidence_type = st.segmented_control('Comparison evidence', ['Pitch zones', 'Match context'], default='Pitch zones')
    source = PLAYER_SPATIAL if evidence_type == 'Pitch zones' else CONTEXT
    if not available(source):
        return
    dimension = 'Pitch_Zone' if source == PLAYER_SPATIAL else 'Context_Type, Context_Value'
    rows = []
    for i, row in selected.iterrows():
        scope = {name: row[name] for name in fields[:4]}
        where, values = data.where(scope)
        result = data.query(source, f'SELECT {dimension}, Passes, Successful_Passes, Shots, Passing_Accuracy FROM source{where} ORDER BY 1', values)
        result.insert(0, 'Profile', profile_labels[i])
        rows.append(result)
    combined = pd.concat(rows, ignore_index=True)
    frame_table(combined, 'Spatial or contextual player profile evidence')
    method = evidence(source, 'Recorded pass and shot counts by published pitch zone or match context for the selected composite profiles.', { 'profiles': '; '.join(profile_labels[i] for i in picks)})
    capture('Player comparison evidence', source, combined, method, 'player-comparison-evidence', kind='Comparison')


def team_views():
    source = 'features/team_season_features.parquet'
    mode = st.segmented_control('Team analysis', ['Compare seasons', 'Team tables', 'Team context', 'Opponent strength'], default='Compare seasons')
    if mode == 'Team tables':
        family('Team Intelligence', {'Season metrics':source, 'Match metrics':'features/team_match_features.parquet',
            'Pitch zones':TEAM_SPATIAL, 'Transitions':TRANSITIONS}, {}, 'team-data')
        st.markdown('[Open club profiles and recorded squads](?page=clubs)')
        return
    if mode == 'Team context':
        if not available(source) or not available(EVENTS):
            return
        filters = filters_for(source, ('comp','season','team_id'), 'team-context')
        dimension = st.selectbox('Context', ['Opponent_Strength','Score_State','Home_Away'], format_func=lambda name:name.replace('_',' '))
        if len(filters) < 3:
            st.info('Select a competition, season and team to aggregate its recorded events.')
            return
        clause, params = data.where(filters)
        context = data.identifier(dimension)
        frame = data.query(EVENTS, f'''SELECT {context} AS Context, count(*) AS Events,
            count(*) FILTER (WHERE Eligible_Pass) AS Passes,
            sum(Pass_Success) FILTER (WHERE Eligible_Pass) AS Completed_Passes,
            round(100.0 * sum(Pass_Success) FILTER (WHERE Eligible_Pass) /
              nullif(count(*) FILTER (WHERE Eligible_Pass), 0), 2) AS Pass_Accuracy_Pct
            FROM source{clause} AND Eligible_Team GROUP BY 1 ORDER BY Events DESC''', params)
        frame_table(frame, 'Recorded team performance by context')
        method = evidence(EVENTS, 'Uses eligible team events and the feature pipeline’s recorded context labels. Passing accuracy divides eligible completed passes by eligible attempts. Unclassified context remains blank.', {**filters,'context':dimension})
        capture('Team context', EVENTS, frame, method, 'team-context')
        return
    if mode == 'Opponent strength':
        explorer('analytics/q05_opposition_strength.parquet', 'Performance by opponent strength',
                 'Notebook 05 opposition-strength grouping. Uses recorded actions with published opponent classification.', key='opponent')
        return
    if not available(source):
        return
    filters = filters_for(source, ('comp','season'), 'team-compare')
    names = labels(TEAMS, 'team_id', 'team')
    ids = data.options(source, 'team_id', filters, limit=1000)
    picks = st.multiselect('Compare teams', sorted(ids, key=lambda i: names.get(i, str(i))), format_func=lambda i: names.get(i, str(i)), max_selections=6)
    if not picks:
        st.info('Select teams to compare.')
        return
    term, params = season_scope(source, filters)
    term += (' AND ' if term else ' WHERE ') + 'team_id IN (' + ','.join('?' for _ in picks) + ')'
    metrics = ['Points_Per_Match','Goals_Per_Match','Goals_Conceded_Per_Match','Passing_Accuracy','Event_xG']
    frame = data.query(source, f'SELECT team_id, comp, season, Matches_Played, {", ".join(metrics)} FROM source{term} ORDER BY season, comp, team_id', (*params,*picks))
    frame.insert(0, 'Team', frame.team_id.map(names))
    measure = st.selectbox('Chart metric', metrics, format_func=lambda value:value.replace('_',' '))
    frame['Season label'] = frame.season.map(season_name).where(~frame.comp.isin(calendar_competitions()), frame.season)
    st.altair_chart(alt.Chart(frame).mark_point(size=95, filled=True).encode(x='Season label:N', y=f'{measure}:Q', color='Team:N',
        tooltip=['Team','comp','Season label',measure]), width='stretch')
    frame_table(frame, 'Team season comparison', profile_key='team-compare')
    method = evidence(source, 'Published team-season metrics. Match rates use the notebook match population; xG sums recorded event xG.', {**filters, 'team IDs':picks})
    capture('Team comparison', source, frame, method, 'teams-compare', kind='Comparison')


def match_center():
    if not available(MATCHES):
        return
    filters = filters_for(MATCHES, ('comp','season'), 'matches')
    search = st.text_input('Find fixtures by home or away team', placeholder='Club or national team')
    term, params = season_scope(MATCHES, filters)
    if search.strip():
        term += (' AND ' if term else ' WHERE ') + '(contains(lower(home_team), ?) OR contains(lower(away_team), ?))'
        params += (search.lower().strip(),) * 2
    fields = 'match_id, comp, season, date, home_team, away_team, home_score, away_score, home_ht_score, away_ht_score, venue'
    df = data.query(MATCHES, f'SELECT {fields} FROM source{term} ORDER BY date DESC, match_id DESC LIMIT 500', params)
    linked_match = st.query_params.get('match_id', '')
    default_fixture = 0
    if not filters and not search.strip() and linked_match.isascii() and linked_match.isdigit() and len(linked_match) <= 12:
        match_id = int(linked_match)
        if not df.match_id.eq(match_id).any():
            linked = data.query(MATCHES, f'SELECT {fields} FROM source WHERE match_id = ?', (match_id,))
            if not linked.empty:
                df = pd.concat([linked, df.iloc[:499]], ignore_index=True)
        matches = df.index[df.match_id.eq(match_id)]
        if len(matches):
            default_fixture = int(matches[0])
    if df.empty:
        st.info('No matches found.')
        return
    st.caption('Showing up to 500 matching fixtures, newest first. Use the competition, season or team filters to narrow the list.')
    fixture = st.selectbox('Fixture', range(len(df)), index=default_fixture,
                           format_func=lambda i: f'{df.iloc[i].date:%Y-%m-%d} · {df.iloc[i].home_team} vs {df.iloc[i].away_team}')
    record = df.iloc[fixture]
    match_id = int(record.match_id)
    st.subheader(f'{record.home_team} vs {record.away_team}')
    score = lambda home, away: f'{home}–{away}' if pd.notna(home) and pd.notna(away) else 'Unavailable'
    columns = st.columns(3)
    columns[0].metric('Recorded score', score(record.home_score, record.away_score))
    columns[1].metric('Half-time score', score(record.home_ht_score, record.away_ht_score))
    columns[2].markdown(f'**Venue**\n\n{record.venue if pd.notna(record.venue) else "Unavailable"}')
    method = evidence(MATCHES, 'Scores come from match metadata.', {'match_id':match_id})
    capture('Match overview', MATCHES, df.iloc[[fixture]], method, 'fixture-overview')
    mode = st.segmented_control('Match evidence', ['Timeline', 'Half & event distribution', 'Pitch & shots', 'Players', 'Teams'], default='Timeline')
    if mode in ('Players', 'Teams'):
        source, fields = ('features/player_match_features.parquet','player, team, minutes_played, passes, passes_completed, shots, goals, xg') if mode == 'Players' else ('features/team_match_features.parquet','team_id, Event_Passes, Event_Successful_Passes, Event_Shots, Event_Goals, Event_xG, Points')
        if available(source):
            frame = data.query(source, f'SELECT {fields} FROM source WHERE match_id = ?', (match_id,))
            if mode == 'Teams':
                frame.insert(0, 'Team', frame.team_id.map(labels(TEAMS,'team_id','team')))
            frame_table(frame, f'{mode} in the selected match')
            summary = evidence(source, 'Published match-level statistics.', {'match_id':match_id})
            capture(f'Match {mode.lower()}', source, frame, summary, 'match-performance')
        return
    if mode == 'Half & event distribution' and available(EVENTS):
        frame = data.query(EVENTS, 'SELECT period, team, type, count(*) AS Events FROM source WHERE match_id=? AND comp=? AND season=? GROUP BY ALL ORDER BY period, team, Events DESC', (match_id, record.comp, record.season))
        if not frame.empty:
            periods = frame.groupby(['period','team'], dropna=False, as_index=False).Events.sum()
            st.bar_chart(periods, x='period', y='Events', color='team', stack=False, alt='Recorded event counts by match period and team')
        frame_table(frame, 'Recorded actions by period, team and type')
        method = evidence(EVENTS, 'Counts recorded events by period, including any extra time or shootout periods as separate categories.', {'match_id':match_id})
        capture('Match event distribution', EVENTS, frame, method, 'match-distribution')
        return
    if mode == 'Pitch & shots':
        source = st.radio('Map', ('raw/shots.parquet', EVENTS), format_func=lambda s: 'Shot positions' if s.startswith('raw/') else 'Event positions', horizontal=True)
        if available(source):
            condition = ' AND type = ?' if source == EVENTS else ''
            params = (match_id, record.comp, record.season)
            if condition:
                action = st.selectbox('Action type', data.options(source,'type',dict(match_id=match_id,comp=record.comp,season=record.season)), index=None)
                if action is None:
                    st.info('Choose an action type to show the recorded locations.')
                    return
                params += (action,)
            frame = data.query(source, f'SELECT expanded_minute, team, player, x, y FROM source WHERE match_id=? AND comp=? AND season=? AND x IS NOT NULL AND y IS NOT NULL{condition} LIMIT 3000', params)
            if not frame.empty:
                pitch(frame)
            frame_table(frame, 'Events with both pitch coordinates')
            method = evidence(source, 'Recorded locations on the notebook’s 0–100 pitch scale. Up to 3,000 points with both coordinates. Missing locations are excluded.', {'match_id':match_id, **({'type':action} if condition else {})})
            capture('Match pitch map', source, frame, method, 'match-map')
        return
    if mode == 'Timeline' and available(EVENTS):
        number = st.number_input('Timeline page', 1, max(1,math.ceil(data.count(EVENTS,dict(match_id=match_id,comp=record.comp,season=record.season))/50)), 1, key=f'timeline.{match_id}')
        frame = data.query(EVENTS, 'SELECT period, expanded_minute, second, team, player, type, outcome FROM source WHERE match_id=? AND comp=? AND season=? ORDER BY expanded_minute NULLS LAST, second NULLS LAST, event_id, event_id_sub LIMIT 50 OFFSET ?', (match_id,record.comp,record.season,(number-1)*50))
        frame_table(frame, 'Recorded match event timeline')
        method = evidence(EVENTS, 'Events are ordered by recorded match clock and event keys. Sequence order alone does not establish possession.', {'match_id':match_id,'page':number})
        capture('Match timeline', EVENTS, frame, method, 'timeline')


def _team_season_scope(key, all_seasons=False):
    source = 'features/team_season_features.parquet'
    if not available(source):
        return None
    records = data.query(source, 'SELECT DISTINCT comp, season, team_id FROM source')
    records = records[~records.comp.isin(calendar_competitions()) &
                      records.season.map(lambda value: season_name(value) != str(value))]
    if records.empty:
        st.info('No team records with a split season are available.')
        return None
    competitions = labels(COMPETITIONS, 'comp', 'competition')
    names = labels(TEAMS, 'team_id', 'team')
    comps = sorted(records.comp.unique(), key=lambda code: competitions.get(code, code))
    columns = st.columns(3)
    competition = columns[0].selectbox('Competition', comps, index=comps.index('eng') if 'eng' in comps else 0,
        format_func=lambda code: competitions.get(code, code), key=f'{key}.comp')
    in_comp = records[records.comp.eq(competition)]
    seasons = sorted(in_comp.season.unique(), reverse=True)
    season = columns[1].selectbox('Season', [*seasons, None] if all_seasons else seasons,
        format_func=lambda value: season_name(value) if value is not None else 'All seasons', key=f'{key}.season')
    ids = (in_comp[in_comp.season.eq(season)] if season is not None else in_comp).team_id.unique().tolist()
    ids.sort(key=lambda i: names.get(i) or str(i))
    recent_default = next((i for i in ids if names.get(i) == 'Liverpool'), ids[0])
    team = columns[2].selectbox('Team', ids, index=ids.index(recent_default),
        format_func=lambda i: names.get(i) or str(i), key=f'{key}.team')
    return competition, season, int(team), names.get(team) or str(team)


def _insight_header(section):
    description, parent = INSIGHT_HEADERS[section]
    st.html(f'''<header class="tc-insight-header">
            <div><h1>{escape(SECTIONS[section])}</h1><p>{escape(description)}</p></div>
            <a href="{escape(parent)}" class="tc-insight-close" aria-label="Close" aria-keyshortcuts="Escape"
               title="Close (Esc or PlayStation Circle)">
              <span class="tc-circle" aria-hidden="true"></span><span>Close</span><small aria-hidden="true">Esc</small>
            </a>
        </header>''')


def _insight_identity(key, name, context, image=None, credit=None):
    with st.container(horizontal=True, vertical_alignment='center', gap='small', key=f'tc-identity-{key}'):
        if image:
            st.image(str(image), width=60, alt='')
        with st.container():
            st.subheader(name)
            st.caption(context)
            if credit:
                author = credit['author'] or 'Wikimedia Commons'
                license = f"[{credit['license']}]({credit['licenseUrl']})" if credit['licenseUrl'] else credit['license']
                st.caption(f"Photo by [{author}]({credit['url']}) · {license} · Resized")


def _insight_chart(figure, key, alt, **options):
    return st.plotly_chart(figure, theme=None, width='stretch', config=insight_charts.CONFIG, key=key, alt=alt, **options)


def what_if_analysis():
    if not all(available(source) for source in (EVENTS, MATCHES)):
        return
    with st.container(border=True, key='tc-panel-scenario-controls'):
        scope = _team_season_scope('scenario')
        controls = st.columns(2)
        progressive_change = controls[0].slider('Change in progressive passes (%)', -30, 30, 10, 1)
        losses_reduced = controls[1].slider('Reduce middle-third dispossessions (%)', 0, 50, 10, 1)
    if scope is None:
        return
    competition, season, team_id, team_name = scope
    with st.spinner('Preparing match evidence…'):
        matches = insights.scenario_matches(competition, season)
        model = insights.shot_model(matches)
    team = matches[matches.team_id.eq(team_id)]
    if team.empty:
        st.info('No matches with actions in both halves are available for this selection.')
        return
    output, outside = insights.project_scenario(team, progressive_change, losses_reduced, model)
    league = labels(COMPETITIONS, 'comp', 'competition').get(competition, competition)
    _insight_identity('scenario', team_name, f'{league} · {season_name(season)} · {len(team)} observed matches',
                      badge_catalog()['teams'].get(team_name))
    cards = st.columns(3)
    for column, row, label in zip(cards, (0, 2, 3), ('Progressive passes / match', 'Middle-third dispossessions / match', 'Estimated shots / match')):
        entry = output.iloc[row]
        value, delta = entry['Scenario per match'], entry['Change']
        column.metric(label, f'{value:.2f}' if pd.notna(value) else 'Unavailable',
                      f'{delta:+.2f} vs observed' if pd.notna(delta) else None,
                      delta_color='inverse' if row == 2 else 'normal', border=True)
    if outside:
        st.warning('The scenario moves at least one input outside the range seen during model fitting.')
    with st.container(border=True, key='tc-panel-scenario-chart'):
        st.subheader('Observed vs scenario')
        st.caption('Each indicator uses its own scale. The observed baseline includes matches with eligible events in both halves.')
        _insight_chart(insight_charts.scenario(output), 'scenario-plot',
                       'Observed and scenario values for passes, dispossessions and shots, on individual scales')
    if model is None:
        st.info('There are too few suitable team-match observations to estimate the change in shots for this scope.')
    else:
        with st.expander('Shot model evidence'):
            st.write(f"The model was fitted on {model['train']} team-match rows. The later {model['holdout']} rows "
                     f"from {model['cutoff']:%d %b %Y} had a mean absolute error of {model['mae']:.2f} shots. "
                     f"Using the training mean alone had an error of {model['baseline_mae']:.2f} shots.")
            st.write(f"Fitted associations are {model['effects'][0]:+.3f} shots per additional progressive pass "
                     f"and {model['effects'][1]:+.3f} shots per additional middle-third dispossession, "
                     'at the same pass volume and home/away status.')
    with st.expander('Scenario values'):
        frame_table(output.round(2), 'Scenario indicators against the observed team baseline')
    method = evidence(f'{EVENTS} · {MATCHES}',
        'Assumes the same total number of eligible passes, which also caps progressive passes. Changes in pass mix and recorded Dispossessed events in the middle third are direct scenario inputs. '
        'The shots estimate applies the league-season ridge regression’s change to the observed team mean. It is a model-based illustration of historical associations and does not establish causal effects.',
        {'competition': competition, 'season': season, 'team': team_name, 'progressive change (%)': progressive_change,
         'middle-third reduction (%)': losses_reduced})
    capture('What-If Analysis · ' + team_name, EVENTS, output.round(3), method, 'scenario')


def explainable_analytics():
    if not all(available(source) for source in (insights.CARDS, insights.PEERS, insights.CONSISTENCY, insights.CONTEXT)):
        return
    options = data.query(insights.CARDS, 'SELECT DISTINCT player_id, Player_Name FROM source ORDER BY Player_Name, player_id')
    if options.empty:
        st.info('No player cards are available.')
        return
    player_names = dict(options.itertuples(index=False, name=None))
    ids = list(player_names)
    linked_player = st.query_params.get('player_id', '')
    default_player = next((index for index, player_id in enumerate(ids) if str(player_id) == linked_player), None)
    controls = st.container(border=True, key='tc-panel-rating-controls').columns(2)
    selected_id = controls[0].selectbox('Player', ids, index=default_player,
        format_func=lambda i: f'{player_names[i]} · {i}', placeholder='Search for a player')
    if selected_id is None:
        return
    profiles = data.query(insights.CARDS, 'SELECT * FROM source WHERE player_id = ? ORDER BY season DESC, comp, team_id', (int(selected_id),))
    profiles = profiles[~profiles.comp.isin(calendar_competitions()) & profiles.season.map(lambda value: season_name(value) != str(value))]
    if profiles.empty:
        st.info('No rated or unrated cards with a split season were found for this player.')
        return
    competitions = labels(COMPETITIONS, 'comp', 'competition')
    entries = [f'{row.Team_Name} · {competitions.get(row.comp, row.comp)} · {season_name(row.season)}'
               for row in profiles.itertuples()]
    linked_scope = tuple(st.query_params.get(key, '') for key in ('team_id', 'competition', 'season'))
    initial = next((index for index, row in enumerate(profiles.itertuples())
                    if (str(row.team_id), row.comp, row.season) == linked_scope), 0)
    pick = controls[1].selectbox('Club, competition and season', range(len(entries)), index=initial,
                        format_func=entries.__getitem__, key=f'explain.profile.{selected_id}')
    card = profiles.iloc[pick]
    fields = (int(selected_id), int(card.team_id), card.comp, card.season)
    clause = 'WHERE player_id = ? AND team_id = ? AND comp = ? AND season = ?'
    peers = data.query(insights.PEERS, 'SELECT Attribute, Peer_Count FROM source WHERE comp = ? AND season = ? AND Position_Group = ?',
        (card.comp, card.season, card.Position_Group))
    explanation = insights.rating_breakdown(card, peers)
    portrait, credit = portrait_catalog().get(str(selected_id), (None, None))
    _insight_identity('rating', card.Player_Name, entries[pick], portrait, credit)
    main, coverage, position = st.columns(3)
    main.metric('Technical rating', f'{int(card.Technical_Rating)}/99' if pd.notna(card.Technical_Rating) else 'Unrated', border=True)
    coverage.metric('Rating evidence coverage', f'{card.Rating_Coverage:.0f}%' if pd.notna(card.Rating_Coverage) else 'Unavailable', border=True)
    position.metric('Position cohort', str(card.Position_Group).replace('_', ' '), border=True)
    for skill in ('Passing', 'Tackling'):
        observed = explanation[explanation.Skill.eq(skill)].iloc[0]
        if pd.notna(observed['Position percentile']):
            st.write(f"**{skill}** is at the {observed['Position percentile']:.1f}th percentile of the matching position cohort.")
    if pd.notna(card.Technical_Rating):
        raw = explanation['Rating points'].sum(min_count=1)
        st.caption(f'The available weighted skills add to {raw:.2f} points before rounding.')
    with st.container(border=True, key='tc-panel-rating-chart'):
        st.subheader('What contributes to the score')
        if explanation[['Rating points', 'Position percentile']].notna().any().any():
            _insight_chart(insight_charts.rating(explanation), 'rating-plot', 'Rating points and position percentile for each skill')
        with st.expander('Skill weights and peer counts'):
            frame_table(explanation.round(2), 'Player technical rating breakdown by skill')
    method = evidence(f'{insights.CARDS} · {insights.PEERS}',
        'Notebook 06 weights attribute ratings by position, then divides by the sum of available weights and rounds. '
        'It publishes a rating only when coverage reaches 60%. The five-skill score has a maximum of 99. Percentiles describe players in the same position, competition and season.',
        {'player': card.Player_Name, 'profile': entries[pick]})
    consistency = data.query(insights.CONSISTENCY, f'''SELECT replace(Attribute, '_', ' ') AS Skill,
        Qualifying_Matches AS Matches, round(Consistency_Score,2) AS "Consistency score",
        Consistency_Level AS Level, Reliability_Profile AS Evidence FROM source {clause} ORDER BY Attribute''', fields)
    context = data.query(insights.CONTEXT, f'''SELECT replace(Attribute, '_', ' ') AS Skill,
        Attempts, round(Context_Value_Rate,2) AS "Against strong (%)", round(Personal_Baseline,2) AS "Other matches (%)",
        round(Context_Peer_Mean,2) AS "Peer mean (%)", round(Context_Value_Rate - Personal_Baseline,2) AS "Personal gap (pp)",
        Contextual_Status AS Evidence FROM source {clause}
        AND Context_Type = 'Opponent_Strength' AND Context_Value = 'Strong' ORDER BY Attribute''', fields)
    with st.container(border=True, key='tc-panel-rating-evidence'):
        opponents, form = st.tabs(['Strong opponents', 'Consistency'])
        with opponents:
            st.subheader('Performance against strong opponents')
            if not context.empty:
                _insight_chart(insight_charts.opponent_context(context), 'opponent-plot',
                               'Player performance versus strong opponents, other matches and position peers')
            frame_table(context, 'Player performance against strong opponents compared to baselines')
            evidence(insights.CONTEXT, 'Strong opponents had at least five prior matches and at least 2 points per match in the season’s pre-match history. The table preserves attempt counts and the notebook evidence status.')
        with form:
            st.subheader('Consistency by skill')
            frame_table(consistency, 'Player consistency by attribute with matches and evidence')
            evidence(insights.CONSISTENCY, 'Consistency describes match-to-match variation in qualifying matches for each rated skill. It is separate from the weighted technical score.')
    capture(f'Explainable rating · {card.Player_Name}', insights.CARDS, explanation.round(3), method, 'explain')


def historical_match_intelligence():
    if not all(available(source) for source in (EVENTS, MATCHES, insights.TEAM_STATS)):
        return
    with st.container(border=True, key='tc-panel-history-controls'):
        scope = _team_season_scope('history', all_seasons=True)
        controls = st.columns(3)
        strength = controls[0].selectbox('Opponent strength', ('Any','Strong','Moderate','Weak'))
        recovery = controls[1].selectbox('Regulation outcome', ('Any','Drew or won after trailing','Won after trailing','Lost after trailing'))
        possession = controls[2].selectbox('Require below 50%', ('No filter','Recorded possession','Share of completed passes'))
        trailing = st.toggle('Trailed during regulation', value=True)
    if scope is None:
        return
    competition, season, team_id, team_name = scope
    with st.spinner('Searching recorded matches…'):
        history = insights.historical_matches(competition, season, team_id)
    filtered = history
    if trailing or recovery != 'Any':
        filtered = filtered[filtered.trailed]
    if strength != 'Any':
        filtered = filtered[filtered.opponent_strength.eq(strength)]
    if recovery == 'Drew or won after trailing':
        filtered = filtered[filtered.goals_for.ge(filtered.goals_against)]
    elif recovery == 'Won after trailing':
        filtered = filtered[filtered.goals_for.gt(filtered.goals_against)]
    elif recovery == 'Lost after trailing':
        filtered = filtered[filtered.goals_for.lt(filtered.goals_against)]
    if possession != 'No filter':
        field = 'possession_pct' if possession == 'Recorded possession' else 'completed_pass_share'
        filtered = filtered[filtered[field].lt(50)]
    league = labels(COMPETITIONS, 'comp', 'competition').get(competition, competition)
    _insight_identity('history', team_name, f'{league} · {season_name(season) if season else "All seasons"}',
                      badge_catalog()['teams'].get(team_name))
    summary = st.columns(3)
    summary[0].metric('Matching fixtures', f'{len(filtered):,}', border=True)
    summary[1].metric('Wins after trailing', f'{(filtered.trailed & filtered.goals_for.gt(filtered.goals_against)).sum():,}', border=True)
    summary[2].metric('Draws after trailing', f'{(filtered.trailed & filtered.goals_for.eq(filtered.goals_against)).sum():,}', border=True)
    st.caption(f"Recorded possession is usable in {history.possession_pct.count()} of {len(history)} fixtures in this scope. "
               f"Completed-pass share is available in {history.completed_pass_share.count()}. Completed-pass share is a separate measure of passing volume.")
    results = filtered[['match_id','played','team','opponent','competition','season','half_for','half_against','goals_for','goals_against',
        'first_trailing_clock','opponent_strength','opponent_ppm','opponent_sample','possession_pct','completed_pass_share']].copy()
    results['season'] = results.season.map(season_name)
    results.columns = ['Match ID','Date','Team','Opponent','Competition','Season','HT for','HT against','90m for','90m against',
        'First observed trailing minute (expanded)','Opponent strength','Opponent prior PPG','Opponent prior matches',
        'Recorded possession (%)','Completed-pass share (%)']
    results = results.round({'Opponent prior PPG': 2, 'Recorded possession (%)': 2, 'Completed-pass share (%)': 2})
    if not results.empty:
        match_labels = dict(zip(results['Match ID'], results['Date'].dt.strftime('%d %b %Y') + ' · ' + results['Opponent']))
        focus = None
        if (results['90m for'].notna() & results['90m against'].notna()).any():
            with st.container(border=True, key='tc-panel-history-chart'):
                st.subheader('Results at 90 minutes')
                st.caption('Select a match on the chart to set the fixture below.')
                selection = _insight_chart(insight_charts.history_timeline(results), 'history-plot',
                    'Goal difference at 90 minutes for matching fixtures, over time', on_select='rerun', selection_mode='points')
                points = selection.selection.points
                if points and points[-1].get('customdata'):
                    match_id = int(points[-1]['customdata'][0])
                    if match_id in match_labels:
                        focus = match_id
        ids = list(match_labels)
        match_id = st.selectbox('Inspect a matching fixture', ids, index=ids.index(focus) if focus in ids else 0, format_func=match_labels.get)
        st.markdown(f'[Open match evidence](?page=analyst&section=matches&match_id={int(match_id)})')
    with st.expander('Historical match evidence', expanded=results.empty):
        frame_table(results, 'Historical match evidence')
    method = evidence(f'{MATCHES} · {EVENTS} · {insights.TEAM_STATS}',
        'A deficit is observed in eligible score-context events or at half-time. Event minutes use the recorded expanded clock. '
        'Outcome uses the 90-minute score. Strong means at least 2 pre-match points per game across at least five prior matches. '
        'Possession is used only if both sides report values from 0 to 100 that sum to 100% within one percentage point.',
        {'team': team_name, 'competition': competition, 'season': season or 'All', 'trailed': trailing,
         'opponent': strength, 'outcome': recovery, 'below 50%': possession})
    capture('Historical match evidence · ' + team_name, MATCHES, results, method, 'history')


def tactics():
    mode = st.segmented_control('Tactical evidence', ['Validated patterns', 'Validated failure rules', 'Team transitions', 'Notebook outputs'], default='Validated patterns')
    notes = 'Holdout metrics describe the observed difference from the notebook baseline. Event windows are based on recorded action order.'
    if mode == 'Notebook outputs':
        family('Tactical notebook output', family_files('tactical_sequences/', 'failure_patterns/', 'analytics/'), {}, 'tactical-family')
    elif mode == 'Team transitions':
        explorer(TRANSITIONS, 'Team action transitions', 'Frequency of recorded previous-to-next actions in the tactical mart.', ('comp','season','team_id','Previous_Action','Next_Action'), 'transition', 'Transition_Count')
    else:
        source, label, metric = ('tactical_sequences/validated_patterns.parquet','Pattern_Label','Test_Shot_Lift') if mode == 'Validated patterns' else ('failure_patterns/validated_failure_rules.parquet','Rule','Test_Confidence')
        if not available(source):
            return
        records = data.query(source, 'SELECT * FROM source')
        selected = st.multiselect('Compare results', records[label].tolist(), default=records[label].tolist()[:3])
        frame = records[records[label].isin(selected)]
        if not frame.empty:
            st.altair_chart(alt.Chart(frame).mark_bar(color='#bafd43').encode(y=alt.Y(f'{label}:N', sort='-x'), x=f'{metric}:Q', tooltip=[label,metric]), width='stretch')
        frame_table(frame, mode)
        summary = evidence(source, notes + (' Test confidence is the failure fraction among holdout rule attempts.' if label=='Rule' else ' Test shot lift is the next-shot rate divided by the holdout baseline rate.'), { 'findings': '; '.join(selected) })
        capture(mode, source, frame, summary, 'tactical-selected')


def expected_threat():
    mode = st.segmented_control('xT evidence', ['Pitch grid', 'Player rankings', 'Pass, shot & validation tables'], default='Pitch grid')
    st.caption('Expected Threat uses eligible passes and shots. The 16×12 grid estimates scoring threat by zone. The model does not include reliable carries or tracking. Pass-event xT values are unavailable as a persisted table.')
    if mode == 'Pitch grid':
        source = 'expected_threat/xt_grid.parquet'
        if available(source):
            frame = data.query(source, 'SELECT Grid_X, Grid_Y, Center_X, Center_Y, xT, Train_Actions, Train_Shots, Train_Completed_Passes, Shot_Probability FROM source ORDER BY Grid_Y, Grid_X')
            chart = alt.Chart(frame).mark_rect().encode(x=alt.X('Grid_X:O', title='Length zone', axis=None),
                y=alt.Y('Grid_Y:O', title='Width zone', axis=None, sort='descending'),
                color=alt.Color('xT:Q', scale=alt.Scale(scheme='yellowgreenblue')), tooltip=list(frame.columns))
            st.altair_chart(chart.properties(height=360, title='Expected Threat by pitch zone'), width='stretch')
            summary = evidence(source, 'Published zone estimates from the training split. Select cells in the data table to inspect underlying shot and completed-pass coverage.')
            with st.expander('Zone values'):
                frame_table(frame, 'Expected Threat zone grid')
            capture('Expected Threat zone grid', source, frame, summary, 'xt-grid')
    elif mode == 'Player rankings':
        explorer('expected_threat/player_xt_rankings.parquet', 'Player xT rankings', 'Persisted position rank and eligibility by competition, season and split. Positive xT per 90 uses recorded minutes as the denominator.', ('comp','season','Position_Group','Split','Ranking_Eligible','player_id'), 'xt-rank', 'Positive_xT_Per90')
    else:
        family('Expected Threat', family_files('expected_threat/'), {}, 'xt-family')


def recommendations():
    st.caption('These are descriptive development recommendations. Evidence includes peer and personal gaps, context, rule support, and xT where available.')
    family('Recommendation Center', {
        'Training plans':'recommendations/training_plans.parquet',
        'Coverage':'recommendations/recommendation_coverage.parquet',
        **family_files('recommendations/'),
    }, {'Training plans':'Published descriptive priorities. Use peer gap, context attempts and holdout rule attempts to interpret each recommendation.'}, 'recommendations')


def olap():
    mode = st.segmented_control('Explore', ['Published passing cube', 'Player seasons', 'Team seasons', 'Notebook findings'], default='Published passing cube')
    if mode == 'Notebook findings':
        family('Notebook findings', {'Business questions':FINDINGS, **family_files('analytics/')}, {}, 'findings')
        return
    if mode == 'Published passing cube':
        source = ROLLUP
        measures = 'sum(Total_Actions) AS Actions, sum(Total_Passes) AS Passes, sum(Successful_Passes) AS Completed_Passes'
        dimensions = ('comp','season','Pitch_Zone')
        base = 'Aggregation_Level = 0'
    else:
        source = 'features/player_season_features.parquet' if mode == 'Player seasons' else 'features/team_season_features.parquet'
        measures = 'sum(Event_Total_Actions) AS Actions, sum(Event_Passes) AS Passes, sum(Event_Successful_Passes) AS Completed_Passes'
        dimensions = ('comp','season','team_id', 'player_id') if mode == 'Player seasons' else ('comp','season','team_id')
        base = 'TRUE'
    if not available(source):
        return
    filters = filters_for(source, dimensions, 'cube')
    grouped = st.multiselect('Group by · add dimensions to drill down or remove them to roll up', dimensions,
                              default=['comp'], format_func=lambda c:NAMES[c][0], key=f'cube.{mode}')
    if grouped and grouped[0] == 'season' and 'comp' not in grouped and not filters.get('comp'):
        st.caption('The same raw season code can refer to a split-season league and a calendar-year tournament. Add Competition to distinguish them.')
    term, params = season_scope(source, filters)
    term += (' AND ' if term else ' WHERE ') + base
    select = ', '.join(data.identifier(c) for c in grouped)
    group = ' GROUP BY ' + select if select else ''
    leading = select + ', ' if select else ''
    minimum = st.number_input('Minimum aggregated pass attempts', min_value=0, step=100)
    sql = f'''WITH grouped AS (SELECT {leading}{measures} FROM source{term}{group})
      SELECT *, round(100.0 * Completed_Passes / nullif(Passes,0), 2) AS Passing_Accuracy_Pct FROM grouped
      WHERE Passes >= ? ORDER BY Passes DESC NULLS LAST'''
    number = st.number_input('Result page', min_value=1, max_value=1_000, key=f'cube.page.{mode}.{len(grouped)}')
    frame = data.query(source, sql + ' LIMIT 50 OFFSET ?', (*params, minimum, (number - 1) * 50))
    for identifier, ref, key, name in [('comp', COMPETITIONS, 'comp','competition'),('player_id',PLAYERS,'player_id','player'),('team_id',TEAMS,'team_id','team')]:
        if identifier in frame:
            frame[NAMES[identifier][0]] = frame[identifier].map(labels(ref,key,name))
    frame_table(frame, 'Dynamic OLAP passing aggregates')
    if grouped and len(frame):
        chart_rows = frame.head(20).copy()
        chart_rows['Group'] = chart_rows[grouped].astype(str).agg(' · '.join, axis=1)
        st.altair_chart(alt.Chart(chart_rows).mark_bar().encode(y=alt.Y('Group:N', sort='-x'), x='Passes:Q', tooltip=['Group','Passes','Passing_Accuracy_Pct']), width='stretch')
    method = evidence(source, 'Passing accuracy is 100 × summed completions ÷ summed attempts. The published cube uses only its lowest-level rows before grouping, so stored subtotals are excluded. Player and team marts use their respective grains.', {**filters,'grouped by':grouped,'minimum attempts':minimum, 'page':number})
    capture('OLAP passing analysis', source, frame, method, 'olap-results', filters)


def data_explorer():
    book = data.inventory()
    if not book:
        st.info('No readable local Parquet tables were found.')
        return
    mode = st.segmented_control('Data catalog', ['Datasets', 'Quality marts', 'Metric dictionary'], default='Datasets')
    if mode == 'Quality marts':
        family('Data quality', family_files('marts/data_quality/'), {}, 'quality')
        return
    if mode == 'Metric dictionary':
        frame_table(pd.DataFrame([
            ['Passing accuracy','100 × completions ÷ attempts','Cube calculation uses summed counts within the applied scope.'],
            ['xG','Recorded expected-goal values on eligible shots','Missing xG is reported in the quality mart.'],
            ['xT','Zone value from the pass-and-shot transition model','No tracking or carry model.'],
            ['Percentile','Published relative rank by position cohort','Only comparable as relative standing across different cohorts.'],
            ['Rule confidence','Holdout failures ÷ matched attempts','Association in the holdout data.'],
        ],columns=['Metric','Definition','Interpretation']), 'Metric dictionary')
        dictionary = data.data_dir() / 'raw' / 'DATA_DICTIONARY.md'
        if dictionary.is_file():
            st.download_button('Download project data dictionary', dictionary.read_bytes(), file_name=dictionary.name)
        return
    st.metric('Readable local datasets', len(book))
    source = st.selectbox('Browse dataset paths', list(book), index=list(book).index(MATCHES) if MATCHES in book else 0)
    parts, rows, schema, physical = book[source]
    st.caption(f'{rows:,} rows · {len(parts):,} readable Parquet parts out of {physical:,}')
    dictionary = data.data_dir() / 'raw' / 'DATA_DICTIONARY.md'
    section = 'events' if source.startswith(('raw/events_', 'features/events_features.')) else Path(source).stem
    descriptions = {}
    if (source.startswith('raw/') or source == EVENTS) and dictionary.is_file():
        entry = dictionary.read_text(encoding='utf-8').split(f'\n## {section}\n', 1)
        if len(entry) == 2:
            for line in entry[1].split('\n## ', 1)[0].splitlines():
                fields = [field.strip() for field in line.strip('|').split('|')]
                if line.startswith('| ') and len(fields) == 4:
                    descriptions[fields[0]] = fields[3]
    frame_table(pd.DataFrame([(name, dtype, descriptions.get(name)) for name, dtype in schema.items()],
        columns=['Column','Observed Arrow type','Project dictionary description']), 'Dataset schema')
    mode = st.segmented_control('Inspect', ['Preview', 'Column completeness & distribution', 'Duplicate groups'], default='Preview')
    if mode == 'Preview':
        explorer(source, 'Dataset preview', 'Bounded read-only preview. Column descriptions for raw tables are provided by the project data dictionary.', key='catalog-preview')
        return
    chosen = st.selectbox('Profile column', list(schema))
    field = data.identifier(chosen)
    if mode == 'Column completeness & distribution':
        if not st.toggle('Run bounded column profile'):
            return
        frame = data.query(source, f'SELECT cast({field} AS VARCHAR) AS Value, count(*) AS Occurrences FROM (SELECT {field} FROM source LIMIT 10000) GROUP BY ALL ORDER BY Occurrences DESC LIMIT 20')
        nulls = data.query(source, f'SELECT count(*) AS Examined, count(*) - count({field}) AS Missing FROM (SELECT {field} FROM source LIMIT 10000)')
        frame_table(nulls, 'Missing values in the inspected slice')
        frame_table(frame, 'Most frequent values within up to 10,000 rows')
        evidence(source, 'Profile uses the first 10,000 stored rows at most. Frequencies are descriptive of that slice.', {'column':chosen})
    else:
        keys = st.multiselect('Business key columns', list(schema), default=[chosen])
        if keys and st.button('Check duplicate key groups'):
            fields = ', '.join(data.identifier(name) for name in keys)
            frame = data.query(source, f'SELECT {fields}, count(*) AS Occurrences FROM (SELECT {fields} FROM source LIMIT 10000) GROUP BY ALL HAVING count(*) > 1 ORDER BY Occurrences DESC LIMIT 25')
            frame_table(frame, 'Repeated selected key groups in the inspected slice')
            evidence(source, 'Repeated values are candidates for review only. A wider composite key may distinguish these rows. At most 10,000 stored rows are inspected.', {'key columns':keys})


def workspace():
    entries = local.items()
    mode = st.segmented_control('My Workspace', ['Saved findings', 'Watchlists & favorites', 'Filters & history', 'Projects & dashboards'], default='Saved findings')
    if mode == 'Watchlists & favorites':
        kind = st.selectbox('List', ['Player watchlist', 'Team watchlist', 'Scouting shortlist', 'Favorite'])
        if kind != 'Favorite':
            source, key, col = (TEAMS,'team_id','team') if kind == 'Team watchlist' else (PLAYERS,'player_id','player')
            names = labels(source,key,col)
            pick = st.selectbox('Add to list', sorted(names, key=lambda i:str(names[i]).casefold()), index=None, format_func=lambda i:f'{names[i]} · {i}')
            if pick is not None and st.button('Save watchlist entry'):
                local.save(kind, names[pick], {'id':pick, 'source':source})
                st.rerun()
        else:
            area = st.selectbox('Favorite a workspace section', list(SECTIONS), format_func=SECTIONS.get)
            if st.button('Save favorite'):
                local.save('Favorite', SECTIONS[area], {'section':area})
                st.rerun()
        for entry in entries:
            if entry['kind'] != kind:
                continue
            if kind == 'Favorite':
                st.markdown(f"[{SECTIONS[entry['payload']['section']]}](?page=analyst&section={entry['payload']['section']})")
            else:
                st.write(entry['title'], f"· ID {entry['payload']['id']}")
        return
    if mode == 'Filters & history':
        saved = [row for row in entries if row['kind'] == 'Saved filter']
        for row in saved:
            info = row['payload']
            st.text(f"{row['title']} · {info['filters']}")
            if st.button('Open saved filters', key=f"open.{row['id']}"):
                st.session_state['restored_filters'] = {info['source']: info['filters']}
                st.session_state['filter_revision'] = st.session_state.get('filter_revision', 0) + 1
                st.session_state['requested_analyst_area'] = info['section']
                st.rerun()
        history = pd.DataFrame([(r['saved'],r['title']) for r in entries if r['kind']=='History'], columns=['Visited (UTC)','Section'])
        frame_table(history, 'Local analysis history')
        return
    findings = {e['id']:e for e in entries if e['kind'] in ('Analysis','Comparison')}
    if mode == 'Projects & dashboards':
        with st.form('assemble-local-project'):
            kind = st.selectbox('Create a', ['Project','Dashboard'])
            title = st.text_input('Name')
            notes = st.text_area('Notes')
            included = st.multiselect('Saved findings to include', list(findings), format_func=lambda i:findings[i]['title'])
            if st.form_submit_button('Create'):
                if not title.strip():
                    st.warning('Enter a name.')
                else:
                    local.save(kind, title.strip(), {'notes':notes,'findings':included})
                    st.rerun()
        for entry in entries:
            if entry['kind'] not in ('Project','Dashboard'):
                continue
            with st.expander(f"{entry['kind']} · {entry['title']}"):
                st.text(entry['payload']['notes'])
                for i in entry['payload']['findings']:
                    if i in findings:
                        section = findings[i]['payload']
                        st.markdown('**' + section['title'] + '**')
                        st.caption(section['source'] + ' · ' + section['method'])
                        frame = local.unpack(section)
                        if entry['kind'] == 'Dashboard':
                            measures = list(frame.select_dtypes('number').columns)
                            if measures and len(frame):
                                field = st.selectbox('Dashboard measure', measures, key=f"board.{entry['id']}.{i}")
                                st.bar_chart(frame[[field]].head(20), alt=f'First 20 values of {field}')
                        frame_table(frame, section['title'])
        return
    if not findings:
        st.info('Save a result table from an analytical section to start a collection.')
    for entry in findings.values():
        with st.expander(f"{entry['kind']} · {entry['title']} · {entry['saved']}"):
            section = entry['payload']
            st.caption(section['source'] + ' · ' + section['method'])
            frame_table(local.unpack(section), section['title'])
    st.markdown('[Open Report Builder](?page=analyst&section=reports)')


def reports():
    entries = {e['id']:e for e in local.items() if e['kind'] in ('Analysis','Comparison')}
    picked = st.multiselect('Saved analyses and comparisons', list(entries), format_func=lambda i:f"{entries[i]['title']} · {entries[i]['saved']}")
    sections = [entries[i]['payload'] for i in picked]
    if FINDINGS in data.inventory():
        findings = data.query(FINDINGS, 'SELECT * FROM source ORDER BY Question')
        questions = st.multiselect('Notebook findings', list(findings.index), format_func=lambda i:str(findings.at[i,'Question']))
        if questions:
            sections.append({'title':'Notebook business questions', 'source':FINDINGS, 'method':'Selected persisted findings from Notebook 05.',
                             'table':findings.loc[questions].to_json(orient='split')})
    title = st.text_input('Report title', 'TactiCore analysis')
    notes = st.text_area('Analyst observations')
    include_charts = st.checkbox('Include charts for compatible tables', True)
    if not sections:
        st.info('Select at least one finding to generate exports.')
        return
    if st.button('Generate report'):
        st.session_state['generated_analyst_report'] = (
            local.pdf_bytes(title, notes, sections, include_charts), local.excel_bytes(sections), sections,
        )
    if 'generated_analyst_report' in st.session_state:
        pdf, excel, exported = st.session_state['generated_analyst_report']
        st.caption(f'Generated report · {len(exported)} finding tables. Generate again after changing the selections or notes.')
        columns = st.columns(2)
        columns[0].download_button('Download PDF', pdf, 'tacticore-report.pdf', 'application/pdf')
        columns[1].download_button('Download Excel', excel, 'tacticore-report.xlsx', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        for i, section in enumerate(exported, 1):
            st.download_button('CSV · ' + section['title'], local.csv_bytes(local.unpack(section)), f'tacticore-finding-{i}.csv', 'text/csv', key=f'report.csv.{i}')


def coursework_overview():
    from coursework_overview import render as render_coursework

    render_coursework()


def render():
    """Mount the shared navigation before loading the selected analytical view."""
    style = Path(__file__).with_name('analyst.css').read_text(encoding='utf-8')
    st.html(f'<style>{navigation.CSS}{style}.tc-analyst-shell{{--tc-art:url("{navigation.ART}")}}</style>')
    section = st.query_params.get('section', 'players')
    requested = st.session_state.pop('requested_analyst_area', None)
    if requested in SECTIONS:
        section = requested
    if section not in SECTIONS:
        section = 'players'
    if st.query_params.get('section') != section:
        st.query_params['section'] = section
    _SHELL(key='tacticore-analyst-shell', data={'section': section, 'sections': list(SECTIONS.items())})
    if st.session_state.get('active_analyst_area') != section:
        local.save('History', SECTIONS[section], {'section':section})
        st.session_state['active_analyst_area'] = section
    if section in INSIGHT_HEADERS:
        _insight_header(section)
    else:
        st.title(SECTIONS[section])
    views = {'coursework': coursework_overview,
             'players':player_views, 'comparison':compare_players, 'explain':explainable_analytics,
             'teams':team_views, 'matches':match_center, 'history':historical_match_intelligence,
             'tactics':tactics, 'whatif':what_if_analysis, 'xt':expected_threat, 'scouting':lambda:player_views(True), 'recommendations':recommendations,
             'olap':olap, 'data':data_explorer, 'workspace':workspace, 'reports':reports}
    try:
        views[section]()
        card = st.session_state.pop('analyst_profile_card', None)
        if card:
            kind, name, row = card
            comp = row.get('comp')
            competition = labels(COMPETITIONS, 'comp', 'competition').get(comp, comp) if pd.notna(comp) else None
            season = row.get('season')
            if pd.notna(season):
                season = str(season) if comp in calendar_competitions() else season_name(season)
            cards.show_card(kind, name, row, competition, season)
    except (duckdb.Error, KeyError) as error:
        st.error('The selected view could not read its expected fields from the local dataset.')
        with st.expander('Technical details'):
            st.code(str(error))
