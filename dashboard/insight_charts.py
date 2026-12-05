"""Plotly figures for the TactiCore Analyst tools."""

import pandas as pd
from plotly import graph_objects as go
from plotly.subplots import make_subplots


LIME = '#bafd43'
BLUE = '#71c8ff'
AMBER = '#ffc571'
RED = '#ff8a9c'
INK = '#edf5f8'
MUTED = '#acc2d2'
GRID = '#304958'
CONFIG = {'displaylogo': False, 'modeBarButtonsToRemove': ['lasso2d', 'select2d'], 'responsive': True}


def style(figure, height, *, margin=None):
    figure.update_layout(template='plotly_dark', height=height, paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)', font=dict(color=INK, family='Segoe UI, Arial, sans-serif', size=13),
        margin=margin or dict(l=8, r=16, t=32, b=12),
        legend=dict(orientation='h', yanchor='bottom', y=1.03, x=0, font=dict(color=MUTED)),
        hoverlabel=dict(bgcolor='#142a39', bordercolor=GRID, font_color=INK),
        colorway=[LIME, BLUE, AMBER, RED])
    figure.update_xaxes(gridcolor=GRID, zerolinecolor=GRID, tickfont_color=MUTED, automargin=True)
    figure.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, tickfont_color=MUTED, automargin=True)
    return figure


def scenario(output):
    figure = make_subplots(rows=4, cols=1, vertical_spacing=.13,
        subplot_titles=['Progressive passes', 'Progressive pass share (%)', 'Middle-third dispossessions', 'Shots'])
    for row, (_, observed, projected, _) in enumerate(output.itertuples(index=False, name=None), 1):
        if pd.notna(projected):
            figure.add_trace(go.Scatter(x=[observed, projected], y=[0, 0], mode='lines',
                line=dict(color=GRID, width=5), hoverinfo='skip', showlegend=False), row=row, col=1)
        for name, value, color, symbol, textposition in (
            ('Observed', observed, BLUE, 'circle-open', 'bottom center'),
            ('Scenario', projected, LIME, 'diamond', 'top center'),
        ):
            if pd.notna(value):
                figure.add_trace(go.Scatter(x=[value], y=[0], mode='markers+text', name=name,
                    legendgroup=name, showlegend=row == 1, marker=dict(size=11, color=color, symbol=symbol, line_width=2),
                    text=[f'{value:.2f}'], textposition=textposition,
                    hovertemplate=f'{name}: %{{x:.2f}}<extra></extra>'), row=row, col=1)
        points = [value for value in (observed, projected) if pd.notna(value)]
        padding = max((max(points) - min(points)) * .55, max(points) * .025, .15)
        figure.update_xaxes(range=[max(0, min(points) - padding), max(points) + padding], nticks=5, row=row, col=1)
        figure.update_yaxes(visible=False, range=[-1, 1], row=row, col=1)
    figure.update_annotations(font_size=13, font_color=INK)
    return style(figure, 430, margin=dict(l=10, r=22, t=68, b=18))


def rating(explanation):
    figure = make_subplots(rows=1, cols=2, shared_yaxes=True, horizontal_spacing=.10,
        subplot_titles=['Points in technical rating', 'Position percentile'])
    evidence = explanation[['Attribute rating', 'Position weight (%)', 'Peers']].to_numpy()
    for col, metric, color, hover in (
        (1, 'Rating points', LIME, '%{x:.2f} points<br>Attribute rating %{customdata[0]:.0f}<br>Position weight %{customdata[1]:.0f}%'),
        (2, 'Position percentile', BLUE, '%{x:.1f} percentile<br>Peer group %{customdata[2]:.0f}'),
    ):
        figure.add_trace(go.Bar(x=explanation[metric], y=explanation.Skill, orientation='h', marker_color=color,
            customdata=evidence, hovertemplate='%{y}<br>' + hover + '<extra></extra>', showlegend=False), row=1, col=col)
    figure.update_yaxes(autorange='reversed', showgrid=False)
    figure.update_xaxes(rangemode='tozero', row=1, col=1)
    figure.update_xaxes(range=[0, 100], row=1, col=2)
    figure.add_vline(x=50, line_dash='dot', line_color=MUTED, row=1, col=2)
    figure.update_annotations(font_size=13, font_color=INK)
    return style(figure, 260, margin=dict(l=8, r=16, t=34, b=20))


def opponent_context(records):
    figure = go.Figure()
    for name, color in [('Against strong (%)', LIME), ('Other matches (%)', BLUE), ('Peer mean (%)', AMBER)]:
        figure.add_bar(name=name.removesuffix(' (%)'), x=records[name], y=records.Skill, orientation='h',
            marker_color=color, customdata=records[['Attempts']],
            hovertemplate='%{y}<br>%{x:.1f}%<br>%{customdata[0]} attempts against strong opponents<extra>%{fullData.name}</extra>')
    figure.update_layout(barmode='group')
    figure.update_xaxes(range=[0, 100], ticksuffix='%')
    figure.update_yaxes(autorange='reversed', showgrid=False)
    return style(figure, max(210, 48 * len(records) + 100), margin=dict(l=6, r=12, t=48, b=15))


def history_timeline(results):
    figure = go.Figure()
    goal_diff = results['90m for'] - results['90m against']
    for name, subset, color, symbol in (
        ('Win', goal_diff.gt(0), LIME, 'triangle-up'),
        ('Draw', goal_diff.eq(0), BLUE, 'circle'),
        ('Loss', goal_diff.lt(0), RED, 'triangle-down'),
    ):
        rows = results.loc[subset]
        if rows.empty:
            continue
        hover = rows[['Match ID', 'Opponent', '90m for', '90m against', 'Opponent strength',
                      'First observed trailing minute (expanded)']].astype(object)
        hover = hover.where(hover.notna(), 'Unavailable')
        figure.add_trace(go.Scatter(x=rows.Date, y=goal_diff.loc[subset], name=name, mode='markers',
            marker=dict(color=color, symbol=symbol, size=11, line=dict(color='#111e2b', width=1)), customdata=hover.to_numpy(),
            hovertemplate='%{x|%d %b %Y} · %{customdata[1]}<br>%{customdata[2]}–%{customdata[3]} at 90 min'
                          '<br>Opponent %{customdata[4]}<br>First observed deficit: %{customdata[5]}<extra>%{fullData.name}</extra>'))
    figure.add_hline(y=0, line_dash='dot', line_color=MUTED)
    figure.update_layout(clickmode='event+select', dragmode='zoom')
    figure.update_yaxes(title_text='Goal difference at 90 min', dtick=1)
    figure.update_xaxes(title_text='Match date')
    return style(figure, 300, margin=dict(l=10, r=18, t=44, b=24))
