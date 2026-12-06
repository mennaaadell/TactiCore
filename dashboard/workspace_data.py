"""Small, read-only query results for the dashboard pages."""

from __future__ import annotations

import logging
from pathlib import Path
import re

import data_layer

LOG = logging.getLogger(__name__)
SOURCES = {
    "events": data_layer.DATASETS["events"],
    "player_seasons": data_layer.DATASETS["player_season"],
    "team_seasons": data_layer.DATASETS["team_season"],
    "player_profiles": "raw/players.parquet",
    "team_profiles": "raw/teams.parquet",
    "competitions": "raw/competitions.parquet",
    "matches": "raw/matches.parquet",
    "shots": "raw/shots.parquet",
    "quality": "marts/data_quality/competition_season.parquet",
    "transitions": "marts/tactical_performance/action_transitions.parquet",
    "player_cards": "benchmarking/player_cards.parquet",
    "player_clusters": "clustering/player_clusters.parquet",
    "failure_fingerprints": "failure_patterns/player_failure_fingerprints.parquet",
    "team_top_patterns": "tactical_sequences/team_top_patterns.parquet",
    "validated_patterns": "tactical_sequences/validated_patterns.parquet",
    "failure_rules": "failure_patterns/validated_failure_rules.parquet",
    "analytical_findings": "analytics/analytical_findings.parquet",
    "xt_grid": "expected_threat/xt_grid.parquet",
    "player_xt": "expected_threat/player_season_xt.parquet",
    "team_xt": "expected_threat/team_season_xt.parquet",
    "training_plans": "recommendations/training_plans.parquet",
    "similar_players": "recommendations/similar_players.parquet",
    "team_tactical_context": "recommendations/team_tactical_context.parquet",
}

PLAYER_SEASONS = """
    SELECT s.*, coalesce(nullif(trim(p.player), ''), 'Player ' || s.player_id) AS Name,
        coalesce(t.team, 'Team ' || s.team_id) AS Club,
        coalesce(c.competition, upper(s.comp)) AS Competition
    FROM player_seasons s
    LEFT JOIN player_profiles p USING (player_id)
    LEFT JOIN team_profiles t USING (team_id)
    LEFT JOIN competitions c USING (comp)
"""

PAGES = {
    "players": (
        [
            "Player", "Team", "Competition", "Season", "Position", "Minutes", "Goals", "Recorded xG",
            "Pass accuracy %", "xT / 90", "Tech rating", "Card tier", "Archetype", "Strengths", "Failure patterns",
        ],
        ["Competition", "Season", "Position", "Card tier", "Archetype"],
        "Up to 18 players by playing time per competition and season, enriched with xT, DNA ratings, archetypes, and failure fingerprints.",
        f"""
            WITH profiles AS ({PLAYER_SEASONS}),
            pxt AS (
                SELECT player_id, team_id, comp, season, avg(Positive_xT_Per90) AS xt90
                FROM player_xt GROUP BY ALL
            )
            SELECT p.Name, p.Club, p.Competition, p.season, replace(p.Position_Group, '_', ' '), p.Total_Minutes,
                p.Event_Goals, round(p.Event_xG, 2), round(p.Passing_Accuracy, 1), round(px.xt90, 3),
                round(bc.Technical_Rating, 1), coalesce(bc.Card_Tier, '—'), coalesce(cl.Archetype, '—'),
                coalesce(nullif(replace(array_to_string(bc.Strengths, ', '), '_', ' '), ''), '—'),
                coalesce(nullif(array_to_string(list_transform(fp.Top_Failure_Patterns, lambda x: x.Rule), ' · '), ''), '—'),
                p.player_id, p.team_id, p.comp, p.season
            FROM profiles p
            LEFT JOIN pxt px USING (player_id, team_id, comp, season)
            LEFT JOIN player_cards bc USING (player_id, team_id, comp, season)
            LEFT JOIN player_clusters cl USING (player_id, team_id, comp, season)
            LEFT JOIN failure_fingerprints fp USING (player_id, team_id, comp, season)
            WHERE p.Total_Minutes > 0
            QUALIFY row_number() OVER (PARTITION BY p.comp, p.season ORDER BY p.Total_Minutes DESC, p.player_id, p.team_id) <= 18
            ORDER BY p.Total_Minutes DESC, p.Name
        """,
    ),
    "tactics": (
        ["Team", "Competition", "Season", "Matches", "Points per match", "Pass accuracy %", "Progressive passes", "Recorded xG", "Positive xT / match"],
        ["Competition", "Season"],
        "Compare team-season results, passing metrics, and Expected Threat (xT) per match.",
        """
            WITH txt AS (
                SELECT team_id, comp, season, avg(Positive_xT_PerMatch) AS xt_pm
                FROM team_xt GROUP BY ALL
            )
            SELECT coalesce(t.team, 'Team ' || s.team_id), coalesce(c.competition, upper(s.comp)), s.season,
                s.Matches_Played, round(s.Points_Per_Match, 2), round(s.Passing_Accuracy, 1),
                s.Event_Progressive_Passes, round(s.Event_xG, 2), round(tx.xt_pm, 2)
            FROM team_seasons s
            LEFT JOIN txt tx USING (team_id, comp, season)
            LEFT JOIN team_profiles t USING (team_id)
            LEFT JOIN competitions c USING (comp)
            ORDER BY s.Matches_Played DESC, s.Points_Per_Match DESC NULLS LAST, 1
        """,
    ),
    "patterns": (
        ["Team", "Competition", "Season", "Tactical sequence", "Length", "Windows", "Shot rate %", "Gap (pp)", "Evidence"],
        ["Competition", "Season", "Evidence"],
        "Top validated tactical action sequences per team, competition, and season ranked by shot-creation lift.",
        """
            SELECT coalesce(t.team, tp.Team_Name, 'Team ' || tp.Action_Team),
                coalesce(c.competition, upper(tp.comp)), tp.season, tp.Pattern_Label, tp.Pattern_Length,
                tp.Pattern_Windows, round(tp.Pattern_Rate * 100, 1), round(tp.Gap_pp, 2), tp.Evidence_Status
            FROM team_top_patterns tp
            LEFT JOIN team_profiles t ON t.team_id = tp.Action_Team
            LEFT JOIN competitions c USING (comp)
            WHERE tp.Priority_Rank <= 5
            ORDER BY tp.Gap_pp DESC NULLS LAST, tp.Pattern_Windows DESC
            LIMIT 2500
        """,
    ),
    "scouting": (
        [
            "Player", "Team", "Competition", "Season", "Position", "Minutes",
            "Archetype", "Tech rating", "Card tier", "Progressive passes / 90", "Ball recoveries / 90", "Shots / 90",
        ],
        ["Competition", "Season", "Position", "Archetype", "Card tier"],
        "Up to ten profiles per position, competition and season (900+ min), with clustered playing-style archetypes and DNA ratings.",
        f"""
            WITH profiles AS ({PLAYER_SEASONS})
            SELECT p.Name, p.Club, p.Competition, p.season, replace(p.Position_Group, '_', ' '), p.Total_Minutes,
                coalesce(cl.Archetype, '—'), round(bc.Technical_Rating, 1), coalesce(bc.Card_Tier, '—'),
                round(p.Progressive_Passes_Per90, 2), round(p.Ball_Recoveries_Per90, 2), round(p.Shots_Per90, 2),
                p.player_id, p.team_id, p.comp, p.season
            FROM profiles p
            LEFT JOIN player_clusters cl USING (player_id, team_id, comp, season)
            LEFT JOIN player_cards bc USING (player_id, team_id, comp, season)
            WHERE p.Total_Minutes >= 900
            QUALIFY row_number() OVER (
                PARTITION BY p.comp, p.season, p.Position_Group ORDER BY p.Total_Minutes DESC, p.player_id, p.team_id
            ) <= 10
            ORDER BY p.Total_Minutes DESC, p.Name
        """,
    ),
    "replay": (
        ["Match", "Score", "Date", "Period", "Minute", "Team", "Player", "Shot result", "xG"],
        ["Match", "Period"],
        "Shot timelines for recent fixtures with shot data, one fixture per competition up to ten.",
        """
            WITH covered AS (SELECT DISTINCT match_id FROM shots),
            fixtures AS (
                SELECT m.* FROM matches m JOIN covered USING (match_id)
                WHERE m.home_score IS NOT NULL AND m.away_score IS NOT NULL
                QUALIFY row_number() OVER (PARTITION BY m.comp ORDER BY m.date DESC, m.match_id DESC) = 1
                ORDER BY m.date DESC, m.match_id DESC LIMIT 10
            ),
            match_events AS (
                SELECT e.match_id, e.event_id, e.expanded_minute, e.second, e.type
                FROM events e JOIN fixtures f USING (match_id)
            ),
            shot_seq AS (
                SELECT s.match_id, s.event_id,
                    array_to_string(list_reverse(list(e.type ORDER BY e.expanded_minute DESC, e.second DESC, e.event_id DESC)[:4]), ' → ') AS seq
                FROM shots s
                JOIN fixtures f USING (match_id)
                LEFT JOIN match_events e ON e.match_id = s.match_id
                    AND (e.expanded_minute < s.expanded_minute
                         OR (e.expanded_minute = s.expanded_minute AND e.second <= s.second AND e.event_id < s.event_id))
                GROUP BY s.match_id, s.event_id
            )
            SELECT f.home_team || ' vs ' || f.away_team || ' (' || cast(cast(f.date AS DATE) AS VARCHAR) || ')',
                cast(f.home_score AS VARCHAR) || '–' || cast(f.away_score AS VARCHAR),
                cast(cast(f.date AS DATE) AS VARCHAR), s.period, s.minute, s.team, s.player, s.result, round(s.xg, 3),
                s.player_id, s.team_id, f.comp, f.season,
                round(s.x, 1), round(s.y, 1), coalesce(s.shot_zone, '—'),
                coalesce(s.play_pattern, '—'), coalesce(s.assist_player, '—'), round(s.distance_m, 1),
                coalesce(nullif(q.seq, ''), '—')
            FROM shots s
            JOIN fixtures f USING (match_id)
            LEFT JOIN shot_seq q USING (match_id, event_id)
            ORDER BY f.date DESC, f.match_id DESC, s.expanded_minute NULLS LAST, s.second NULLS LAST, s.event_id
        """,
    ),
    "quality": (
        ["Competition", "Season", "Matches", "Flagged matches", "Eligible shots", "Missing xG", "Missing xG %", "Passes missing destination"],
        ["Competition", "Season"],
        "Coverage and missing values from the competition-season data quality mart.",
        """
            SELECT coalesce(c.competition, upper(q.comp)), q.season, q.matches_with_events,
                q.matches_flagged_few_events, q.eligible_shots, q.shots_missing_expected_xg,
                round(q.missing_xg_rate * 100, 3), q.passes_missing_destination
            FROM quality q LEFT JOIN competitions c USING (comp)
            ORDER BY q.matches_flagged_few_events DESC, q.shots_missing_expected_xg DESC, 1, q.season DESC
        """,
    ),
    "analytics_findings": (
        ["Question", "Analysis", "Key finding"],
        [],
        "Summary findings from the 10 business questions in Notebook 05.",
        """
            SELECT Question, Analysis, Key_Finding
            FROM analytical_findings
            ORDER BY cast(regexp_extract(Question, '[0-9]+', 0) AS INTEGER)
        """,
    ),
    "failure_rules": (
        ["Rule", "Support %", "Test failure %", "Lift", "Excess failure (pp)", "Validated"],
        ["Validated"],
        "Association rules for pass/action failures mined and validated out-of-sample in Notebook 08.",
        """
            SELECT Rule, round(Test_Support * 100, 2), round(Test_Confidence * 100, 1),
                round(Test_Lift, 2), round(Test_Excess_Failure_Rate * 100, 2),
                CASE WHEN Validation_Passed THEN 'Yes' ELSE 'No' END
            FROM failure_rules
            ORDER BY Validation_Passed DESC, Test_Excess_Failure_Rate DESC NULLS LAST
        """,
    ),
    "validated_patterns": (
        ["Tactical sequence", "Length", "Frequency", "Shot rate %", "Shot lift", "Gap (pp)", "Status"],
        ["Length", "Status"],
        "Global validated tactical sequences across lengths 2, 3, and 4 from Notebook 09.",
        """
            SELECT Pattern_Label, Pattern_Length, Mining_Frequency,
                round(Test_Next_Shot_Rate * 100, 1), round(Test_Shot_Lift, 2),
                round(Test_Gap_pp, 2), Status
            FROM validated_patterns
            ORDER BY Test_Shot_Lift DESC NULLS LAST, Pattern_Length DESC
        """,
    ),
    "xt_grid": (
        ["Grid X", "Grid Y", "xT", "Shot prob %"],
        [],
        "16x12 Expected Threat (xT) pitch grid from Notebook 10.",
        """
            SELECT Grid_X, Grid_Y, round(xT, 4), round(Shot_Probability * 100, 2)
            FROM xt_grid
            ORDER BY Grid_Y, Grid_X
        """,
    ),
    "training_plans": (
        ["Player", "Team", "Competition", "Season", "Position", "Priority", "Training focus", "Suggested drill"],
        ["Competition", "Season", "Priority"],
        "Top personalized training priorities and suggested drills per player-season from Notebook 11.",
        """
            SELECT tp.Player_Name, tp.Team_Name, coalesce(c.competition, upper(tp.comp)), tp.season,
                replace(tp.Position_Group, '_', ' '), tp.Priority_Tier, tp.Training_Focus, tp.Suggested_Drill
            FROM training_plans tp
            LEFT JOIN competitions c USING (comp)
            WHERE tp.Training_Rank = 1
            ORDER BY CASE tp.Priority_Tier WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, tp.Player_Name
            LIMIT 2500
        """,
    ),
}

INVENTORY = {
    "events": "Event features",
    "player_seasons": "Player seasons",
    "team_seasons": "Team seasons",
    "shots": "Shot events",
    "quality": "Competition-season quality",
    "transitions": "Action transitions",
    "player_cards": "Player DNA & ratings",
    "player_clusters": "Player style clusters",
    "failure_fingerprints": "Player failure fingerprints",
    "team_top_patterns": "Team tactical sequences",
    "validated_patterns": "Validated tactical patterns",
    "failure_rules": "Validated failure rules",
    "analytical_findings": "Business question findings",
    "xt_grid": "Expected Threat (xT) grid",
    "player_xt": "Player season xT",
    "team_xt": "Team season xT",
    "training_plans": "Player training plans",
    "similar_players": "Similar player pairs",
    "team_tactical_context": "Team tactical context",
}

NOTEBOOKS = {
    "01_dataset_and_eda_updated.ipynb": ("Dataset and exploration", "data"),
    "02_preprocessing_simple.ipynb": ("Preprocessing and data quality", "quality"),
    "03_feature_engineering.ipynb": ("Feature engineering", "tactics"),
    "04_analytical_views_and_marts.ipynb": ("Analytical views and marts", "data"),
    "05_advanced_business_questions.ipynb": ("Advanced analysis", "analytics"),
    "06_player_benchmarking.ipynb": ("Player benchmarking", "players"),
    "07_player_clustering.ipynb": ("Player clustering", "scouting"),
    "08_failure_pattern_mining.ipynb": ("Failure pattern mining", "players"),
    "09_tactical_sequence_mining.ipynb": ("Tactical sequence mining", "patterns"),
    "10_expected_threat.ipynb": ("Expected threat (xT)", "tactics"),
    "11_recommendation_engine.ipynb": ("Recommendation engine", "scouting"),
}

def load_workspace() -> dict:
    root = data_layer.data_dir()
    output = {
        "tables": {},
        "projects": [
            [title, filename, route] for filename, (title, route) in NOTEBOOKS.items()
            if (Path(__file__).resolve().parents[1] / "notebooks" / filename).is_file()
        ],
    }
    if data_layer.duckdb is None:
        return output

    with data_layer.duckdb.connect(":memory:") as connection:
        loaded = {}
        for name, relative in SOURCES.items():
            path = root / relative
            files = sorted(path.rglob("*.parquet")) if path.is_dir() else [path] if path.is_file() else []
            if not files:
                continue
            try:
                connection.read_parquet([str(file) for file in files], union_by_name=True).create_view(name)
                loaded[name] = len(files)
            except data_layer.duckdb.Error:
                LOG.warning("Could not register dashboard dataset %s", name, exc_info=True)

        for key, (columns, filters, description, query) in PAGES.items():
            try:
                rows = connection.execute(query).fetchall()
            except data_layer.duckdb.Error:
                LOG.warning("Could not load dashboard page %s", key, exc_info=True)
                rows = []
            table = {"columns": columns, "filters": filters, "description": description, "rows": rows}
            referenced = set(re.findall(r"\b(?:FROM|JOIN)\s+(\w+)", query, flags=re.IGNORECASE))
            table["sources"] = [path for name, path in SOURCES.items() if name in referenced]
            if key in {"players", "scouting", "replay"}:
                if key == "replay":
                    profile_rows = [row[len(columns):len(columns) + 4] for row in rows]
                    table["shotMeta"] = [list(row[len(columns) + 4:]) for row in rows]
                else:
                    profile_rows = [row[len(columns):] for row in rows]
                table["rows"] = [row[:len(columns)] for row in rows]
                table["profileKeys"] = [
                    ":".join(map(str, row)) if all(row) and row[0] > 0 and row[1] > 0 else None
                    for row in profile_rows
                ]
            output["tables"][key] = table

        inventory = []
        for name, label in INVENTORY.items():
            if name in loaded:
                try:
                    count = connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                except data_layer.duckdb.Error:
                    LOG.warning("Could not count dashboard dataset %s", name, exc_info=True)
                else:
                    inventory.append([label, SOURCES[name], count, loaded[name]])
        output["tables"]["data"] = {
            "columns": ["Dataset", "Project path", "Rows", "Files"],
            "filters": [],
            "description": "Parquet datasets used by the dashboard.",
            "rows": inventory,
        }
    return output
