"""Read-only, bounded queries over the audited local Parquet inventory."""

from pathlib import Path

import duckdb
import pyarrow.parquet as pq
import streamlit as st

from data_layer import data_dir


def identifier(name):
    return '"' + name.replace('"', '""') + '"'


@st.cache_data(ttl=600, show_spinner=False)
def catalog(root):
    base = Path(root)
    result = {}
    for path in sorted(base.rglob('*.parquet')):
        relative = path.relative_to(base)
        if 'models' in relative.parts or any(p.endswith('.parquet') for p in relative.parts[:-1]):
            continue
        parts = sorted(path.rglob('*.parquet')) if path.is_dir() else [path]
        rows = 0
        columns = {}
        readable = []
        for part in parts:
            try:
                parquet = pq.ParquetFile(part)
                rows += parquet.metadata.num_rows
                for field in parquet.schema_arrow:
                    columns.setdefault(field.name, set()).add(str(field.type))
                readable.append(part.as_posix())
            except (OSError, ValueError):
                continue
        if readable:
            result[relative.as_posix()] = (readable, rows, {name: ' / '.join(sorted(types)) for name, types in columns.items()}, len(parts))
    return result


def inventory():
    return catalog(data_dir().as_posix())


@st.cache_data(ttl=300, max_entries=250, show_spinner=False)
def query(source, sql, params=()):
    return _run_query((('source', source),), sql, params)


@st.cache_data(ttl=300, max_entries=40, show_spinner=False)
def query_sources(sources, sql, params=()):
    return _run_query(sources, sql, params)


def _run_query(sources, sql, params):
    book = inventory()
    with duckdb.connect() as db:
        db.execute('SET threads = 4')
        for alias, source in sources:
            db.read_parquet(book[source][0], union_by_name=True).create_view(alias)
        return db.execute(sql, params).fetchdf()


def where(filters):
    conditions, params = [], []
    for column, value in filters.items():
        if value is not None:
            conditions.append(f'{identifier(column)} = ?')
            params.append(value)
    return ' WHERE ' + ' AND '.join(conditions) if conditions else '', tuple(params)


def options(source, column, filters=None, limit=300):
    term, params = where(filters or {})
    name = identifier(column)
    return query(source, f'SELECT DISTINCT {name} FROM source{term} ORDER BY 1 LIMIT ?', (*params, limit))[column].dropna().tolist()


def page(source, filters=None, sort=None, number=0, size=25, descending=False):
    term, params = where(filters or {})
    order = f' ORDER BY {identifier(sort)}' + (' DESC' if descending else '') + ' NULLS LAST' if sort else ''
    return query(source, f'SELECT * FROM source{term}{order} LIMIT ? OFFSET ?', (*params, size, number * size))


def count(source, filters=None):
    if not filters:
        return inventory()[source][1]
    term, params = where(filters)
    return int(query(source, f'SELECT count(*) FROM source{term}', params).iat[0, 0])
