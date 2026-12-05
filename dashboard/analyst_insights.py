"""Evidence and models for the Analyst scenario and historical tools."""

import math

import numpy as np
import pandas as pd

import analyst_data as data


EVENTS = 'features/events_features.parquet'
MATCHES = 'raw/matches.parquet'
TEAM_STATS = 'raw/team_match_stats.parquet'
CARDS = 'benchmarking/player_cards.parquet'
CONSISTENCY = 'benchmarking/consistency_intelligence.parquet'
CONTEXT = 'benchmarking/context_intelligence.parquet'
PEERS = 'benchmarking/attribute_benchmarks.parquet'

# Attribute order and position weights are from Notebook 06.
ATTRIBUTES = {'Passing': 'Passing_Accuracy', 'Shooting': 'Shot_Conversion_Rate',
              'Tackling': 'Tackle_Success_Rate', 'Aerial': 'Aerial_Success_Rate',
              'Dribbling': 'Dribbling_Success_Rate'}
POSITION_WEIGHTS = {
    'Centre_Back': (25, 0, 40, 30, 5), 'Full_Back': (30, 5, 30, 15, 20),
    'Defensive_Midfielder': (35, 5, 35, 15, 10), 'Central_Midfielder': (40, 15, 15, 10, 20),
    'Attacking_Midfielder': (30, 30, 5, 5, 30), 'Wide_Midfielder': (25, 25, 5, 5, 40),
    'Forward': (15, 45, 0, 15, 25),
}


def rating_breakdown(card, peers):
    weights = POSITION_WEIGHTS.get(card['Position_Group'], (0,) * len(ATTRIBUTES))
    coverage = card['Rating_Coverage']
    scored = pd.notna(card['Technical_Rating']) and pd.notna(coverage) and coverage > 0
    peer_counts = dict(zip(peers['Attribute'], peers['Peer_Count']))
    return pd.DataFrame([
        {'Skill': skill, 'Position percentile': card[f'{skill}_Percentile'], 'Peers': peer_counts.get(attribute),
         'Attribute rating': rating, 'Position weight (%)': weight if card['Position_Group'] in POSITION_WEIGHTS else None,
         'Rating points': float(rating) * weight / coverage if scored and pd.notna(rating) else None}
        for (skill, attribute), weight in zip(ATTRIBUTES.items(), weights)
        for rating in [card[f'{skill}_Rating']]
    ])


def scenario_matches(competition, season):
    return data.query_sources((('events', EVENTS), ('matches', MATCHES)), '''
        WITH summaries AS (
            SELECT match_id, team_id,
                count(*) FILTER (WHERE Eligible_Pass) AS passes,
                count(*) FILTER (WHERE Eligible_Pass AND Progressive_Pass) AS progressive,
                count(*) FILTER (WHERE Is_Dispossessed AND Pitch_Third = 'Middle') AS dispossessions,
                count(*) FILTER (WHERE Eligible_Shot) AS shots,
                count(*) FILTER (WHERE Eligible_Spatial) AS located_actions,
                count(DISTINCT period) AS halves
            FROM events WHERE comp = ? AND season = ? AND period IN ('FirstHalf', 'SecondHalf') AND Eligible_Team
            GROUP BY match_id, team_id
        )
        SELECT s.match_id, s.team_id, m.date::DATE AS played, s.passes, s.progressive, s.dispossessions, s.shots,
               (s.team_id = m.home_team_id)::INT AS home
        FROM summaries s JOIN matches m USING (match_id)
        WHERE s.halves = 2 AND s.passes > 0 AND s.located_actions > 0
          AND m.date IS NOT NULL AND s.team_id IN (m.home_team_id, m.away_team_id)
        ORDER BY played, s.match_id, s.team_id
        ''', (competition, season))


def shot_model(matches):
    """Train on earlier dates, and report error on later dates from the same league season."""
    dates = matches['played'].drop_duplicates().to_list()
    if len(dates) < 10 or len(matches) < 60:
        return None
    cutoff = dates[int(len(dates) * .8)]
    fields = ['progressive', 'dispossessions', 'passes', 'home']
    train = matches[matches['played'] < cutoff]
    test = matches[matches['played'] >= cutoff]
    if len(train) < 40 or len(test) < 10:
        return None
    x = train[fields].to_numpy(float)
    y = train['shots'].to_numpy(float)
    mean, scale = x.mean(axis=0), x.std(axis=0)
    if (scale[:2] == 0).any():
        return None
    scale[scale == 0] = 1
    centered = (x - mean) / scale
    # Ridge penalty of 1 on standardized predictors. The intercept is the training mean.
    beta = np.linalg.solve(centered.T @ centered + np.eye(len(fields)), centered.T @ (y - y.mean()))
    prediction = np.maximum(0, y.mean() + ((test[fields].to_numpy(float) - mean) / scale) @ beta)
    realized = test['shots'].to_numpy(float)
    return {'effects': beta[:2] / scale[:2], 'mae': float(np.mean(np.abs(realized - prediction))),
            'baseline_mae': float(np.mean(np.abs(realized - y.mean()))), 'train': len(train), 'holdout': len(test),
            'cutoff': cutoff, 'range': tuple(zip(x[:, :2].min(axis=0), x[:, :2].max(axis=0)))}


def project_scenario(team, progressive_change, loss_reduction, model):
    baseline = team[['passes', 'progressive', 'dispossessions', 'shots']].mean()
    progressive = min(baseline['passes'], baseline['progressive'] * (1 + progressive_change / 100))
    losses = baseline['dispossessions'] * (1 - loss_reduction / 100)
    shots = None
    outside = False
    if model is not None:
        delta = (progressive - baseline['progressive'], losses - baseline['dispossessions'])
        shots = max(0, float(baseline['shots'] + np.dot(delta, model['effects'])))
        outside = any(not low <= value <= high for value, (low, high) in zip((progressive, losses), model['range']))
    rows = [('Progressive passes', baseline['progressive'], progressive),
            ('Progressive share (%)', 100 * baseline['progressive'] / baseline['passes'], 100 * progressive / baseline['passes']),
            ('Middle-third dispossessions', baseline['dispossessions'], losses), ('Shots', baseline['shots'], shots)]
    return pd.DataFrame([(name, observed, scenario, scenario - observed if scenario is not None else None)
                         for name, observed, scenario in rows],
                        columns=['Indicator', 'Observed per match', 'Scenario per match', 'Change']), outside


def historical_matches(competition, season, team_id):
    return data.query_sources((('events', EVENTS), ('matches', MATCHES), ('stats', TEAM_STATS)), '''
        WITH selected AS (
            SELECT match_id, date::DATE AS played, competition, season,
                   home_team_id = $team AS home,
                   CASE WHEN home THEN home_team ELSE away_team END AS team,
                   CASE WHEN home THEN away_team ELSE home_team END AS opponent,
                   CASE WHEN home THEN away_team_id ELSE home_team_id END AS opponent_id,
                   CASE WHEN home THEN home_score_90 ELSE away_score_90 END AS goals_for,
                   CASE WHEN home THEN away_score_90 ELSE home_score_90 END AS goals_against,
                   CASE WHEN home THEN home_ht_score ELSE away_ht_score END AS half_for,
                   CASE WHEN home THEN away_ht_score ELSE home_ht_score END AS half_against
            FROM matches WHERE comp = $comp AND ($season IS NULL OR season = $season)
              AND $team IN (home_team_id, away_team_id)
        ), event_evidence AS (
            SELECT e.match_id, count(*) FILTER (WHERE Eligible_Score_Context) AS score_events,
                bool_or(CASE WHEN s.home THEN Home_Score_Before < Away_Score_Before
                             ELSE Away_Score_Before < Home_Score_Before END)
                    FILTER (WHERE Eligible_Score_Context) AS trailed_in_events,
                min(expanded_minute) FILTER (WHERE Eligible_Score_Context AND
                    CASE WHEN s.home THEN Home_Score_Before < Away_Score_Before
                         ELSE Away_Score_Before < Home_Score_Before END) AS first_trailing_clock,
                CASE WHEN count(DISTINCT Opponent_Strength) FILTER (WHERE e.team_id = $team) = 1
                     THEN max(Opponent_Strength) FILTER (WHERE e.team_id = $team) END AS opponent_strength,
                max(Opponent_Points_Per_Match) FILTER (WHERE e.team_id = $team) AS opponent_ppm,
                max(Opponent_Previous_Matches) FILTER (WHERE e.team_id = $team) AS opponent_sample,
                sum(Pass_Success) FILTER (WHERE Eligible_Pass AND e.team_id = $team) AS team_completed,
                sum(Pass_Success) FILTER (WHERE Eligible_Pass AND e.team_id = s.opponent_id) AS opponent_completed
            FROM events e JOIN selected s ON e.match_id = s.match_id
            WHERE e.comp = $comp AND ($season IS NULL OR e.season = $season) AND e.season = s.season
              AND e.period IN ('FirstHalf', 'SecondHalf')
              AND e.team_id IN ($team, s.opponent_id)
            GROUP BY e.match_id
        )
        SELECT s.*, e.* EXCLUDE (match_id),
               coalesce(e.trailed_in_events, FALSE) OR coalesce(s.half_for < s.half_against, FALSE) AS trailed,
               CASE WHEN a.possession_pct BETWEEN 0 AND 100 AND b.possession_pct BETWEEN 0 AND 100
                          AND abs(a.possession_pct + b.possession_pct - 100) <= 1 THEN a.possession_pct END AS possession_pct,
               100.0 * e.team_completed / nullif(e.team_completed + e.opponent_completed, 0) AS completed_pass_share
        FROM selected s LEFT JOIN event_evidence e USING (match_id)
        LEFT JOIN stats a ON a.match_id = s.match_id AND a.team_id = $team
        LEFT JOIN stats b ON b.match_id = s.match_id AND b.team_id = s.opponent_id
        ORDER BY s.played DESC, s.match_id DESC
        ''', {'team': team_id, 'comp': competition, 'season': season})
