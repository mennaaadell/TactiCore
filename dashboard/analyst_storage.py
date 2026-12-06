"""Local analyst workspaces and exports. Source Parquet is always read-only."""

from contextlib import contextmanager
from io import BytesIO, StringIO
from pathlib import Path
from xml.sax.saxutils import escape
import json
import os
import sqlite3

import pandas as pd


@contextmanager
def storage():
    default = Path(__file__).resolve().parents[1] / '.tacticore' / 'workspace.sqlite3'
    path = Path(os.environ.get('TACTICORE_WORKSPACE_DB', default))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    try:
        with db:
            db.execute('''CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
                payload TEXT NOT NULL, saved TEXT DEFAULT CURRENT_TIMESTAMP)''')
            yield db
    finally:
        db.close()


def save(kind, title, payload):
    with storage() as db:
        db.execute('INSERT INTO items(kind,title,payload) VALUES(?,?,?)', (kind, title, json.dumps(payload, default=str)))


def items():
    with storage() as db:
        rows = db.execute('SELECT id, kind, title, payload, saved FROM items ORDER BY id DESC').fetchall()
    return [dict(id=i, kind=k, title=t, payload=json.loads(p), saved=d) for i, k, t, p, d in rows]


def unpack(snapshot):
    return pd.read_json(StringIO(snapshot['table']), orient='split', convert_dates=False, dtype=False)


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def csv_bytes(frame):
    return frame.map(safe_cell).to_csv(index=False).encode('utf-8-sig')


def excel_bytes(sections):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    result = Workbook()
    sources = result.active
    sources.title = 'Sources'
    sources.append(['Sheet', 'Finding', 'Local data source', 'Filters and method'])
    for i, section in enumerate(sections, 1):
        sheet = result.create_sheet(f'Finding {i}')
        frame = unpack(section).astype(object)
        frame = frame.where(frame.notna(), None)
        sheet.append([safe_cell(str(column)) for column in frame.columns])
        for row in frame.itertuples(index=False, name=None):
            sheet.append([safe_cell(_cell(value)) for value in row])
        sources.append([sheet.title, safe_cell(section['title']), section['source'], section['method']])
    for sheet in result.worksheets:
        sheet.freeze_panes = 'A2'
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.fill = PatternFill('solid', fgColor='142C3F')
            cell.font = Font(bold=True, color='FFFFFF')
        for i, column in enumerate(sheet.columns, 1):
            sheet.column_dimensions[get_column_letter(i)].width = min(55, max(12, max(len(str(c.value or '')) for c in column) + 2))
        if sheet is sources:
            for cell in sheet['D'][1:]:
                cell.alignment = Alignment(wrap_text=True, vertical='top')
                sheet.row_dimensions[cell.row].height = 58
    output = BytesIO()
    result.save(output)
    return output.getvalue()


def _cell(value):
    if isinstance(value, (list, dict, tuple)) or getattr(value, 'ndim', 0) > 0:
        return str(value)
    return value


def _pdf_cell(value):
    if value is None or (pd.api.types.is_scalar(value) and pd.isna(value)):
        return '—'
    text = str(_cell(value))
    return text if len(text) <= 500 else text[:497] + '...'


def pdf_bytes(title, notes, sections, include_charts):
    from reportlab.graphics.shapes import Drawing, Line, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    output = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='TableCell', parent=styles['BodyText'], fontSize=8, leading=10))
    heading = colors.HexColor('#173448')
    styles['Heading2'].textColor = heading
    font_name = 'Helvetica'
    windows_font = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / 'segoeui.ttf'
    if windows_font.is_file():
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        font_name = 'TactiCore Segoe UI'
        pdfmetrics.registerFont(TTFont(font_name, str(windows_font)))
        for style in ('Title','Heading2','BodyText','TableCell'):
            styles[style].fontName = font_name

    def para(value, style='BodyText'):
        return Paragraph(escape(str(value)).replace('\n', '<br/>'), styles[style])

    story = [para(title, 'Title')]
    if notes:
        story.extend([para('Observations', 'Heading2'), para(notes)])
    for section in sections:
        story.extend([para(section['title'], 'Heading2'), para('Source: ' + section['source']), para(section['method'])])
        frame = unpack(section)
        if frame.empty:
            continue
        if include_charts:
            numeric = frame.select_dtypes('number')
            measures = [column for column in numeric if not column.lower().endswith(('_id', 'rank')) and
                column.lower() not in {'season','comp','grid_x','grid_y','center_x','center_y','zone','cluster_id','aggregation_level'}]
            preferred = ('percentile','accuracy','lift','confidence','per_match','xt','passes','actions')
            metric = next((column for token in preferred for column in measures if token in column.lower()), measures[0] if measures else None)
            label = next((column for column in ('Player_Name','Team_Name','Player','Team','Pattern_Label','Rule','Group','Context','competition','comp') if column in frame), None)
            if metric and label:
                labels_by_row = frame[label].astype(str)
                values = numeric[metric].dropna().head(8)
                if not values.empty:
                    chart = Drawing(660, 44 + len(values) * 17)
                    chart.add(String(0, chart.height - 12, metric.replace('_', ' '), fontName=font_name, fontSize=10))
                    low, high = min(0, values.min()), max(0, values.max())
                    scale = 380 / (high - low or 1)
                    origin = 170 - low * scale
                    chart.add(Line(origin, 8, origin, chart.height - 26, strokeColor=heading))
                    for i, (row, value) in enumerate(values.items()):
                        y = chart.height - 36 - i * 17
                        chart.add(String(0, y, labels_by_row.loc[row][:26], fontName=font_name, fontSize=8))
                        chart.add(Rect(min(origin, origin + value * scale), y, max(0.5, abs(value * scale)), 9,
                                       fillColor=colors.HexColor('#77AD35'), strokeColor=None))
                        chart.add(String(565, y, f'{value:,.3g}', fontName=font_name, fontSize=8))
                    story.append(chart)
        for start in range(0, len(frame.columns), 7):
            block = frame.iloc[:, start:start + 7].head(40)
            body = [[para(str(name).replace('_', ' '), 'TableCell') for name in block.columns]]
            body.extend([para(_pdf_cell(value), 'TableCell') for value in row]
                        for row in block.itertuples(index=False, name=None))
            table = LongTable(body, repeatRows=1, colWidths=[720 / len(block.columns)] * len(block.columns))
            table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#dbe8ee')),
                                       ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f5f6')]),
                                       ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
            story.extend([table, Spacer(1, 12)])
        if len(frame) > 40:
            story.append(para('The PDF displays the first 40 rows. The Excel export includes the captured table.'))
    SimpleDocTemplate(output, pagesize=landscape(A4), leftMargin=38, rightMargin=38,
                      title=title, author='TactiCore').build(story)
    return output.getvalue()
