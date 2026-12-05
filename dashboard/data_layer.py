"""TactiCore data layer: reads the project's parquet outputs (data/features, data/marts).

No Spark needed. Uses DuckDB (preferred) or pyarrow. Spark writes each "x.parquet" as a
FOLDER of part files, so every dataset is read through a glob (x.parquet/**/*.parquet),
and plain single .parquet files work too.

Data folder, first match wins:
  1. env TACTICORE_DATA_DIR
  2. <project>/data   (project = the folder that contains dashboard/)
If a dataset or column is missing, the caller gets SAMPLE values and a flag saying so.
The app never crashes because of missing data.
"""
from __future__ import annotations
import os
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

try:
    import duckdb  # type: ignore
except Exception:  # pragma: no cover
    duckdb = None
try:
    import pyarrow.dataset as pads  # type: ignore
except Exception:  # pragma: no cover
    pads = None

DASH = Path(__file__).resolve().parent


def data_dir() -> Path:
    env = os.environ.get("TACTICORE_DATA_DIR")
    return Path(env).expanduser().resolve() if env else (DASH.parent / "data").resolve()


# dataset name -> sub path under data/ (matches the project tree)
DATASETS = {
    "events": "features/events_features.parquet",
    "player_match": "features/player_match_features.parquet",
    "player_season": "features/player_season_features.parquet",
    "position_benchmarks": "features/position_benchmarks.parquet",
    "tactical_sequences": "features/tactical_sequences.parquet",
    "team_match": "features/team_match_features.parquet",
    "team_season": "features/team_season_features.parquet",
}

# Column names are guessed from common spellings. Run `python data_layer.py` to see the real schema,
# then put the exact names first in these lists.
CANDIDATES = {
    "match": ["match_id", "matchId", "game_id", "gameId", "fixture_id"],
    "player": ["player_id", "playerId", "player"],
    "team": ["team_id", "teamId", "team", "team_name"],
    "competition": ["competition_id", "competitionId", "competition", "competition_name", "league", "comp_id", "comp"],
}

def _files(name: str) -> str | None:
    """Glob for one dataset, or None when it is not on disk."""
    p = data_dir() / DATASETS.get(name, name)
    if p.is_dir():
        return str(p / "**" / "*.parquet")
    if p.is_file():
        return str(p)
    return None


def available() -> dict[str, bool]:
    return {k: _files(k) is not None for k in DATASETS}


def _con():
    if duckdb is None:
        raise RuntimeError("duckdb not installed")
    return duckdb.connect(":memory:")


def columns(name: str) -> list[str]:
    g = _files(name)
    if not g:
        return []
    if duckdb is not None:
        return [r[0] for r in _con().execute(f"DESCRIBE SELECT * FROM read_parquet('{g}', union_by_name=true)").fetchall()]
    return pads.dataset(g.split("**")[0] if "**" in g else g, format="parquet").schema.names  # type: ignore


def _pick_column(available_columns: list[str], kind: str) -> str | None:
    cols = {c.lower(): c for c in available_columns}
    for cand in CANDIDATES[kind]:
        if cand.lower() in cols:
            return cols[cand.lower()]
    return None


def _pick(name: str, kind: str) -> str | None:
    return _pick_column(columns(name), kind)


def row_count(name: str) -> int | None:
    g = _files(name)
    if not g:
        return None
    if duckdb is not None:
        return int(_con().execute(f"SELECT count(*) FROM read_parquet('{g}', union_by_name=true)").fetchone()[0])
    root = g.split("**")[0] if "**" in g else g
    return int(pads.dataset(root, format="parquet").count_rows())  # type: ignore


def distinct_count(names: list[str], kind: str) -> int | None:
    """Distinct values of a logical column (match/player/team/competition), first dataset that has it."""
    for n in names:
        col = _pick(n, kind)
        if col and _files(n):
            g = _files(n)
            if duckdb is not None:
                return int(_con().execute(
                    f'SELECT count(DISTINCT "{col}") FROM read_parquet(\'{g}\', union_by_name=true)').fetchone()[0])
            root = g.split("**")[0] if "**" in g else g
            values = pads.dataset(root, format="parquet").to_table(columns=[col]).column(col)  # type: ignore
            return len(values.unique().drop_null())
    return None


@dataclass
class Stat:
    key: str
    value: int | None
    live: bool          # True when the local source supplies a usable value
    source: str | None = None
    by_competition: tuple[tuple[str, int], ...] = ()


def _home_counts(connection, dataset: str, files: str, kind: str | None):
    if connection is None:
        total = distinct_count([dataset], kind) if kind else row_count(dataset)
        return total, []

    relation = "read_parquet(?, union_by_name=true)"
    available_columns = [row[0] for row in connection.execute(f"DESCRIBE SELECT * FROM {relation}", [files]).fetchall()]
    column = _pick_column(available_columns, kind) if kind else None
    if kind and column is None:
        return None, []

    field = '"' + column.replace('"', '""') + '"' if column else "*"
    count = f"count(DISTINCT {field})" if column else "count(*)"
    competition = _pick_column(available_columns, "competition")
    if not competition:
        total = connection.execute(f"SELECT {count} FROM {relation}", [files]).fetchone()[0]
        return total, []

    group = '"' + competition.replace('"', '""') + '"'
    rows = connection.execute(f"""
        SELECT grouping({group}), {group}, {count}
        FROM {relation}
        GROUP BY GROUPING SETS ((), ({group}))
    """, [files]).fetchall()
    total = next(value for is_total, _, value in rows if is_total)
    return total, [(code, value) for is_total, code, value in rows if not is_total and value > 0]


def home_stats() -> list[Stat]:
    """Return the Home totals and competition breakdowns from the same datasets."""
    plan = {
        "records": (None, ["events"]),
        "matches": ("match", ["team_match", "player_match", "events"]),
        "players": ("player", ["player_season", "player_match"]),
        "teams": ("team", ["team_season", "team_match"]),
        "competitions": ("competition", ["team_season", "team_match", "player_season"]),
    }
    out = []
    with (_con() if duckdb is not None else nullcontext()) as connection:
        names = {}
        reference = _files("raw/competitions.parquet")
        if connection is not None and reference:
            try:
                names = dict(connection.execute(
                    "SELECT comp, competition FROM read_parquet(?)", [reference]
                ).fetchall())
            except duckdb.Error:
                pass
        for key, (kind, datasets) in plan.items():
            for dataset in datasets:
                files = _files(dataset)
                if not files:
                    continue
                try:
                    total, groups = _home_counts(connection, dataset, files, kind)
                except Exception:
                    continue
                if total is None:
                    continue
                breakdown = [
                    ((names.get(code) or str(code)) if code is not None else "Unspecified competition", value)
                    for code, value in groups
                ]
                breakdown.sort(key=lambda row: (-row[1], row[0].casefold()))
                out.append(Stat(key, total, True, Path(DATASETS[dataset]).name, tuple(breakdown)))
                break
            else:
                out.append(Stat(key, None, False))
    return out


def load(name: str, columns_: list[str] | None = None, where: str | None = None, limit: int | None = 100_000):
    """Return a pandas DataFrame from one dataset (for module pages). Empty frame if missing."""
    import pandas as pd
    g = _files(name)
    if not g:
        return pd.DataFrame()
    sel = ", ".join(f'"{c}"' for c in columns_) if columns_ else "*"
    sql = f"SELECT {sel} FROM read_parquet('{g}', union_by_name=true)"
    if where:
        sql += f" WHERE {where}"   # trusted, developer-written SQL only
    if limit:
        sql += f" LIMIT {int(limit)}"
    return _con().execute(sql).df()


def query(sql: str):
    """Run SQL with the datasets as views: SELECT ... FROM player_season JOIN team_season ..."""
    con = _con()
    for k in DATASETS:
        g = _files(k)
        if g:
            con.execute(f"CREATE VIEW {k} AS SELECT * FROM read_parquet('{g}', union_by_name=true)")
    return con.execute(sql).df()


if __name__ == "__main__":  # schema/status check:  python data_layer.py
    print("data dir:", data_dir())
    for k, ok in available().items():
        print(f"{'OK ' if ok else '-- '} {k:20s}", (f"{row_count(k):,} rows  cols={columns(k)[:12]}" if ok else "missing"))
    for s in home_stats():
        value = f"{s.value:,}" if s.live else "unavailable"
        print(f"{s.key:12s} {value:>12}  {'LOCAL' if s.live else ''}")
