const plottedNodes = new WeakSet();
let plotlyLoad;
let plotlySource;

function loadPlotly() {
  if (window.Plotly?.newPlot) return Promise.resolve(window.Plotly);
  if (plotlyLoad) return plotlyLoad;
  plotlyLoad = new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = plotlySource;
    const fail = () => {
      clearTimeout(timeout);
      script.remove();
      reject(Error('Could not load Plotly'));
    };
    const timeout = setTimeout(fail, 12000);
    script.addEventListener('error', fail, {once: true});
    script.addEventListener('load', () => {
      clearTimeout(timeout);
      if (window.Plotly?.newPlot) resolve(window.Plotly);
      else fail();
    }, {once: true});
    document.head.append(script);
  }).catch(error => {
    plotlyLoad = undefined;
    throw error;
  });
  return plotlyLoad;
}

function discardPlots(container) {
  for (const node of container.querySelectorAll('.tc-plot')) {
    if (plottedNodes.delete(node)) window.Plotly.purge(node);
  }
}

function createPlot(title, {pitch = false} = {}) {
  const figure = document.createElement('div');
  figure.className = 'tc-plot-frame';
  const target = document.createElement('div');
  target.className = 'tc-plot' + (pitch ? ' tc-plot-pitch' : '');
  target.setAttribute('role', 'group');
  target.setAttribute('aria-label', title);
  const status = document.createElement('p');
  status.setAttribute('role', 'status');
  status.className = 'tc-work-note tc-plot-status';
  figure.append(target, status);

  let revision = 0;
  function render(traces, layout) {
    const current = ++revision;
    if (!traces.length) {
      discardPlots(figure);
      target.hidden = true;
      status.hidden = false;
      status.textContent = 'No data for this selection.';
      return;
    }
    target.hidden = false;
    status.hidden = plottedNodes.has(target);
    status.textContent = 'Loading chart…';
    loadPlotly().then(plotly => {
      if (current !== revision || !figure.isConnected || figure.closest('[hidden]')) return;
      const themeFont = getComputedStyle(figure).getPropertyValue('--tc-font-family').trim();
      plottedNodes.add(target);
      return plotly.react(target, traces, {
        paper_bgcolor: pitch ? '#142431' : '#101e2b', plot_bgcolor: 'transparent',
        font: {family: themeFont, color: '#dce8ef', size: 12},
        hoverlabel: {bgcolor: '#101e2b', bordercolor: '#66818c', font: {color: '#fff'}},
        margin: {l: 54, r: 20, t: 16, b: 49}, ...layout,
      }, {
        responsive: true, displaylogo: false, scrollZoom: false,
        modeBarButtons: [['toImage']],
        toImageButtonOptions: {filename: 'tacticore-' + title.toLowerCase().replace(/[^a-z0-9]+/g, '-')},
      }).then(() => {
        if (current === revision) status.hidden = true;
      });
    }).catch(() => {
      if (current !== revision || !figure.isConnected) return;
      discardPlots(figure);
      target.hidden = true;
      status.hidden = false;
      status.textContent = 'Plotly could not load. ';
      const retry = document.createElement('button');
      retry.type = 'button';
      retry.textContent = 'Retry chart';
      retry.addEventListener('click', () => render(traces, layout), {once: true});
      status.append(retry);
    });
  }
  return {figure, render};
}

const pitchThirds = ['Defensive', 'Middle', 'Attacking'];
const pitchChannels = ['Left', 'Central', 'Right'];

function drawPitchHeatmap(plot, zones) {
  const centers = [.5, 1.5, 2.5];
  const counts = pitchChannels.map((_, index) => zones.slice(3 * index, 3 * index + 3));
  const labels = pitchChannels.map(channel => pitchThirds.map(third =>
    third + ' third · ' + channel.toLowerCase() + ' channel'
  ));
  const whiteLine = {color: 'rgba(224,247,236,.72)', width: 1};
  const mark = (type, x0, x1, y0, y1) => ({type, x0, x1, y0, y1, line: whiteLine, layer: 'above'});
  plot.render([{
    type: 'heatmap', x: centers, y: centers, z: counts, customdata: labels,
    zmin: 0, zmax: Math.max(...zones), xgap: 1, ygap: 1, showscale: false,
    colorscale: [[0, '#15352d'], [.28, '#206041'], [.65, '#8a641e'], [1, '#ad6819']],
    texttemplate: '%{z:,d}', textfont: {color: '#ffffff', size: 13},
    hovertemplate: '%{customdata}<br>%{z:,d} actions<extra></extra>',
  }], {
    margin: {l: 3, r: 3, t: 5, b: 28},
    xaxis: {range: [0, 3], tickvals: centers, ticktext: pitchThirds, fixedrange: true, showgrid: false},
    yaxis: {range: [3, 0], visible: false, fixedrange: true},
    shapes: [
      mark('rect', .06, 2.94, .1, 2.9), mark('line', 1.5, 1.5, .1, 2.9),
      mark('circle', 1.23, 1.77, 1.02, 1.98),
      mark('rect', .06, .48, .69, 2.31), mark('rect', 2.52, 2.94, .69, 2.31),
    ],
  });
}

function businessBar(plot, entries, rate = false) {
  const sorted = [...entries].sort((a, b) => a.value - b.value || b.name.localeCompare(a.name));
  plot.figure.style.setProperty('--tc-chart-min-height', Math.max(225, sorted.length * 24 + 51) + 'px');
  plot.render(sorted.length ? [{
    type: 'bar', orientation: 'h',
    y: sorted.map(entry => entry.name), x: sorted.map(entry => entry.value),
    customdata: sorted.map(entry => entry.details),
    texttemplate: rate ? '%{x:.2f}%' : '%{x:,d}',
    textposition: 'outside', textfont: {size: 10}, cliponaxis: false,
    marker: {color: rate ? '#ffb678' : '#bafd43'},
    hovertemplate: rate
      ? '%{y}<br>%{x:.2f}% missing xG<br>%{customdata[0]:,d} of %{customdata[1]:,d} eligible shots<extra></extra>'
      : '%{y}<br>%{x:,d} matches with events<br>%{customdata:,d} flagged for low event counts<extra></extra>',
  }] : [], {
    margin: {l: 10, r: 47, t: 12, b: 37},
    xaxis: {rangemode: 'tozero', gridcolor: '#314553', zeroline: false, ticksuffix: rate ? '%' : '',
      tickformat: rate ? '.2~f' : '~s'},
    yaxis: {automargin: true, type: 'category', fixedrange: true, tickfont: {size: 11}},
  });
}

function teamResultsScatter(plot, rows, columns, selectedTeam = '') {
  const indices = Object.fromEntries(columns.map((name, index) => [name, index]));
  const names = rows.map(row => row[indices.Team]);
  const passes = rows.map(row => row[indices['Pass accuracy %']]);
  const points = rows.map(row => row[indices['Points per match']]);
  const matches = rows.map(row => row[indices.Matches]);
  const colors = names.map(name => selectedTeam && name === selectedTeam ? '#ffffff' : '#bafd43');
  const sizes = names.map(name => selectedTeam && name === selectedTeam ? 16 : 10);
  const traces = rows.length ? [{
    type: 'scatter', mode: 'markers', text: names, x: passes, y: points, customdata: matches,
    marker: {size: sizes, color: colors, opacity: .92, line: {color: '#223716', width: 1.5}},
    hovertemplate: '%{text}<br>%{x:.1f}% pass accuracy<br>%{y:.2f} points per match<br>%{customdata:,d} matches<extra></extra>',
  }] : [];
  plot.render(traces, {
    xaxis: {title: {text: 'Pass accuracy'}, ticksuffix: '%', gridcolor: '#314553', automargin: true},
    yaxis: {title: {text: 'Points per match'}, gridcolor: '#314553', automargin: true, range: [0, 3.08]},
  });
}

function drawShotMap(plot, shots, selectedIdx = 0) {
  const line = {color: 'rgba(224,247,236,.55)', width: 1.2};
  const box = (x0, x1, y0, y1) => ({type: 'rect', x0, x1, y0, y1, line, layer: 'below'});
  const goals = shots.filter(s => s.result === 'Goal');
  const other = shots.filter(s => s.result !== 'Goal');
  const sel = shots[selectedIdx];
  const traces = [];
  if (other.length) {
    traces.push({
      type: 'scatter', mode: 'markers', name: 'Shot',
      x: other.map(s => s.x), y: other.map(s => s.y),
      text: other.map(s => `${s.minute}' ${s.player} (${s.team})<br>${s.result} · xG ${s.xg ?? '—'}`),
      marker: {size: other.map(s => Number.isFinite(s.xg) ? Math.max(8, Math.min(20, s.xg * 34 + 7)) : 8), color: '#71c8ff', opacity: .82, line: {color: '#0b1824', width: 1}},
      hovertemplate: '%{text}<extra></extra>',
    });
  }
  if (goals.length) {
    traces.push({
      type: 'scatter', mode: 'markers', name: 'Goal',
      x: goals.map(s => s.x), y: goals.map(s => s.y),
      text: goals.map(s => `${s.minute}' ${s.player} (${s.team})<br>GOAL · xG ${s.xg ?? '—'}`),
      marker: {size: 16, symbol: 'star', color: '#bafd43', line: {color: '#0b1824', width: 1.5}},
      hovertemplate: '%{text}<extra></extra>',
    });
  }
  if (sel && Number.isFinite(sel.x) && Number.isFinite(sel.y)) {
    traces.push({
      type: 'scatter', mode: 'markers', name: 'Selected',
      x: [sel.x], y: [sel.y],
      text: [`${sel.minute}' ${sel.player} (${sel.result})`],
      marker: {size: 24, color: 'rgba(255,255,255,0)', line: {color: '#ffffff', width: 2.5}},
      hovertemplate: '%{text}<extra></extra>',
    });
  }
  plot.render(traces, {
    margin: {l: 12, r: 12, t: 12, b: 12},
    showlegend: false,
    xaxis: {range: [48, 102], visible: false, fixedrange: true},
    yaxis: {range: [0, 100], visible: false, fixedrange: true, scaleanchor: 'x', scaleratio: .68},
    shapes: [
      box(50, 100, 0, 100),
      box(83, 100, 21.1, 78.9),
      box(94.2, 100, 36.8, 63.2),
      {type: 'rect', x0: 100, x1: 101.6, y0: 45.2, y1: 54.8, line: {color: '#bafd43', width: 2}, layer: 'below'},
      {type: 'circle', x0: 88.2, x1: 88.8, y0: 49.7, y1: 50.3, fillcolor: 'rgba(224,247,236,.7)', line: {width: 0}},
    ],
  });
}

function patternLiftBar(plot, rows) {
  const sorted = rows.filter(row => Number.isFinite(row[4])).sort((a, b) => a[4] - b[4]).slice(-12);
  plot.figure.style.setProperty('--tc-chart-min-height', Math.max(240, sorted.length * 26 + 48) + 'px');
  plot.render(sorted.length ? [{
    type: 'bar', orientation: 'h',
    y: sorted.map(r => `[L${r[1]}] ${r[0]}`),
    x: sorted.map(r => r[4]),
    customdata: sorted.map(r => [r[3], r[2]]),
    texttemplate: '%{x:.2f}x',
    textposition: 'outside', textfont: {size: 10}, cliponaxis: false,
    marker: {color: sorted.map(r => r[1] === 4 ? '#bafd43' : r[1] === 3 ? '#71c8ff' : '#ffc571')},
    hovertemplate: '%{y}<br>Shot lift: %{x:.2f}x<br>Next-shot rate: %{customdata[0]:.1f}% · %{customdata[1]:,d} windows<extra></extra>',
  }] : [], {
    margin: {l: 10, r: 47, t: 12, b: 37},
    xaxis: {title: {text: 'Shot lift (vs baseline)'}, rangemode: 'tozero', gridcolor: '#314553', zeroline: false},
    yaxis: {automargin: true, type: 'category', fixedrange: true, tickfont: {size: 11}},
  });
}

function drawXtGrid(plot, rows) {
  const z = Array.from({length: 12}, () => Array(16).fill(null));
  for (const [gx, gy, xt] of rows) {
    if (gy >= 0 && gy < 12 && gx >= 0 && gx < 16) z[gy][gx] = xt;
  }
  const line = {color: 'rgba(224,247,236,.58)', width: 1.1};
  const mark = (type, x0, x1, y0, y1) => ({type, x0, x1, y0, y1, line, layer: 'above'});
  plot.render(rows.length ? [{
    type: 'heatmap', z,
    x: Array.from({length: 16}, (_, i) => i + .5),
    y: Array.from({length: 12}, (_, i) => i + .5),
    xgap: 1, ygap: 1, showscale: false,
    colorscale: [[0, '#10212d'], [.25, '#194a44'], [.55, '#688f24'], [.85, '#bafd43'], [1, '#fff36b']],
    hovertemplate: 'Zone (%{x:.0f}, %{y:.0f})<br>xT value: %{z:.4f}<extra></extra>',
  }] : [], {
    margin: {l: 8, r: 8, t: 10, b: 22},
    xaxis: {range: [0, 16], visible: false, fixedrange: true},
    yaxis: {range: [0, 12], visible: false, fixedrange: true, scaleanchor: 'x', scaleratio: 1},
    shapes: [
      mark('rect', 0, 16, 0, 12),
      mark('line', 8, 8, 0, 12),
      mark('circle', 6.5, 9.5, 4.5, 7.5),
      mark('rect', 0, 2.6, 2.5, 9.5),
      mark('rect', 13.4, 16, 2.5, 9.5),
    ],
  });
}

function drawTeamProfileBars(plot, teamRow, leagueRows, columns) {
  if (!teamRow || !leagueRows.length) { plot.render([], {}); return; }
  const idx = Object.fromEntries(columns.map((c, i) => [c, i]));
  const metrics = [
    ['Points / match', idx['Points per match']],
    ['Pass accuracy %', idx['Pass accuracy %']],
    ['Progressive passes', idx['Progressive passes']],
    ['Recorded xG', idx['Recorded xG']],
    ['Positive xT / match', idx['Positive xT / match']],
  ].filter(([, col]) => col !== undefined);

  const labels = [], teamPct = [], avgPct = [], teamRaw = [], avgRaw = [];
  for (const [label, col] of metrics) {
    const vals = leagueRows.map(r => r[col]).filter(Number.isFinite);
    const tv = teamRow[col];
    if (!vals.length || !Number.isFinite(tv)) continue;
    const maxV = Math.max(...vals) || 1;
    const avgV = vals.reduce((a, b) => a + b, 0) / vals.length;
    labels.push(label);
    teamPct.push(Math.round((tv / maxV) * 100));
    avgPct.push(Math.round((avgV / maxV) * 100));
    teamRaw.push(tv);
    avgRaw.push(Number(avgV.toFixed(2)));
  }
  plot.render(labels.length ? [
    {
      type: 'bar', name: teamRow[idx.Team], orientation: 'h', y: labels, x: teamPct,
      customdata: teamRaw, marker: {color: '#bafd43'},
      hovertemplate: '%{y}: %{customdata} (%{x}% of league max)<extra>' + teamRow[idx.Team] + '</extra>',
    },
    {
      type: 'bar', name: 'League avg', orientation: 'h', y: labels, x: avgPct,
      customdata: avgRaw, marker: {color: '#71c8ff', opacity: .75},
      hovertemplate: '%{y}: %{customdata} (%{x}% of league max)<extra>League avg</extra>',
    },
  ] : [], {
    barmode: 'group', margin: {l: 10, r: 24, t: 18, b: 32},
    legend: {orientation: 'h', y: 1.12, font: {size: 11}},
    xaxis: {range: [0, 105], ticksuffix: '%', gridcolor: '#314553', zeroline: false},
    yaxis: {automargin: true, type: 'category', fixedrange: true, tickfont: {size: 11}},
  });
}
