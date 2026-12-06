const moduleRoutes = ['players', 'tactics', 'patterns', 'scouting', 'replay', 'quality', 'clubs'];
const pageTitles = {
  analytics: 'Analytics', data: 'Data', projects: 'Projects', settings: 'Settings',
  players: 'Player Intelligence', tactics: 'Tactical Lab', patterns: 'Pattern Discovery',
  scouting: 'Scouting Center', replay: 'Replay Lab', quality: 'Big Data Lab', clubs: 'Club Explorer',
};
const settingsDefaults = {
  name: '', role: 'Analyst', accent: 'lime', theme: 'stadium', density: 'comfortable',
  motion: 'normal', deadzone: 0.6, invertY: false,
};
const accents = {lime: '#bafd43', blue: '#71c8ff', amber: '#ffc571', violet: '#d6a9ff'};
let sportsBadgeUrls = {};

function badgeFallback(image) {
  const frame = image.closest('.tc-sports-badge');
  if (!frame) return;
  image.remove();
  frame.classList.add('tc-sports-badge-initials');
}

function badgeLabel(category, label) {
  if (!label || label === '—') return document.createTextNode('—');
  const name = document.createElement('span');
  name.className = 'tc-badge-label';
  const frame = document.createElement('span');
  frame.className = 'tc-sports-badge tc-sports-badge-initials';
  frame.setAttribute('aria-hidden', 'true');
  const words = label.match(/[\p{L}\p{N}]+/gu) || [label];
  const initials = words.length === 1 ? words[0].slice(0, 3) : words.slice(0, 3).map(word => word[0]).join('');
  frame.dataset.initials = initials.toUpperCase();
  const sources = sportsBadgeUrls[category];
  if (sources && Object.hasOwn(sources, label)) {
    const image = document.createElement('img');
    image.alt = '';
    image.decoding = 'async';
    image.loading = 'lazy';
    image.addEventListener('error', () => badgeFallback(image), {once: true});
    image.src = sources[label];
    frame.classList.remove('tc-sports-badge-initials');
    frame.append(image);
  }
  name.append(frame, document.createTextNode(label));
  return name;
}

function badgeCredit() {
  const credit = document.createElement('p');
  credit.className = 'tc-artwork-credit';
  const source = document.createElement('a');
  source.href = 'https://www.thesportsdb.com/';
  source.target = '_blank';
  source.rel = 'noopener noreferrer';
  source.textContent = 'TheSportsDB';
  credit.append('Badge artwork via ', source);
  return credit;
}

function sportsLabels(parts) {
  const label = document.createElement('span');
  label.className = 'tc-sports-labels';
  parts.forEach((part, index) => {
    if (index) label.append(' ');
    label.append(Array.isArray(part) ? badgeLabel(...part) : part);
  });
  return label;
}

const choiceBadges = new WeakMap();
function choiceLabel(option) {
  const parts = choiceBadges.get(option);
  return parts ? sportsLabels(parts) : document.createTextNode(option.label);
}

function makeWorkspace(wrapper, data, openProfileDialog) {
  const workspace = wrapper.querySelector('.tc-workspace');
  const stage = wrapper.querySelector('.tc-stage');
  const main = workspace.querySelector('.tc-work-main');
  const brand = wrapper.querySelector('.tc-brand');
  const tables = data?.workspace?.tables || {};
  const calendarCompetitions = new Set((data?.profiles?.calendarCompetitions || []).flatMap(code =>
    [code, code.toUpperCase(), data.profiles.competitions[code]].filter(Boolean)));
  const numberFormat = new Intl.NumberFormat('en-US', {maximumFractionDigits: 3});
  const collator = new Intl.Collator('en', {numeric: true, sensitivity: 'base'});
  let preferences = {...settingsDefaults};
  try {
    preferences = {...preferences, ...JSON.parse(localStorage.getItem('tacticore.preferences') || '{}')};
  } catch {}

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function action(label, handler, type = 'button') {
    const button = element('button', label);
    button.type = type;
    if (handler) button.addEventListener('click', handler);
    return button;
  }

  function link(route, title, className) {
    const anchor = element('a', title, className);
    anchor.href = '?page=' + route;
    anchor.dataset.route = route;
    return anchor;
  }

  const moduleIcons = {
    players: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="8" r="4"/><path d="M5 20c0-3.8 3.1-6 7-6s7 2.2 7 6"/></svg>',
    tactics: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="4" width="18" height="16" rx="2"/><line x1="12" y1="4" x2="12" y2="20"/><circle cx="12" cy="12" r="2.5"/></svg>',
    patterns: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="5" cy="12" r="2.5"/><circle cx="12" cy="6" r="2.5"/><circle cx="19" cy="12" r="2.5"/><path d="M7.2 10.7L10 7.7M14 7.7l2.8 3"/></svg>',
    scouting: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="11" cy="11" r="6"/><line x1="20" y1="20" x2="15.5" y2="15.5"/></svg>',
    replay: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><polygon points="10,8 16,12 10,16" fill="currentColor" stroke="none"/></svg>',
    quality: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/></svg>',
    clubs: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3l7 3v5c0 5-3 8.5-7 10-4-1.5-7-5-7-10V6l7-3z"/></svg>',
  };

  function card(route, title, description) {
    const anchor = link(route, undefined, 'tc-work-card');
    const head = element('div', undefined, 'tc-work-card-head');
    if (moduleIcons[route]) {
      const icon = element('span', undefined, 'tc-work-card-icon');
      icon.setAttribute('aria-hidden', 'true');
      icon.innerHTML = moduleIcons[route];
      head.append(icon);
    }
    head.append(element('h2', title));
    anchor.append(head, element('p', description));
    return anchor;
  }

  function heading(title, description) {
    const header = element('header', undefined, 'tc-work-heading');
    header.append(element('h1', title));
    if (description) header.append(element('p', description));
    return header;
  }

  function field(label, input, className) {
    const wrapper = element('label', undefined, 'tc-work-field' + (className ? ' ' + className : ''));
    wrapper.append(element('span', label), input);
    return wrapper;
  }

  function choices(options, current, category) {
    const select = element('select');
    setChoices(select, options, current, category);
    return select;
  }

  function setChoices(select, options, current, category) {
    const rich = category || select.classList.contains('tc-sports-select') || options.some(option => option[2]);
    const children = [];
    if (rich && CSS.supports('appearance', 'base-select')) {
      if (!select.classList.contains('tc-sports-select')) {
        select.classList.add('tc-sports-select');
        // selectedcontent clones the option's image and its event listener is not copied.
        select.addEventListener('error', event => {
          if (event.target instanceof HTMLImageElement) badgeFallback(event.target);
        }, true);
      }
      const face = select.querySelector(':scope > button') || element('button');
      face.type = 'button';
      if (!face.firstElementChild) face.append(element('selectedcontent'));
      children.push(face);
    }
    for (const [value, label, parts] of options) {
      const option = element('option', label);
      option.value = value;
      const badges = parts || (category && value ? [[category, label]] : null);
      if (badges) {
        choiceBadges.set(option, badges);
        if (children[0]?.matches('button')) {
          option.setAttribute('aria-label', label);
          option.replaceChildren(choiceLabel(option));
        }
      }
      children.push(option);
    }
    select.replaceChildren(...children);
    if (current !== undefined) select.value = current;
  }

  function matchBadges(label) {
    const match = /^(.+) vs (.+) (\(\d{4}-\d{2}-\d{2}\))$/.exec(label);
    return match ? [['teams', match[1]], 'vs', ['teams', match[2]], match[3]] : null;
  }

  function display(value) {
    if (value === null || value === undefined) return '—';
    return typeof value === 'number' ? numberFormat.format(value) : String(value);
  }

  function pitchHeatmap(zones) {
    const section = element('section', undefined, 'tc-profile-section');
    section.append(element('h3', 'Player heatmap'));
    if (!zones?.some(Boolean)) {
      section.append(element('p', 'No recorded locations for this team, competition, and season.', 'tc-work-note'));
      return section;
    }
    const plot = createPlot('Player action locations', {pitch:true});
    const details = element('details', undefined, 'tc-pitch-data');
    const list = element('ul');
    for (const [index, count] of zones.entries()) {
      const label = pitchThirds[index % 3] + ' third · ' + pitchChannels[Math.floor(index / 3)] + ' channel';
      list.append(element('li', label + ' · ' + display(count)));
    }
    details.append(element('summary', 'Zone counts'), list);
    const total = zones.reduce((count, value) => count + value, 0);
    section.append(element('p', 'Attack →', 'tc-pitch-direction'), plot.figure,
      element('p', display(total) + ' recorded actions with pitch locations.', 'tc-work-note'), details);
    drawPitchHeatmap(plot, zones);
    return section;
  }

  function isSplitSeason(value, competition) {
    // A calendar-year tournament can share a code with a split season (e.g. 2021).
    return !calendarCompetitions.has(competition) && /^\d{4}$/.test(value) &&
      (Number(value.slice(0, 2)) + 1) % 100 === Number(value.slice(2));
  }

  function seasonOptions(values) {
    return [...new Set(values.filter(value => isSplitSeason(value)))]
      .map(value => [value, '20' + value.slice(0, 2) + '/' + value.slice(2)])
      .sort((a, b) => collator.compare(b[1], a[1]));
  }

  function chartCard(title, description) {
    const panel = element('section', undefined, 'tc-work-panel tc-chart-card');
    const plot = createPlot(title);
    panel.append(element('h3', title), element('p', description, 'tc-work-note'), plot.figure);
    return {panel, plot};
  }

  function coverageCharts() {
    const info = tables.quality;
    if (!info?.rows?.length) return null;
    const selectable = info.rows.filter(([competition, season]) => isSplitSeason(season, competition));
    const selected = choices([['', 'All seasons'], ...seasonOptions(selectable.map(row => row[1]))]);
    const section = element('section', undefined, 'tc-business-charts');
    const header = element('header', undefined, 'tc-chart-header');
    header.append(element('h2', 'Coverage and data quality'), field('Season', selected));
    const coverage = chartCard('Matches with event data', 'Includes matches flagged for low event counts.');
    const quality = chartCard('Shots missing xG', 'Share of eligible shots without an expected goals value.');
    const charts = element('div', undefined, 'tc-chart-grid');
    charts.append(coverage.panel, quality.panel);
    section.append(header, charts, element('p', 'Source: competition-season data quality mart.', 'tc-work-note'));

    function update() {
      const totals = new Map();
      for (const [competition, season, matches, flagged, shots, missing] of selected.value ? selectable : info.rows) {
        if (selected.value && season !== selected.value) continue;
        const counts = totals.get(competition) || {matches: 0, flagged: 0, shots: 0, missing: 0};
        counts.matches += matches;
        counts.flagged += flagged;
        if (shots > 0 && missing !== null) {
          counts.shots += shots;
          counts.missing += missing;
        }
        totals.set(competition, counts);
      }
      const groups = Array.from(totals);
      businessBar(coverage.plot, groups.map(([name, counts]) => ({
        name, value: counts.matches, details: counts.flagged,
      })));
      businessBar(quality.plot, groups.filter(([,counts]) => counts.shots > 0).map(([name, counts]) => ({
        name, value: 100 * counts.missing / counts.shots, details: [counts.missing, counts.shots],
      })), true);
    }
    selected.addEventListener('change', update);
    update();
    return section;
  }

  function teamPerformanceChart(info) {
    if (!info?.rows?.length) return null;
    const indices = Object.fromEntries(info.columns.map((name, index) => [name, index]));
    const rows = info.rows.filter(row => isSplitSeason(row[indices.Season], row[indices.Competition]) &&
      Number.isFinite(row[indices['Pass accuracy %']]) &&
      Number.isFinite(row[indices['Points per match']]));
    if (!rows.length) return null;
    const competitions = [...new Set(rows.map(row => row[indices.Competition]))].sort(collator.compare);
    const competition = choices(competitions.map(value => [value,value]),
      competitions.includes('Premier League') ? 'Premier League' : competitions[0], 'competitions');
    const season = choices([]);
    const inspectTeam = choices([['', 'All teams']]);
    const {panel, plot} = chartCard('Points per match vs pass accuracy',
      'Compare teams within a competition and season. Use Inspect team with a controller or hover points.');
    const filters = element('div', undefined, 'tc-work-toolbar tc-chart-filters');
    filters.append(field('Chart competition', competition), field('Chart season', season), field('Inspect team', inspectTeam));
    const teamReadout = element('p', '', 'tc-work-note tc-team-readout');
    const profilePlot = createPlot('Team vs league average');
    const standingsWrap = element('div', undefined, 'tc-standings-wrap');
    panel.insertBefore(filters, plot.figure);
    panel.append(teamReadout, profilePlot.figure, standingsWrap);
    panel.classList.add('tc-business-charts');

    function drawPlot() {
      const subset = rows.filter(row => row[indices.Competition] === competition.value &&
        row[indices.Season] === season.value);
      teamResultsScatter(plot, subset, info.columns, inspectTeam.value);
      const hit = inspectTeam.value ? subset.find(r => r[indices.Team] === inspectTeam.value) : null;
      const focusRow = hit || [...subset].sort((a, b) => (b[indices['Points per match']] || 0) - (a[indices['Points per match']] || 0))[0];
      drawTeamProfileBars(profilePlot, focusRow, subset, info.columns);
      if (hit) {
        teamReadout.replaceChildren(badgeLabel('teams', hit[indices.Team]),
          ` · ${hit[indices.Matches]} matches · ${hit[indices['Points per match']]} pts/match · ${hit[indices['Pass accuracy %']]}% pass accuracy · ${hit[indices['Recorded xG']] ?? '—'} xG · ${hit[indices['Positive xT / match']] ?? '—'} xT/match`);
      } else {
        teamReadout.replaceChildren();
        if (focusRow) teamReadout.append(`${subset.length} teams shown. Profile below compares `,
          badgeLabel('teams', focusRow[indices.Team]), ' vs league average.');
      }
      const ranked = [...subset].sort((a, b) => (b[indices['Points per match']] || 0) - (a[indices['Points per match']] || 0));
      const tbl = element('table', undefined, 'tc-standings-table');
      const thead = element('thead');
      const hrow = element('tr');
      for (const h of ['#', 'Team', 'MP', 'Pts/M', 'Pass %', 'xG', 'xT/M']) hrow.append(element('th', h));
      thead.append(hrow);
      const tbody = element('tbody');
      ranked.slice(0, 10).forEach((r, i) => {
        const tr = element('tr');
        if (inspectTeam.value && r[indices.Team] === inspectTeam.value) tr.className = 'tc-standings-active';
        const team = element('td');
        team.append(badgeLabel('teams', r[indices.Team]));
        tr.append(
          element('td', String(i + 1)),
          team,
          element('td', display(r[indices.Matches])),
          element('td', display(r[indices['Points per match']])),
          element('td', display(r[indices['Pass accuracy %']])),
          element('td', display(r[indices['Recorded xG']])),
          element('td', display(r[indices['Positive xT / match']]))
        );
        tbody.append(tr);
      });
      tbl.append(thead, tbody);
      const title = element('h3');
      title.append(sportsLabels(['Top 10 ·', ['competitions', competition.value], `(${season.selectedOptions[0].label})`]));
      standingsWrap.replaceChildren(title, tbl);
    }
    function update() {
      const subset = rows.filter(row => row[indices.Competition] === competition.value &&
        row[indices.Season] === season.value);
      const teams = [...new Set(subset.map(r => r[indices.Team]))].sort(collator.compare);
      const prev = inspectTeam.value;
      setChoices(inspectTeam, [['', 'All teams'], ...teams.map(t => [t, t])],
        teams.includes(prev) ? prev : '', 'teams');
      drawPlot();
    }
    function updateSeasons() {
      const available = rows.filter(row => row[indices.Competition] === competition.value);
      setChoices(season, seasonOptions(available.map(row => row[indices.Season])));
      update();
    }
    competition.addEventListener('change', updateSeasons);
    season.addEventListener('change', update);
    inspectTeam.addEventListener('change', drawPlot);
    updateSeasons();
    return panel;
  }

  function replayMapPanel(info) {
    if (!info?.rows?.length || !info?.shotMeta?.length) return null;
    const matches = [...new Set(info.rows.map(r => r[0]))];
    const matchSel = choices(matches.map(m => [m, m, matchBadges(m)]), matches[0]);
    const momentSel = choices([]);
    const panel = element('section', undefined, 'tc-work-panel tc-business-charts');
    panel.append(element('h2', 'Shot map & moment details'),
      element('p', 'Pitch location, assist source, and play pattern for each shot in the selected match.', 'tc-work-note'));
    const toolbar = element('div', undefined, 'tc-work-toolbar tc-chart-filters');
    toolbar.append(field('Match', matchSel), field('Shot moment', momentSel));
    const plot = createPlot('Match shot map', {pitch: true});
    const metaBox = element('div', undefined, 'tc-shot-meta');
    panel.append(toolbar, plot.figure, metaBox);

    let matchShots = [];
    function drawMoment() {
      const idx = Math.max(0, Number(momentSel.value) || 0);
      drawShotMap(plot, matchShots, idx);
      const s = matchShots[idx];
      if (!s) { metaBox.replaceChildren(); return; }
      const chips = [
        ['Player', `${s.player} (${s.team})`],
        ['Minute', `${s.minute}' · ${s.period}`],
        ['Result', `${s.result} (xG ${s.xg ?? '—'})`],
        ['Location', s.x !== null && s.y !== null ? `x: ${s.x}, y: ${s.y} (${s.dist ?? '—'} m)` : '—'],
        ['Zone', s.zone],
        ['Play pattern', s.pattern],
        ['Assist', s.assist],
        ['Pre-shot sequence', s.seq || '—'],
      ];
      metaBox.replaceChildren(...chips.map(([k, v]) => {
        const card = element('div', undefined, 'tc-shot-chip');
        const detail = element('strong', String(v));
        if (k === 'Player') detail.replaceChildren(sportsLabels([s.player + ' ·', ['teams', s.team]]));
        card.append(element('span', k), detail);
        return card;
      }));
    }
    function updateMatch() {
      matchShots = [];
      info.rows.forEach((r, i) => {
        if (r[0] !== matchSel.value) return;
        const m = info.shotMeta[i] || [];
        matchShots.push({
          minute: r[4], period: r[3], team: r[5], player: r[6], result: r[7], xg: r[8],
          x: m[0], y: m[1], zone: m[2] || '—', pattern: m[3] || '—', assist: m[4] || '—', dist: m[5], seq: m[6] || '—',
        });
      });
      setChoices(momentSel, matchShots.map((s, idx) => [String(idx), `${s.minute}' ${s.player} (${s.result})`,
        [`${s.minute}'`, ['teams', s.team], `${s.player} (${s.result})`]]));
      drawMoment();
    }
    matchSel.addEventListener('change', updateMatch);
    momentSel.addEventListener('change', drawMoment);
    updateMatch();
    return panel;
  }

  function exportCsv(title, columns, rows) {
    const escape = value => {
      const raw = value === null ? '' : String(value);
      const safe = typeof value === 'string' && /^[=+@\-\t\r]/.test(raw) ? "'" + raw : raw;
      return '"' + safe.replaceAll('"', '""') + '"';
    };
    const csv = [columns, ...rows].map(row => row.map(escape).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['\ufeff', csv], {type: 'text/csv;charset=utf-8'}));
    const download = element('a');
    download.href = url;
    download.download = 'tacticore-' + title + '.csv';
    download.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function tablePage(route, info) {
    const panel = element('section', undefined, 'tc-work-panel');
    const inventory = route === 'data';
    if (inventory) panel.classList.add('tc-inventory');
    if (!info?.rows?.length) {
      panel.append(element('p', 'No rows are available from the local dataset.', 'tc-work-note'));
      return panel;
    }
    const {columns, filters, rows} = info;
    const playerColumn = columns.indexOf('Player');
    const competitionColumn = columns.indexOf('Competition');
    const seasonColumn = columns.indexOf('Season');
    const profileKeys = new Map(
      (info.profileKeys || []).map((key, index) => [rows[index], key]).filter(([, key]) => key)
    );
    const badgeColumns = columns.map(column =>
      column === 'Team' ? 'teams' : column === 'Competition' ? 'competitions' : null
    );
    const toolbar = element('div', undefined, 'tc-work-toolbar');
    const search = element('input');
    search.type = 'search';
    search.placeholder = inventory ? 'Dataset name or path' : 'Search rows';
    toolbar.append(field('Search', search, 'tc-work-search'));
    const selectors = filters.map(label => {
      const index = columns.indexOf(label);
      const values = [...new Set(rows.map(row => row[index]).filter(value => value !== null))]
        .map(String).sort((a, b) => collator.compare(a, b));
      const options = label === 'Season'
        ? seasonOptions(rows.filter(row => isSplitSeason(row[index], row[competitionColumn])).map(row => row[index]))
        : values.map(value => [value, value, label === 'Match' ? matchBadges(value) : null]);
      const select = choices([['', 'All'], ...options], undefined, badgeColumns[index]);
      toolbar.append(field(label, select));
      return [index, select];
    });
    const download = action('Download CSV', () => exportCsv(route, columns, filtered));
    toolbar.append(download);
    const scroll = element('div', undefined, 'tc-work-table-wrap');
    const table = element('table', undefined, 'tc-work-table');
    const thead = element('thead');
    const headerRow = element('tr');
    const tbody = element('tbody');
    const headers = columns.map((column, index) => {
      const th = element('th');
      th.scope = 'col';
      if (inventory && index >= 2) th.className = 'tc-numeric';
      th.append(action(column, () => {
        direction = sortColumn === index ? -direction : 1;
        sortColumn = index;
        repaginate();
      }));
      headerRow.append(th);
      return th;
    });
    thead.append(headerRow);
    table.append(thead, tbody);
    scroll.append(table);
    const pager = element('div', undefined, 'tc-work-pager');
    const count = element('span', undefined, 'tc-work-note');
    count.setAttribute('role', 'status');
    const pagingButtons = element('div');
    const previous = action('Previous', () => { current--; drawRows(); });
    const next = action('Next', () => { current++; drawRows(); });
    pagingButtons.append(previous, next);
    pager.append(count, pagingButtons);
    panel.append(toolbar, scroll, pager);
    const credit = badgeCredit();
    credit.hidden = true;
    panel.append(credit);
    if (info.sources?.length) panel.append(element('p', 'Sources · ' + info.sources.join(' · '), 'tc-work-note'));

    const pageSize = 15;
    let current = 0;
    let sortColumn = -1;
    let direction = 1;
    let filtered = rows;
    function repaginate() {
      const needle = search.value.trim().toLowerCase();
      filtered = rows.filter(row =>
        selectors.every(([index, select]) => !select.value || (String(row[index]) === select.value &&
          (index !== seasonColumn || isSplitSeason(row[index], row[competitionColumn])))) &&
        (!needle || row.some(value => String(value ?? '').toLowerCase().includes(needle)))
      );
      for (const th of headers) th.removeAttribute('aria-sort');
      if (sortColumn >= 0) {
        headers[sortColumn].setAttribute('aria-sort', direction === 1 ? 'ascending' : 'descending');
        filtered.sort((left, right) => {
          const a = left[sortColumn], b = right[sortColumn];
          if (a === null || b === null) return Number(a === null) - Number(b === null);
          return direction * (typeof a === 'number' && typeof b === 'number' ? a - b : collator.compare(String(a), String(b)));
        });
      }
      current = 0;
      drawRows();
    }
    function drawRows() {
      const start = current * pageSize;
      const entries = filtered.slice(start, start + pageSize);
      const fragment = document.createDocumentFragment();
      for (const row of entries) {
        const tr = element('tr');
        row.forEach((value, index) => {
          const cell = element('td', undefined, typeof value === 'number' ? 'tc-numeric' : '');
          const label = display(value);
          const profileKey = index === playerColumn ? profileKeys.get(row) : null;
          if (profileKey && value) {
            const player = action(label, () => directory.showPlayer(label, profileKey));
            player.className = 'tc-player-link';
            player.setAttribute('aria-haspopup', 'dialog');
            cell.append(player);
            tr.append(cell);
            return;
          }
          const seqColumn = columns.indexOf('Tactical sequence');
          if (index === seqColumn && typeof value === 'string' && value.includes('→')) {
            const chain = element('span', undefined, 'tc-seq-chain');
            value.split('→').map(s => s.trim()).forEach((step, idx) => {
              if (idx > 0) chain.append(element('span', '→', 'tc-seq-arrow'));
              chain.append(element('span', step, 'tc-seq-step'));
            });
            cell.append(chain);
            tr.append(cell);
            return;
          }
          const fixture = columns[index] === 'Match' ? matchBadges(label) : null;
          const content = badgeColumns[index]
            ? badgeLabel(badgeColumns[index], label)
            : fixture ? sportsLabels(fixture)
            : inventory && index === 1 ? element('code', label) : document.createTextNode(label);
          cell.append(content);
          tr.append(cell);
        });
        fragment.append(tr);
      }
      if (!entries.length) {
        const tr = element('tr');
        const td = element('td', inventory ? 'No datasets match this search.' : 'No rows match these filters.');
        td.colSpan = columns.length;
        tr.append(td);
        fragment.append(tr);
      }
      tbody.replaceChildren(fragment);
      credit.hidden = !tbody.querySelector('.tc-sports-badge img');
      count.textContent = entries.length ? (inventory ? 'Datasets ' : 'Rows ') + (start + 1) + '–' + (start + entries.length)
        + ' of ' + numberFormat.format(filtered.length) : inventory ? '0 datasets' : '0 rows';
      previous.disabled = current === 0;
      next.disabled = start + pageSize >= filtered.length;
      download.disabled = filtered.length === 0;
    }
    search.addEventListener('input', repaginate);
    for (const [, select] of selectors) select.addEventListener('change', repaginate);
    drawRows();
    return panel;
  }

  function applyPreferences() {
    wrapper.style.setProperty('--tc-user-accent', accents[preferences.accent] || accents.lime);
    for (const surface of [workspace, stage]) {
      surface.dataset.theme = preferences.theme;
      surface.dataset.motion = preferences.motion;
    }
    workspace.dataset.density = preferences.density;
    brand.title = preferences.name ? 'Local profile for ' + preferences.name : 'TactiCore Home';
  }

  function settingsPage() {
    const tabs = [
      ['Profile', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="8" r="4"/><path d="M5 20c0-3.8 3.1-6 7-6s7 2.2 7 6"/></svg>'],
      ['Appearance', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 0 0 18c1.5 0 2.5-1 2.5-2.2 0-.6-.2-1.1-.6-1.5-.4-.4-.6-.9-.6-1.5 0-1.2 1-2.2 2.2-2.2H17a4 4 0 0 0 4-4c0-3.6-4-6.6-9-6.6Z"/></svg>'],
      ['Data source', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/></svg>'],
      ['Controller', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="7" width="18" height="10" rx="5"/><path d="M8 10v4m-2-2h4m5-1h.01M17 13h.01"/></svg>'],
      ['Performance', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 14l4-4m-9.5 6.5a8 8 0 1 1 11 0"/></svg>'],
    ];
    const layout = element('div', undefined, 'tc-settings-layout');
    const categoryNav = element('nav', undefined, 'tc-settings-nav');
    categoryNav.setAttribute('aria-label', 'Settings categories');
    const panel = element('section', undefined, 'tc-work-panel tc-settings-panel');
    const buttons = tabs.map(([label, svg]) => {
      const btn = action('', () => show(label));
      btn.dataset.section = label;
      const ic = element('span', undefined, 'tc-settings-tab-icon');
      ic.setAttribute('aria-hidden', 'true');
      ic.innerHTML = svg;
      btn.append(ic, element('span', label));
      return btn;
    });
    categoryNav.append(...buttons);
    layout.append(categoryNav, panel);

    function save() {
      applyPreferences();
      try {
        localStorage.setItem('tacticore.preferences', JSON.stringify(preferences));
        return true;
      } catch { return false; }
    }

    function show(section) {
      buttons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.section === section)));
      const form = element('form', undefined, 'tc-settings-form');
      const title = element('h2', section);
      const controls = new Map();
      form.append(title);
      const actions = element('div', undefined, 'tc-settings-actions');
      const status = element('span');
      status.setAttribute('role', 'status');
      function add(key, label, input) {
        controls.set(key, input);
        form.append(field(label, input));
      }
      if (section === 'Profile') {
        const hero = element('div', undefined, 'tc-settings-profile-hero');
        const avatar = element('div', 'TC', 'tc-settings-avatar');
        const who = element('div', undefined, 'tc-settings-who');
        const nameDisplay = element('strong', preferences.name || 'TactiCore Analyst');
        const roleBadge = element('span', preferences.role || 'Analyst', 'tc-settings-badge');
        who.append(nameDisplay, roleBadge);
        const counters = element('div', undefined, 'tc-settings-counters');
        for (const [val, lbl] of [
          [data?.workspace?.projects?.length || 11, 'Notebooks'],
          [tables.data?.rows?.length || 0, 'Datasets'],
          [moduleRoutes.length, 'Modules'],
        ]) {
          const box = element('div');
          box.append(element('strong', display(val)), element('span', lbl));
          counters.append(box);
        }
        hero.append(avatar, who, counters);
        form.append(hero);
        const name = element('input');
        name.type = 'text';
        name.maxLength = 64;
        name.placeholder = 'Enter display name';
        name.value = preferences.name || '';
        name.addEventListener('input', () => { nameDisplay.textContent = name.value.trim() || 'TactiCore Analyst'; });
        add('name', 'Display name', name);
        const roleSel = choices([['Analyst', 'Analyst'], ['Head Coach', 'Head Coach'], ['Scout', 'Scout'], ['Data Engineer', 'Data Engineer']], preferences.role || 'Analyst');
        roleSel.addEventListener('change', () => { roleBadge.textContent = roleSel.value; });
        add('role', 'Role', roleSel);
      } else if (section === 'Appearance') {
        const themeGroup = element('div', undefined, 'tc-settings-group');
        themeGroup.append(element('span', 'Theme', 'tc-settings-label'));
        const themeGrid = element('div', undefined, 'tc-theme-grid');
        const themeButtons = [['stadium', 'Stadium', '#18342e'], ['midnight', 'Midnight', '#132842'], ['classic', 'Classic', '#2a3339']].map(([val, lbl, bg]) => {
          const b = action('', () => {
            preferences.theme = val;
            themeButtons.forEach(([v, btn]) => btn.setAttribute('aria-pressed', String(v === val)));
            status.textContent = save() ? 'Theme updated.' : 'Theme applied.';
          });
          b.className = 'tc-theme-card';
          b.setAttribute('aria-pressed', String(preferences.theme === val));
          const swatch = element('span', undefined, 'tc-theme-swatch');
          swatch.style.background = `radial-gradient(circle at 70% 20%, ${bg}, #08111b)`;
          b.append(swatch, element('strong', lbl));
          return [val, b];
        });
        themeGrid.append(...themeButtons.map(([, b]) => b));
        themeGroup.append(themeGrid);

        const accentGroup = element('div', undefined, 'tc-settings-group');
        accentGroup.append(element('span', 'Accent color', 'tc-settings-label'));
        const swatchRow = element('div', undefined, 'tc-swatch-row');
        const accentButtons = Object.entries(accents).map(([key, hex]) => {
          const b = action('', () => {
            preferences.accent = key;
            accentButtons.forEach(([k, btn]) => btn.setAttribute('aria-pressed', String(k === key)));
            status.textContent = save() ? 'Accent updated.' : 'Accent applied.';
          });
          b.className = 'tc-color-swatch';
          b.style.setProperty('--swatch', hex);
          b.setAttribute('aria-label', key);
          b.setAttribute('aria-pressed', String(preferences.accent === key));
          return [key, b];
        });
        swatchRow.append(...accentButtons.map(([, b]) => b));
        accentGroup.append(swatchRow);

        const densitySel = choices([['comfortable', 'Comfortable'], ['compact', 'Compact']], preferences.density);
        densitySel.addEventListener('change', () => {
          preferences.density = densitySel.value;
          status.textContent = save() ? 'Density updated.' : 'Density applied.';
        });
        form.append(themeGroup, accentGroup, field('Table density', densitySel));
      } else if (section === 'Controller') {
        form.append(element('p', 'PlayStation: ✕ Select · ○ Back · □ Compare · △ Tabs · L1/R1 Switch tabs · L2/R2 Page/Compare · Right Stick Scroll.', 'tc-work-note'));
        add('deadzone', 'Analog stick threshold', choices([['0.35','Sensitive'],['0.6','Standard'],['0.8','Firm']], String(preferences.deadzone)));
        const invert = element('input');
        invert.type = 'checkbox';
        invert.checked = Boolean(preferences.invertY);
        add('invertY', 'Invert vertical stick movement', invert);
      } else if (section === 'Performance') {
        add('motion', 'Interface motion', choices([['normal','Standard'],['reduced','Reduced']], preferences.motion));
        form.append(element('p', 'Dashboard pages query local Parquet marts and features via DuckDB.', 'tc-work-note'));
      } else {
        form.append(element('p', 'Active source: OpenPlay + TactiCore Parquet (DuckDB in-memory).', 'tc-work-note'));
        actions.append(action('Test data connection', () => {
          const count = tables.data?.rows?.length || 0;
          const totalRows = (tables.data?.rows || []).reduce((acc, r) => acc + (Number(r[2]) || 0), 0);
          status.textContent = count ? `${count} datasets connected (${numberFormat.format(totalRows)} total rows).` : 'No dashboard datasets could be read.';
        }), link('data', 'View datasets', 'tc-work-button'));
      }
      if (controls.size) {
        actions.append(action('Apply changes', null, 'submit'));
        actions.append(action('Reset this section', () => {
          for (const key of controls.keys()) preferences[key] = settingsDefaults[key];
          save();
          show(section);
          panel.querySelector('[role="status"]').textContent = 'Section reset.';
        }));
        form.addEventListener('submit', event => {
          event.preventDefault();
          for (const [key, input] of controls) {
            preferences[key] = input.type === 'checkbox' ? input.checked : key === 'deadzone' ? Number(input.value) : input.value.trim();
          }
          status.textContent = save() ? 'Changes saved.' : 'Changes applied for this session.';
        });
      }
      actions.append(status);
      form.append(actions);
      panel.replaceChildren(form);
    }
    show('Profile');
    return layout;
  }

  const directory = makeProfiles({data, openDialog: openProfileDialog, element, action, choices, setChoices,
    field, display, pitchHeatmap, seasonOptions, isSplitSeason});

  function render(route) {
    const content = element('div', undefined, 'tc-work-content');
    if (route === 'analytics') {
      const totals = element('div', undefined, 'tc-work-grid tc-work-totals');
      for (const [key, label] of Object.entries({records:'Records', matches:'Matches', players:'Players', teams:'Teams', competitions:'Competitions'})) {
        const metric = data?.metrics?.[key];
        if (!metric?.live) continue;
        const tile = element('div', undefined, 'tc-work-card');
        tile.append(element('strong', display(metric.value)), element('p', label));
        totals.append(tile);
      }
      const modules = element('div', undefined, 'tc-work-grid');
      const descriptions = ['Player-season profiles','Team results and passing','Consecutive action patterns','Per-90 player metrics','Match shot timelines','Coverage and missing values','Search clubs, see season squads, and compare results'];
      moduleRoutes.forEach((key, index) => modules.append(card(key, pageTitles[key], descriptions[index])));
      content.append(heading('Analytics', 'Explore team performance, coverage, and data quality.'), totals, modules);
      const business = coverageCharts();
      if (business) content.append(business);
      if (tables.analytics_findings?.rows?.length) {
        content.append(
          heading('Business Question Findings', tables.analytics_findings.description),
          tablePage('analytics_findings', tables.analytics_findings)
        );
      }
    } else if (route === 'clubs') {
      content.append(heading('Club Explorer', 'Find a club by name or country and explore its seasons.'), directory.clubExplorer());
    } else if (route === 'projects') {
      const projects = element('div', undefined, 'tc-work-projects');
      for (const [title, notebook, target] of data?.workspace?.projects || []) {
        const row = element('div', undefined, 'tc-work-panel tc-work-project');
        const copy = element('div');
        copy.append(element('h2', title), element('code', notebook));
        row.append(copy, link(target, 'View related data', 'tc-work-button'));
        projects.append(row);
      }
      if (!projects.children.length) projects.append(element('p', 'No project notebooks are available.', 'tc-work-note'));
      content.append(heading('Projects', 'Project notebooks and related dashboard views.'), projects);
    } else if (route === 'settings') {
      content.append(heading('Settings', 'Customize this browser’s TactiCore workspace.'), settingsPage());
    } else {
      const info = tables[route];
      content.append(heading(pageTitles[route], info?.description));
      if (route === 'tactics') {
        const performance = teamPerformanceChart(info);
        if (performance) content.append(performance);
        if (tables.xt_grid?.rows?.length) {
          const {panel, plot} = chartCard('Expected Threat (xT) pitch model (16×12)',
            'Goal threat value per pitch zone learned from Notebook 10 (attacking left → right).');
          panel.classList.add('tc-business-charts');
          drawXtGrid(plot, tables.xt_grid.rows);
          content.append(panel);
        }
      } else if (route === 'replay') {
        const shotMap = replayMapPanel(info);
        if (shotMap) content.append(shotMap);
      } else if (route === 'scouting') {
        const scouting = element('a', 'Open Smart Scouting and notebook similarity rankings', 'tc-work-button');
        scouting.href = '?page=analyst&section=scouting';
        content.append(scouting);
      } else if (route === 'patterns' && tables.validated_patterns?.rows?.length) {
        const {panel, plot} = chartCard('Validated tactical sequence lift (Lengths 2, 3 & 4)',
          'Top global sequences ranked by shot-creation lift over baseline.');
        panel.classList.add('tc-business-charts');
        patternLiftBar(plot, tables.validated_patterns.rows);
        content.append(panel);
      }
      content.append(tablePage(route, info));
      if (route === 'scouting' && tables.training_plans?.rows?.length) {
        content.append(
          heading('Personalized Training Plans (Notebook 11)', tables.training_plans.description),
          tablePage('training_plans', tables.training_plans)
        );
      }
      if (route === 'patterns') {
        if (tables.validated_patterns?.rows?.length) {
          content.append(
            heading('Global Validated Sequences (Lengths 2–4)', tables.validated_patterns.description),
            tablePage('validated_patterns', tables.validated_patterns)
          );
        }
        if (tables.failure_rules?.rows?.length) {
          content.append(
            heading('Validated Failure Rules', tables.failure_rules.description),
            tablePage('failure_rules', tables.failure_rules)
          );
        }
      }
    }
    main.replaceChildren(content);
    main.scrollTop = 0;
  }

  applyPreferences();
  return {workspace, main, render, preferences: () => preferences};
}
