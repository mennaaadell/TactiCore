"""Build compressed, browser-loaded histories and squads from the local Parquet files."""

import gzip
import json
import logging
from collections import defaultdict

import data_layer

BUCKETS = 64
LOG = logging.getLogger(__name__)
ZONES = (
    "Defensive_Left", "Middle_Left", "Attacking_Left",
    "Defensive_Central", "Middle_Central", "Attacking_Central",
    "Defensive_Right", "Middle_Right", "Attacking_Right",
)
SOURCES = {
    "players": "raw/players.parquet",
    "teams": "raw/teams.parquet",
    "lineups": "raw/lineups.parquet",
    "formations": "raw/formations.parquet",
    "competitions": "raw/competitions.parquet",
    "player_seasons": data_layer.DATASETS["player_season"],
    "team_seasons": data_layer.DATASETS["team_season"],
    "spatial": "marts/spatial_performance/player_spatial.parquet",
    "player_cards": "benchmarking/player_cards.parquet",
    "player_clusters": "clustering/player_clusters.parquet",
    "player_xt": "expected_threat/player_season_xt.parquet",
    "failure_fingerprints": "failure_patterns/player_failure_fingerprints.parquet",
    "training_plans": "recommendations/training_plans.parquet",
    "team_tactical_context": "recommendations/team_tactical_context.parquet",
}


def _pack(buckets):
    return {
        str(key): gzip.compress(
            json.dumps(rows, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"),
            compresslevel=3, mtime=0,
        )
        for key, rows in buckets.items()
    }


def _players(db, loaded):
    profiles = {}
    if "players" in loaded:
        identities = db.execute(r"""
            WITH names AS (
                SELECT player_id, player, height_cm, weight_kg, main_position,
                    trim(regexp_replace(strip_accents(lower(trim(player))), '[^\p{L}\p{N}]+', ' ', 'g')) AS name
                FROM players WHERE player IS NOT NULL
            )
            SELECT player_id, player, height_cm, weight_kg, main_position,
                contains(name, ' ') AND count(*) OVER (PARTITION BY name)=1
            FROM names
        """).fetchall()
        profiles.update((pid, [*identity, []]) for pid, *identity in identities)

    if "player_seasons" not in loaded:
        return {}

    zone_select = ", ".join(f"sum(Total_Actions) FILTER (WHERE Pitch_Zone='{zone}') AS zone_{i}"
                            for i, zone in enumerate(ZONES))
    spatial = f"""
        SELECT player_id, team_id, comp, season, [{', '.join(f'coalesce(zone_{i},0)' for i in range(9))}] AS zones
        FROM (SELECT player_id, team_id, comp, season, {zone_select} FROM spatial GROUP BY ALL)
    """ if "spatial" in loaded else """
        SELECT player_id, team_id, comp, season, NULL AS zones FROM player_seasons WHERE false
    """
    tp_join = """
        LEFT JOIN (
            SELECT player_id,team_id,comp,season,Training_Focus,Suggested_Drill,Evidence_Explanation,Priority_Tier
            FROM training_plans
            WHERE Training_Rank = 1
        ) tp USING (player_id,team_id,comp,season)
    """ if "training_plans" in loaded else ""
    tp_cols = ", tp.Training_Focus, tp.Suggested_Drill, tp.Evidence_Explanation, tp.Priority_Tier" if tp_join else ", NULL, NULL, NULL, NULL"
    dna_join = f"""
        LEFT JOIN player_cards bc USING (player_id,team_id,comp,season)
        LEFT JOIN player_clusters cl USING (player_id,team_id,comp,season)
        LEFT JOIN (
            SELECT player_id,team_id,comp,season,avg(Positive_xT_Per90) AS xt90
            FROM player_xt GROUP BY ALL
        ) px USING (player_id,team_id,comp,season)
        LEFT JOIN failure_fingerprints fp USING (player_id,team_id,comp,season)
        {tp_join}
    """ if "player_cards" in loaded and "player_clusters" in loaded and "player_xt" in loaded else ""
    dna_col = f"""
        , CASE WHEN bc.Technical_Rating IS NOT NULL OR bc.Card_Tier IS NOT NULL OR cl.Archetype IS NOT NULL OR px.xt90 IS NOT NULL THEN
            [CAST(round(bc.Technical_Rating,0) AS VARCHAR), bc.Card_Tier, cl.Archetype,
             CAST(round(bc.Passing_Rating,0) AS VARCHAR), CAST(round(bc.Shooting_Rating,0) AS VARCHAR),
             CAST(round(bc.Tackling_Rating,0) AS VARCHAR), CAST(round(bc.Aerial_Rating,0) AS VARCHAR),
             CAST(round(bc.Dribbling_Rating,0) AS VARCHAR), CAST(round(px.xt90,3) AS VARCHAR),
             nullif(replace(array_to_string(bc.Strengths, ', '), '_', ' '), ''),
             nullif(replace(array_to_string(bc.Weaknesses, ', '), '_', ' '), ''),
             nullif(array_to_string(list_transform(fp.Top_Failure_Patterns, lambda x: x.Rule), ' · '), '')
             {tp_cols}]
          END AS dna
    """ if dna_join else ", NULL AS dna"
    rows = db.execute(f"""
        SELECT s.player_id,s.team_id,s.comp,s.season,
            coalesce(nullif(s.Position_Group,'Unknown'),l.position),l.last_date,l.shirt,l.age,l.starts,
            [s.Appearances,s.Total_Minutes,s.Event_Goals,round(s.Event_xG,3),s.Event_Shots,
                s.Event_Passes,s.Event_Successful_Passes,s.Event_Progressive_Passes,
                s.Event_Tackles,s.Event_Interceptions,s.Event_Ball_Recoveries] AS stats, z.zones{dna_col}
        FROM player_seasons s
        LEFT JOIN lineup_seasons l USING (player_id,team_id,comp,season)
        LEFT JOIN ({spatial}) z USING (player_id,team_id,comp,season)
        {dna_join}
        WHERE s.player_id>0 AND s.team_id>0 AND s.comp IS NOT NULL AND s.season IS NOT NULL
        ORDER BY s.player_id,s.comp,s.season,s.team_id
    """).fetchall()
    for pid, *history in rows:
        profile = profiles.setdefault(pid, [f"Player {pid}", None, None, None, False, []])
        profile[-1].append(history)

    # Keep named registered squad members with no minutes or aggregate feature row.
    for pid, tid, comp, season, name, position, date, shirt, age, starts in db.execute("""
        SELECT l.player_id,l.team_id,l.comp,l.season,l.player,l.position,l.last_date,l.shirt,l.age,l.starts
        FROM lineup_seasons l ANTI JOIN player_seasons s USING(player_id,team_id,comp,season)
        WHERE l.player_id>0
    """).fetchall():
        profile = profiles.setdefault(pid, [name or f"Player {pid}", None, None, None, False, []])
        profile[-1].append([tid, comp, season, position, date, shirt, age, starts, [None] * 11, None, None])

    buckets = defaultdict(dict)
    for pid, profile in profiles.items():
        if profile[-1]:
            buckets[pid % BUCKETS][pid] = profile
    return _pack(buckets)


def _club_sheets(db, loaded, clubs):
    if "team_seasons" not in loaded or not clubs:
        return {}
    db.execute("CREATE TEMP TABLE club_ids AS SELECT unnest(?::INTEGER[]) AS team_id", [list(clubs)])
    sheets = defaultdict(dict)
    for team, comp, season, *stats in db.execute("""
        SELECT team_id,comp,season,Matches_Played,Total_Points_90,Total_Goals_For_90,
            Total_Goals_Against_90,round(Points_Per_Match,2),round(Passing_Accuracy,1),
            round(Event_xG,2),Event_Shots,Event_Progressive_Passes
        FROM team_seasons JOIN club_ids USING (team_id)
        WHERE comp IS NOT NULL AND season IS NOT NULL
    """).fetchall():
        sheets[team][f"{comp}:{season}"] = [stats, [], None, None]

    if "team_tactical_context" in loaded:
        for team, comp, season, pattern, gap, advice in db.execute("""
            SELECT t.team_id, t.comp, t.season, t.Pattern_Label, round(t.Gap_pp, 2), t.Team_Context_Advice
            FROM team_tactical_context t JOIN club_ids USING (team_id)
            WHERE t.Priority_Rank = 1
        """).fetchall():
            entry = sheets.get(team, {}).get(f"{comp}:{season}")
            if entry is not None:
                entry[3] = [pattern, gap, advice]

    roster = db.execute("""
        SELECT l.team_id,l.comp,l.season,l.player_id,l.player,
            coalesce(nullif(s.Position_Group,'Unknown'),l.position),l.shirt,l.played,l.starts,l.minutes
        FROM lineup_seasons l JOIN club_ids USING(team_id)
        LEFT JOIN player_seasons s USING(player_id,team_id,comp,season)
        ORDER BY l.starts DESC,l.minutes DESC,l.player,l.player_id
    """).fetchall() if "player_seasons" in loaded else []
    for team, comp, season, *person in roster:
        sheets[team].setdefault(f"{comp}:{season}", [None, [], None])[1].append(person)

    if "lineups" in loaded:
        formation = """
            SELECT f.team_id,f.match_id,f.formation
            FROM formations f JOIN latest USING(team_id,match_id)
            WHERE f.formation IS NOT NULL
            QUALIFY row_number() OVER (
                PARTITION BY f.team_id,f.match_id ORDER BY f.start_expanded_minute NULLS LAST,f.period
            )=1
        """ if "formations" in loaded else """
            SELECT team_id,match_id,NULL::VARCHAR AS formation FROM latest WHERE false
        """
        for team, comp, season, date, opponent, shape, starters in db.execute(f"""
            WITH latest AS (
                SELECT team_id,comp,season,match_id,max(date) AS date,any_value(opponent) AS opponent
                FROM lineups JOIN club_ids USING(team_id)
                WHERE is_starter AND date IS NOT NULL
                GROUP BY team_id,comp,season,match_id
                QUALIFY row_number() OVER (PARTITION BY team_id,comp,season ORDER BY max(date) DESC,match_id DESC)=1
            ),
            shapes AS ({formation}),
            match_positions AS (
                SELECT team_id,match_id,player_id,mode(position ORDER BY position) AS position,
                    CASE WHEN count(DISTINCT shirt_no)=1 THEN max(shirt_no) END AS shirt
                FROM lineups JOIN latest USING(team_id,match_id)
                WHERE is_starter AND player_id>0
                GROUP BY team_id,match_id,player_id
            ),
            starters AS (
                SELECT team_id,match_id,list(struct_pack(id:=player_id, position:=position, shirt:=shirt)
                    ORDER BY player_id) AS starters
                FROM match_positions
                GROUP BY team_id,match_id
            )
            SELECT a.team_id,a.comp,a.season,CAST(CAST(a.date AS DATE) AS VARCHAR),a.opponent,f.formation,
                s.starters
            FROM latest a LEFT JOIN shapes f USING(team_id,match_id) JOIN starters s USING(team_id,match_id)
        """).fetchall():
            sheets[team].setdefault(f"{comp}:{season}", [None, [], None])[2] = [date, opponent, shape, starters]
    return _pack(sheets)


def load_profiles():
    if data_layer.duckdb is None:
        return {}, {}, {}
    with data_layer.duckdb.connect(":memory:") as db:
        loaded = set()
        for name, relative in SOURCES.items():
            path = data_layer.data_dir() / relative
            files = sorted(path.rglob("*.parquet")) if path.is_dir() else [path] if path.is_file() else []
            if files:
                db.read_parquet([str(file) for file in files], union_by_name=True).create_view(name)
                loaded.add(name)
        lineup = """
            SELECT player_id,team_id,comp,season,any_value(player) AS player,
                mode(position ORDER BY position) FILTER (WHERE played AND position NOT IN ('Sub','Unknown')) AS position,
                cast(cast(max(date) FILTER (WHERE played) AS DATE) AS VARCHAR) AS last_date,
                arg_max(shirt_no,date ORDER BY match_id DESC) FILTER (WHERE shirt_no>0) AS shirt,
                arg_max(age,date ORDER BY match_id DESC) FILTER (WHERE played AND age BETWEEN 14 AND 60) AS age,
                count(DISTINCT match_id) FILTER (WHERE is_starter) AS starts,
                count(DISTINCT match_id) FILTER (WHERE played) AS played,
                sum(minutes_played) FILTER (WHERE played) AS minutes
            FROM lineups WHERE player_id>0 AND team_id>0 AND comp IS NOT NULL AND season IS NOT NULL GROUP BY ALL
        """ if "lineups" in loaded else """
            SELECT NULL::INTEGER AS player_id,NULL::INTEGER AS team_id,NULL::VARCHAR AS comp,
                NULL::VARCHAR AS season,NULL::VARCHAR AS player,NULL::VARCHAR AS position,
                NULL::VARCHAR AS last_date,NULL::INTEGER AS shirt,NULL::INTEGER AS age,
                NULL::INTEGER AS starts,NULL::INTEGER AS played,NULL::INTEGER AS minutes WHERE false
        """
        db.execute("CREATE TEMP TABLE lineup_seasons AS " + lineup)
        teams = dict((tid, identity) for tid, *identity in db.execute("""
            SELECT team_id,team,country,team_type,other_names FROM teams WHERE team_id>0
        """).fetchall()) if "teams" in loaded else {}
        league_clubs = {
            row[0] for row in db.execute(
                "SELECT DISTINCT team_id FROM team_seasons WHERE comp IN ('eng', 'esp', 'ger', 'ita', 'fra')"
            ).fetchall()
        } if "team_seasons" in loaded else set()
        clubs = {
            team: identity for team, identity in teams.items()
            if identity[2] == "club" and (not league_clubs or team in league_clubs)
        }
        competitions = {}
        calendar_competitions = []
        if "competitions" in loaded:
            competitions = dict(db.execute("SELECT comp, competition FROM competitions").fetchall())
            columns = {row[0] for row in db.execute("DESCRIBE competitions").fetchall()}
            if "competition_type" in columns:
                calendar_competitions = [row[0] for row in db.execute("""
                    SELECT comp FROM competitions
                    WHERE competition_type IN ('international_tournament', 'intercontinental_club')
                """).fetchall()]
        catalog = {"teams": teams, "competitions": competitions,
                   "calendarCompetitions": calendar_competitions, "buckets": BUCKETS}
        return catalog, _players(db, loaded), _club_sheets(db, loaded, clubs)
