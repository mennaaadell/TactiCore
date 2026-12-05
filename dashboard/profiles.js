function profileName(value) {
  return String(value ?? '').normalize('NFD').replace(/\p{M}/gu, '')
    .toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
}

function makeProfiles({data, openDialog, element, action, choices, setChoices, field, display, pitchHeatmap, seasonOptions, isSplitSeason}) {
  const catalog = data.profiles || {};
  const teams = catalog.teams || {};
  const competitions = catalog.competitions || {};
  const shards = new Map();

  function loadShard(type, key) {
    const path = catalog[type]?.[key];
    if (!path) return Promise.resolve(null);
    if (shards.has(path)) return shards.get(path);
    const url = new URL(path.replace(/^\//, ''), location.href);
    const request = fetch(url, {signal: AbortSignal.timeout(8000)}).then(response => {
      if (!response.ok || !response.body) throw new Error('Profile data unavailable');
      return new Response(response.body.pipeThrough(new DecompressionStream('gzip'))).json();
    }).catch(error => {
      shards.delete(path);
      throw error;
    });
    shards.set(path, request);
    return request;
  }

  function flag(country) {
    return country ? element('span', country, 'tc-country-label') : null;
  }

  function positionName(position) {
    const short = {GK:'Goalkeeper', DC:'Centre back', DL:'Left back', DR:'Right back',
      DMC:'Defensive midfield', MC:'Central midfield', AMC:'Attacking midfield', FW:'Forward',
      AML:'Left wing', AMR:'Right wing', ML:'Left midfield', MR:'Right midfield'};
    return position ? (short[position] || position.replaceAll('_', ' ')) : '—';
  }

  function statCards(labels, values) {
    const stats = element('dl', undefined, 'tc-profile-stats');
    labels.forEach((label, index) => {
      const item = element('div');
      item.append(element('dt', label), element('dd', values[index] instanceof Node ? undefined : display(values[index])));
      if (values[index] instanceof Node) item.lastChild.append(values[index]);
      stats.append(item);
    });
    return stats;
  }

  function trend(title, periods, series) {
    const plot = createPlot(title);
    plot.render(series.map(([name, numbers, color]) => ({
      type:'scatter', mode:'lines+markers', x:periods, y:numbers, name, line:{color},
      hovertemplate:'%{x}<br>%{y:,}<extra>%{fullData.name}</extra>',
    })), {
      margin:{l:55,r:20,t:10,b:42}, showlegend:series.length > 1,
      legend:{orientation:'h', y:1.14},
      xaxis:{type:'category', tickangle:periods.length > 7 ? -30 : 0},
      yaxis:{gridcolor:'#344957', rangemode:'tozero', automargin:true},
    });
    plot.figure.classList.add('tc-card-trend');
    return plot.figure;
  }

  function comparePlot(title, entries, labels, values) {
    const plot = createPlot(title);
    const colors = ['#bafd43','#71c8ff'];
    plot.render(entries.map(([name, stats], index) => ({
      type:'bar', name, x:labels, y:values(stats), marker:{color:colors[index]},
      hovertemplate:'%{x}<br>%{y:.2f}<extra>%{fullData.name}</extra>',
    })), {
      barmode:'group', xaxis:{type:'category'}, legend:{orientation:'h',y:1.18},
      yaxis:{gridcolor:'#344957', rangemode:'tozero'},
      margin:{l:41,r:16,t:30,b:43},
    });
    plot.figure.classList.add('tc-card-trend');
    return plot.figure;
  }

  function showPlayer(name, key) {
    const [pid, teamId, selectedComp, selectedSeason] = String(key).split(':');
    const shell = element('div', undefined, 'tc-expanded-profile');
    const message = element('p', 'Loading player record…', 'tc-profile-loading');
    message.setAttribute('role','status');
    shell.append(message);
    openDialog(name, [shell], 'player');
    loadShard('players', Number(pid) % catalog.buckets).then(bucket => {
      if (!shell.isConnected || !shell.closest('dialog')?.open) return;
      const player = bucket?.[pid];
      if (!player) {
        message.textContent = 'No player history is available in the project.';
        return;
      }
      renderPlayer(shell, player, [teamId, selectedComp, selectedSeason], data.portraits?.[pid], pid);
    }).catch(() => {
      message.textContent = 'Player history could not load. ';
      message.append(action('Retry', () => showPlayer(name, key)));
    });
  }

  function renderPlayer(shell, player, starting, portrait, playerId) {
    const [name, height, weight, position, , rows] = player;
    const [teamId, selectedComp, selectedSeason] = starting;
    const teamFor = id => teams[id]?.[0] || 'Team ' + id;
    const latest = [...rows].filter(row => row[4]).sort((a,b) =>
      Number(teams[b[0]]?.[2] === 'club') - Number(teams[a[0]]?.[2] === 'club') || b[4].localeCompare(a[4]))[0];
    const identity = element('section', undefined, 'tc-player-identity tc-profile-section');
    const face = element('div', undefined, 'tc-player-portrait');
    const initials = element('span', name.split(/\s+/).slice(0,2).map(word => word[0]).join(''));
    face.append(initials);
    const bio = element('div');
    const meta = element('div');
    bio.append(element('h3', 'Player details'), meta,
      element('p', 'Sources: project player dimension, lineups and season features.', 'tc-work-note'));
    const photoStatus = element('p', 'Portrait unavailable.', 'tc-work-note tc-portrait-credit');
    bio.append(photoStatus);
    const explainLink = element('a', 'View rating evidence');
    const linkParams = new URLSearchParams({page:'analyst', section:'explain', player_id:playerId});
    explainLink.href = '?' + linkParams;
    if (portrait?.image) {
      const image = element('img');
      image.alt = name;
      image.decoding = 'async';
      image.addEventListener('load', () => {
        initials.hidden = true;
        const credit = element('a', portrait.author || 'Wikimedia Commons');
        credit.href = portrait.url;
        credit.target = '_blank';
        credit.rel = 'noopener noreferrer';
        photoStatus.replaceChildren('Photo: ', credit, ' · ');
        if (portrait.licenseUrl) {
          const license = element('a', portrait.license);
          license.href = portrait.licenseUrl;
          license.target = '_blank';
          license.rel = 'noopener noreferrer';
          photoStatus.append(license);
        } else photoStatus.append(portrait.license);
        photoStatus.append(' · Resized');
      }, {once: true});
      image.addEventListener('error', () => image.remove(), {once: true});
      face.append(image);
      image.src = portrait.image;
    }
    identity.append(face,bio);

    const seasonRows = rows.filter(row => isSplitSeason(row[2], row[1]));
    const periods = seasonOptions(seasonRows.map(row => row[2])).reverse();
    const initialSeason = isSplitSeason(selectedSeason, selectedComp) && periods.some(([code]) => code === selectedSeason)
      ? selectedSeason : periods.at(-1)?.[0];
    const from = choices(periods, initialSeason);
    const to = choices(periods, from.value);
    const scope = choices([]);
    const selectors = element('div', undefined, 'tc-profile-filters tc-profile-section');
    selectors.append(field('From season',from), field('To season',to), field('Team and competition',scope));
    const report = element('div', undefined, 'tc-profile-report');
    let selectedScope = teamId && selectedComp ? teamId + ':' + selectedComp : '';
    let selectedRecord;

    function identityDetails() {
      const age = selectedRecord?.[6] == null ? null : selectedRecord[6] + ' at a recorded match';
      meta.replaceChildren(statCards(
        ['Position', 'Historical age', 'Height', 'Weight', 'Latest shirt in selection'],
        [positionName(selectedRecord?.[3] || position), age,
          height ? height + ' cm' : null, weight ? weight + ' kg' : null,
          selectedRecord?.[5] ? '#' + selectedRecord[5] : null]
      ));
    }

    function redraw() {
      discardPlots(report);
      report.replaceChildren();
      if (!periods.length) {
        identityDetails();
        report.append(element('p', 'No split-season records are available for this player.', 'tc-work-note'));
        return;
      }
      const codes = periods.slice(from.selectedIndex,to.selectedIndex + 1).map(([code]) => code);
      const inRange = seasonRows.filter(row => codes.includes(row[2]));
      const scoped = new Map(inRange.map(row => [row[0] + ':' + row[1],
        [teamFor(row[0]), competitions[row[1]] || row[1]]]));
      const options = [...scoped].map(([key,[team, competition]]) => [key, `${team} · ${competition}`,
        [['teams', team], '·', ['competitions', competition]]]);
      setChoices(scope, [['','All teams and competitions'], ...options], scoped.has(selectedScope) ? selectedScope : '');
      const matches = scope.value ? inRange.filter(row => row[0] + ':' + row[1] === scope.value) : inRange;
      selectedRecord = [...matches].filter(row => row[4]).sort((a,b) => b[4].localeCompare(a[4]))[0] || matches[0];
      if (selectedRecord) {
        const params = new URLSearchParams(linkParams);
        params.set('team_id', selectedRecord[0]);
        params.set('competition', selectedRecord[1]);
        params.set('season', selectedRecord[2]);
        explainLink.href = '?' + params;
      }
      identityDetails();
      const sumStat = (records, index) => {
        const values = records.map(row => row[8][index]).filter(Number.isFinite);
        return values.length ? values.reduce((total,count) => total + count,0) : null;
      };
      const stats = Array.from({length:11}, (_, index) => sumStat(matches,index));
      const appearancesWithLineups = matches.filter(row => row[7] !== null);
      const starts = appearancesWithLineups.length ? appearancesWithLineups.reduce((total,row) => total + row[7],0) : null;
      const zones = matches.filter(row => row[9]).map(row => row[9]);
      const sums = zones.length ? Array.from({length:9}, (_,i) => zones.reduce((total,row) => total + row[i],0)) : null;
      const dna = selectedRecord?.[10] || matches.find(row => row[10])?.[10];
      if (dna) {
        const [ovr, tier, archetype, pas, sho, tac, aer, dri, xt90, strengths, weaknesses, failures, trainFocus, trainDrill, trainEv, trainTier] = dna;
        const fut = element('section', undefined, 'tc-fut-card tc-profile-section');
        fut.dataset.tier = (tier || 'standard').toLowerCase().replace(/[^a-z]+/g, '-');
        const head = element('div', undefined, 'tc-fut-head');
        const ovrBox = element('div', undefined, 'tc-fut-ovr');
        ovrBox.append(element('strong', ovr || '—'), element('span', positionName(selectedRecord?.[3] || position) || 'PLAYER'));
        const tagBox = element('div', undefined, 'tc-fut-tags');
        if (tier) tagBox.append(element('span', tier, 'tc-fut-tier'));
        if (archetype) tagBox.append(element('span', archetype, 'tc-fut-arch'));
        head.append(ovrBox, tagBox);
        const grid = element('div', undefined, 'tc-fut-attrs');
        for (const [lbl, val] of [['PAS', pas], ['SHO', sho], ['TAC', tac], ['AER', aer], ['DRI', dri], ['xT/90', xt90]]) {
          const item = element('div', undefined, 'tc-fut-attr');
          item.append(element('strong', val ?? '—'), element('span', lbl));
          grid.append(item);
        }
        fut.append(head, grid, explainLink);
        if (strengths || weaknesses || failures || trainFocus) {
          const diag = element('div', undefined, 'tc-fut-diag');
          if (strengths) {
            const p = element('p');
            p.append(element('strong', 'Strengths: '), document.createTextNode(strengths));
            diag.append(p);
          }
          if (weaknesses) {
            const p = element('p');
            p.append(element('strong', 'Weaknesses: '), document.createTextNode(weaknesses));
            diag.append(p);
          }
          if (failures) {
            const p = element('p');
            p.append(element('strong', 'Failure patterns: '), document.createTextNode(failures));
            diag.append(p);
          }
          if (trainFocus || trainDrill) {
            const p = element('p', undefined, 'tc-fut-rec');
            const tierTag = trainTier ? `[${trainTier} priority] ` : '';
            p.append(element('strong', 'Training plan: '), document.createTextNode(`${tierTag}${trainFocus || ''}${trainDrill ? ' — ' + trainDrill : ''}`));
            diag.append(p);
            if (trainEv) {
              const ev = element('p');
              ev.append(element('strong', 'Evidence: '), document.createTextNode(trainEv));
              diag.append(ev);
            }
          } else {
            const recText = weaknesses
              ? `Focus training on ${weaknesses.toLowerCase()} (and high-risk ${failures ? failures.split(' · ')[0].toLowerCase() : 'situations'}).`
              : failures ? `Reduce turnovers in ${failures.split(' · ')[0].toLowerCase()} situations.` : null;
            if (recText) {
              const p = element('p', undefined, 'tc-fut-rec');
              p.append(element('strong', 'Recommendation: '), document.createTextNode(recText));
              diag.append(p);
            }
          }
          fut.append(diag);
        }
        report.append(fut);
      }
      const numbers = element('section', undefined, 'tc-profile-section');
      const passes = stats[5], completed = stats[6];
      numbers.append(element('h3','Selected period'), statCards(
        ['Appearances','Starts','Minutes','Goals','Recorded xG','Shots','Passes','Pass accuracy',
          'Progressive passes','Tackles','Interceptions','Ball recoveries'],
        [stats[0], starts, stats[1], stats[2], stats[3], stats[4], passes,
          passes > 0 && completed !== null ? (100 * completed / passes).toFixed(1) + '%' : null, ...stats.slice(7)]
      ));
      const grid = element('div', undefined, 'tc-profile-grid');
      grid.append(numbers, pitchHeatmap(sums));
      report.append(grid);
      const all = seasonRows.filter(row => !scope.value || row[0] + ':' + row[1] === scope.value);
      const history = periods.filter(([code]) => all.some(row => row[2] === code));
      if (history.length > 1) {
        const section = element('section', undefined, 'tc-profile-section');
        const title = codes.length > 1 ? 'Minutes by season in selected period' : 'Season history · minutes';
        const trendPeriods = codes.length > 1 ? history.filter(([code]) => codes.includes(code)) : history;
        section.append(element('h3',title), trend(title, trendPeriods.map(([,label]) => label), [[
          'Minutes',trendPeriods.map(([code]) => sumStat(all.filter(row => row[2] === code),1)), '#bafd43',
        ]]));
        const rates = element('section', undefined, 'tc-profile-section');
        const per90 = index => trendPeriods.map(([code]) => {
          const games = all.filter(row => row[2] === code && Number.isFinite(row[8][index]));
          const minutes = sumStat(games,1);
          return minutes > 0 ? Math.round(900 * sumStat(games,index) / minutes) / 10 : null;
        });
        rates.append(element('h3','Actions per 90 minutes'),trend('Actions per 90 minutes',
          trendPeriods.map(([,label]) => label), [
            ['Progressive passes',per90(7),'#bafd43'], ['Ball recoveries',per90(10),'#71c8ff'],
          ]));
        const charts = element('div', undefined, 'tc-club-comparison');
        charts.append(section,rates);
        report.append(charts);
      }
    }

    from.addEventListener('change', () => {
      if (from.selectedIndex > to.selectedIndex) to.value = from.value;
      redraw();
    });
    to.addEventListener('change', () => {
      if (to.selectedIndex < from.selectedIndex) from.value = to.value;
      redraw();
    });
    scope.addEventListener('change', () => {selectedScope = scope.value; redraw();});
    const last = element('section', undefined, 'tc-profile-section');
    last.append(element('h3', latest && teams[latest[0]]?.[2] === 'club'
      ? 'Latest recorded club' : 'Latest recorded appearance'));
    if (latest) {
      const label = element('p');
      label.append(badgeLabel('teams',teamFor(latest[0])), ' · ' + latest[4],
        latest[5] ? ' · Shirt #' + latest[5] : '');
      last.append(label);
    } else last.append(element('p','No playing appearance in this dataset.'));
    shell.replaceChildren(identity, last, ...(periods.length ? [selectors] : []), report);
    redraw();

  }

  const clubAliases = {
    'man utd':'manchester united man united manutd', psg:'paris saint germain paris sg',
    'man city':'manchester city', tottenham:'tottenham hotspur spurs', 'inter':'inter milan internazionale',
  };

  function formationPitch(players, roster, openPlayer) {
    const groups = [
      ['Goalkeeper', /^GK$/], ['Defence', /^(DC|DL|DR|WB|SW)/],
      ['Midfield', /^(DM|AM|MC|ML|MR|M[CDLR])/], ['Attack', /^(FW|ST|CF|LW|RW)/],
    ];
    const byId = new Map(roster.map(player => [player[0],player]));
    const lines = groups.map(([, pattern]) => players.filter(player => pattern.test(player.position || '')));
    if (lines.flat().length !== players.length || !players.length) return null;
    const pitch = element('div', undefined, 'tc-club-pitch');
    pitch.setAttribute('role','group');
    pitch.setAttribute('aria-label','Starting lineup in recorded position groups');
    const side = player => player.position.endsWith('L') ? -1 : player.position.endsWith('R') ? 1 : 0;
    lines.forEach((players,index) => {
      if (!players.length) return;
      const row = element('div', undefined, 'tc-club-pitch-row');
      row.setAttribute('role','group');
      row.setAttribute('aria-label',groups[index][0]);
      for (const player of players.sort((a,b) => side(a) - side(b))) {
        const name = byId.get(player.id)?.[1] || 'Player ' + player.id;
        const button = action(undefined, () => openPlayer(player.id,name));
        button.setAttribute('aria-label',name + ' · ' + groups[index][0]);
        button.setAttribute('aria-haspopup','dialog');
        button.title = name + ' · ' + positionName(player.position);
        button.append(element('span',player.shirt ? '#' + player.shirt : '•'),
          element('span',name.split(/\s+/).at(-1)));
        row.append(button);
      }
      pitch.prepend(row);
    });
    return pitch;
  }

  function clubExplorer() {
    const section = element('section', undefined, 'tc-club-explorer');
    const cards = element('div', undefined, 'tc-club-grid');
    const compared = element('div', undefined, 'tc-club-comparison');
    const toolbar = element('div', undefined, 'tc-club-toolbar');
    const chartHeading = element('h2', 'Season charts');
    chartHeading.tabIndex = -1;
    const chartJump = action('View season charts',() => {
      chartHeading.scrollIntoView({block:'start'});
      chartHeading.focus({preventScroll:true});
    });
    chartJump.className = 'tc-club-chart-jump';
    chartJump.hidden = true;
    const available = Object.entries(teams).filter(([id, team]) => team[2] === 'club' && catalog.clubs?.[id])
      .sort((a,b) => a[1][0].localeCompare(b[1][0]));
    const find = name => available.find(([,team]) => profileName(team[0]) === name)?.[0];
    const first = find('man utd') || available[0]?.[0];
    const second = find('psg') || find('paris saint germain') || available.find(([id]) => id !== first)?.[0];
    if (!first) return element('p','No club-season records are available.','tc-work-note');
    const active = [null,null];
    const selections = [{id:first}, {id:second}];
    let comparison = false;
    let opponent;
    let vsDivider;
    const toggle = action('Compare clubs', () => {
      comparison = !comparison;
      cards.classList.toggle('tc-club-grid-compare',comparison);
      toggle.setAttribute('aria-pressed',String(comparison));
      toggle.textContent = comparison ? 'Close comparison' : 'Compare clubs';
      if (comparison) {
        vsDivider = element('div', undefined, 'tc-club-vs');
        vsDivider.append(element('span','VS','tc-club-vs-label'), element('span','LIVE FORM','tc-club-vs-sub'));
        opponent = clubSlot(1);
        cards.append(vsDivider,opponent);
      } else {
        discardPlots(opponent);
        vsDivider?.remove();
        vsDivider = null;
        opponent.remove();
        opponent = null;
        active[1] = null;
      }
      drawComparison();
      requestAnimationFrame(() => {
        for (const plot of cards.querySelectorAll('.tc-plot')) {
          if (plottedNodes.has(plot)) window.Plotly.Plots.resize(plot).catch(() => {});
        }
      });
    });
    toggle.setAttribute('aria-pressed', 'false');
    toolbar.append(chartJump);
    if (second) toolbar.append(toggle);
    section.append(toolbar,cards,chartHeading,compared);

    function drawComparison() {
      discardPlots(compared);
      compared.replaceChildren();
      const picks = (comparison ? active : active.slice(0,1)).filter(Boolean);
      const ready = picks.length === (comparison ? 2 : 1);
      chartJump.hidden = chartHeading.hidden = !ready;
      if (!ready) return;
      chartHeading.textContent = comparison ? 'Club comparison' : 'Season charts';
      chartJump.textContent = comparison ? 'View comparison charts' : 'View season charts';
      const entries = picks.map(([name, label, stats]) => [name + ' · ' + label, stats]);
      const goals = element('section', undefined, 'tc-work-panel');
      goals.append(element('h3','Scoring and conceding per match'), comparePlot(
        'Scoring and conceding per match',entries,['Goals for','Goals against','Recorded xG'],
        stats => [stats[2],stats[3],stats[6]].map(count => count === null || !stats[0] ? null : count / stats[0])
      ),element('p','Goals use regulation-time results. Recorded xG is from match events.', 'tc-work-note'));
      const play = element('section', undefined, 'tc-work-panel');
      play.append(element('h3','Shots and progressive passes per match'), comparePlot(
        'Shots and progressive passes per match',entries,['Shots','Progressive passes'],
        stats => [stats[7],stats[8]].map(count => count === null || !stats[0] ? null : count / stats[0])
      ));
      compared.append(goals,play);
    }

    function clubSlot(slot) {
      const selection = selections[slot];
      const label = (primary, secondary) => slot === 0 ? primary : secondary;
      const card = element('article', undefined, 'tc-club-card tc-work-panel');
      const search = element('input');
      search.type = 'search';
      search.placeholder = 'Search by club name';
      const select = choices([]);
      const countries = [...new Set(available.map(([,team]) => team[1]).filter(Boolean))].sort();
      const country = choices([['','All countries'], ...countries.map(name => [name,name])],
        teams[selection.id]?.[1] || '');
      const searchField = field(label('Search clubs','Search comparison club'),search,'tc-club-search');
      const selector = element('section', undefined, 'tc-club-selector');
      const countryBar = element('div', undefined, 'tc-club-country');
      countryBar.tabIndex = 0;
      countryBar.setAttribute('aria-label', label('Country bar. Use left and right to switch countries.', 'Comparison country bar. Use left and right to switch countries.'));
      const countryBadge = element('div', undefined, 'tc-club-country-badge');
      const countryName = element('span', '', 'tc-club-country-name');
      const prevCountry = action('‹', () => shiftCountry(-1));
      prevCountry.className = 'tc-club-country-nav';
      prevCountry.tabIndex = -1;
      prevCountry.setAttribute('aria-label', label('Previous country', 'Previous comparison country'));
      const nextCountry = action('›', () => shiftCountry(1));
      nextCountry.className = 'tc-club-country-nav';
      nextCountry.tabIndex = -1;
      nextCountry.setAttribute('aria-label', label('Next country', 'Next comparison country'));
      countryBar.append(prevCountry, countryName, countryBadge, nextCountry);
      const hero = element('div', undefined, 'tc-club-hero');
      hero.tabIndex = 0;
      hero.setAttribute('aria-label', label('Selected club card. Use left and right to switch clubs.', 'Comparison club card. Use left and right to switch clubs.'));
      const heading = element('h2');
      const clubMark = element('div', undefined, 'tc-club-mark');
      const crestRow = element('div', undefined, 'tc-club-crest-row');
      const previous = action('‹',() => shift(-1));
      previous.tabIndex = -1;
      previous.setAttribute('aria-label', label('Previous club','Previous comparison club'));
      const next = action('›',() => shift(1));
      next.tabIndex = -1;
      next.setAttribute('aria-label', label('Next club','Next comparison club'));
      crestRow.append(previous,clubMark,next);
      const headline = element('div', undefined, 'tc-club-headline');
      hero.append(heading,crestRow,headline);
      const league = element('div', undefined, 'tc-club-league');
      selector.append(countryBar,hero,league);
      const story = element('div', undefined, 'tc-club-sheet');
      card.append(searchField,selector,story);
      let results = [];
      let request = 0;

      function searchClubs() {
        const needle = profileName(search.value);
        results = available.filter(([, [name,home,,aliases]]) => needle
          ? profileName([name,aliases,clubAliases[profileName(name)]].filter(Boolean).join(' ')).includes(needle)
          : !country.value || home === country.value
        );
        const options = [['',results.length ? 'Choose club' : 'No clubs found'],
          ...results.map(([id,[name]]) => [id,name])];
        setChoices(select, options, results.some(([id]) => id === selection.id) ? selection.id : '', 'teams');
        select.disabled = results.length === 0;
        previous.disabled = next.disabled = !results.length || (results.length === 1 && !!select.value);
      }

      function choose(id) {
        if (!id) return;
        if (profileName(search.value)) country.value = teams[id]?.[1] || '';
        if (id !== selection.id) {
          selection.season = null;
          load(id);
        }
        searchClubs();
      }

      function shift(step) {
        const index = results.findIndex(([id]) => id === selection.id);
        choose(results[index < 0 ? (step > 0 ? 0 : results.length - 1)
          : (index + step + results.length) % results.length]?.[0]);
      }

      function shiftCountry(step) {
        if (!countries.length) return;
        const index = countries.indexOf(country.value);
        const nextIndex = index < 0 ? (step > 0 ? 0 : countries.length - 1)
          : (index + step + countries.length) % countries.length;
        country.value = countries[nextIndex];
        search.value = '';
        searchClubs();
        choose(results[0]?.[0]);
      }

      function load(id) {
        selection.id = id;
        const version = ++request;
        active[slot] = null;
        drawComparison();
        discardPlots(story);
        const [name,home] = teams[id];
        countryName.textContent = (home || 'All countries').toUpperCase();
        countryBadge.replaceChildren(...(home ? [flag(home, {hideName: true})] : []));
        if (!countryBadge.firstChild && home) countryBadge.replaceChildren(flag(home));
        heading.textContent = name;
        const mark = badgeLabel('teams',name);
        clubMark.replaceChildren(mark.querySelector?.('.tc-sports-badge') || mark);
        headline.replaceChildren();
        league.replaceChildren();
        const wait = element('p','Loading club seasons…','tc-work-note');
        wait.setAttribute('role','status');
        story.replaceChildren(wait);
        loadShard('clubs',id).then(sheet => {
          if (version !== request || !story.isConnected || story.closest('[hidden]')) return;
          const keys = Object.keys(sheet || {}).filter(key => {
            const [comp, season] = key.split(':');
            return isSplitSeason(season, comp);
          });
          if (!keys.length) {
            wait.textContent = 'No split-season records are available for this club.';
            return;
          }
          const preferred = ['eng','esp','ger','fra','ita'].find(comp => keys.some(key => key.startsWith(comp + ':')));
          const seasons = new Map(seasonOptions(keys.map(key => key.split(':')[1])));
          const options = keys.sort((a,b) => {
            const [ac,as] = a.split(':'), [bc,bs] = b.split(':');
            return seasons.get(bs).localeCompare(seasons.get(as)) ||
              Number(bc === preferred) - Number(ac === preferred) || ac.localeCompare(bc);
          }).map(key => {
            const [comp,season] = key.split(':');
            const competition = competitions[comp] || comp;
            return [key, competition + ' · ' + seasons.get(season),
              [['competitions', competition], '· ' + seasons.get(season)]];
          });
          const season = choices(options, selection.season || options[0][0]);
          if (!season.value) season.value = options[0][0];
          const body = element('div', undefined, 'tc-club-season');
          const leagueName = element('div', undefined, 'tc-club-league-name');
          const shiftSeason = step => {
            if (!season.options.length) return;
            season.selectedIndex = (season.selectedIndex + step + season.options.length) % season.options.length;
            drawSeason();
          };
          const prevSeason = action('‹', () => shiftSeason(-1));
          prevSeason.className = 'tc-club-league-nav';
          prevSeason.tabIndex = -1;
          prevSeason.setAttribute('aria-label', label('Previous competition or season', 'Previous comparison competition or season'));
          const nextSeason = action('›', () => shiftSeason(1));
          nextSeason.className = 'tc-club-league-nav';
          nextSeason.tabIndex = -1;
          nextSeason.setAttribute('aria-label', label('Next competition or season', 'Next comparison competition or season'));
          prevSeason.disabled = nextSeason.disabled = options.length <= 1;
          league.tabIndex = 0;
          league.setAttribute('aria-label', label('Competition and season bar. Use left and right to switch.', 'Comparison competition and season bar. Use left and right to switch.'));
          league.replaceChildren(prevSeason, leagueName, nextSeason);
          story.replaceChildren(body);
          function drawSeason() {
            discardPlots(body);
            body.replaceChildren();
            selection.season = season.value;
            const [comp,code] = season.value.split(':');
            const [stats,roster,xi,teamAdvice] = sheet[season.value];
            const openPlayer = (pid, person) => showPlayer(person,[pid,id,comp,code].join(':'));
            const seasonLabel = element('span', ' · ' + seasons.get(code), 'tc-club-season-year');
            leagueName.replaceChildren(badgeLabel('competitions',competitions[comp] || comp), seasonLabel);
            headline.replaceChildren();
            if (stats) {
              const perMatch = number => number !== null && stats[0] > 0 ? (number / stats[0]).toFixed(2) : null;
              body.append(statCards(['Matches','Points','Points per match','Goals / match','Conceded / match','Pass accuracy','Goals for','Goals against','Recorded xG'],
                [stats[0],stats[1],stats[4],perMatch(stats[2]),perMatch(stats[3]),stats[5] === null ? null : stats[5] + '%',stats[2],stats[3],stats[6]]));
              const diag = element('section', undefined, 'tc-profile-section tc-club-diag');
              diag.append(element('h3', 'Tactical evidence'));
              diag.append(element('p', 'Sources: team season features and notebook team tactical context.', 'tc-work-note'));
              if (teamAdvice) {
                const [pat, gap, adv] = teamAdvice;
                const p3 = element('p'); p3.append(element('strong', `Top sequence (${pat}, ${gap >= 0 ? '+' : ''}${gap} pp): `), document.createTextNode(adv));
                diag.append(p3);
              }
              body.append(diag);
            }
            function rosterList(people) {
              const list = element('ul', undefined, 'tc-club-roster');
              for (const [pid,person,position,shirt,apps,starts,minutes] of people) {
                const item = element('li');
                const button = action(person || 'Player ' + pid, () => openPlayer(pid,person || 'Player ' + pid));
                button.setAttribute('aria-haspopup','dialog');
                const label = [shirt ? '#' + shirt : null, positionName(position),
                  apps !== null ? display(apps) + ' apps' : null, starts !== null ? display(starts) + ' starts' : null,
                  minutes !== null ? display(minutes) + ' min' : null].filter(Boolean);
                item.append(button,element('span',label.join(' · ')));
                list.append(item);
              }
              return list;
            }
            const lineup = element('section', undefined, 'tc-profile-section tc-club-lineup');
            lineup.append(element('h3','Latest recorded starting lineup'));
            if (xi) {
              const [date,opponent,shape,players] = xi;
              const formation = /^\d{3,5}$/.test(shape || '') ? shape.split('').join('–') : shape;
              lineup.append(element('p',[date, opponent ? 'vs ' + opponent : null, formation].filter(Boolean).join(' · '),
                'tc-work-note'));
              const onPitch = formationPitch(players,roster,openPlayer);
              if (onPitch) lineup.append(onPitch);
              const startingIds = new Map(players.map(player => [player.id,player]));
              const names = roster.filter(row => startingIds.has(row[0])).map(row => {
                const {position,shirt} = startingIds.get(row[0]);
                return [row[0],row[1],position,shirt,...row.slice(4)];
              });
              const starters = element('details', undefined, 'tc-club-starters');
              starters.open = !onPitch;
              starters.append(element('summary','Starting XI · ' + display(names.length) + ' players'),rosterList(names));
              lineup.append(starters);
            } else lineup.append(element('p','No starting lineup was recorded for this selection.','tc-work-note'));
            const squad = element('details', undefined, 'tc-club-squad');
            squad.append(element('summary','Season squad · ' + display(roster.length) + ' players'),rosterList(roster));
            body.append(lineup,squad);
            const history = [...seasons].reverse().filter(([year]) => sheet[comp + ':' + year]?.[0]);
            if (history.length > 1) {
              const panel = element('section', undefined, 'tc-profile-section tc-club-trend');
              panel.append(element('h3','Points per match by season'),trend('Points per match by season',
                history.map(([,label]) => label), [['Points per match',
                  history.map(([year]) => sheet[comp + ':' + year][0][4]),'#bafd43']]));
              body.append(panel);
            }
            active[slot] = stats ? [name,(competitions[comp] || comp) + ' ' + seasons.get(code),stats] : null;
            drawComparison();
          }
          season.addEventListener('change',drawSeason);
          drawSeason();
        }).catch(() => {
          if (version !== request || !story.isConnected) return;
          wait.textContent = 'Club record could not load. ';
          wait.append(action('Retry', () => load(id)));
        });
      }
      search.addEventListener('input',searchClubs);
      search.addEventListener('keydown',event => {
        if (event.key !== 'Enter') return;
        event.preventDefault();
        const needle = profileName(search.value);
        if (!needle) return;
        const exact = results.find(([,team]) => profileName(team[0]) === needle);
        choose((exact || results[0])?.[0]);
      });
      country.addEventListener('change',() => {
        search.value = '';
        searchClubs();
        if (!select.value) choose(results[0]?.[0]);
      });
      select.addEventListener('change',() => {
        if (select.value) choose(select.value);
        else searchClubs();
      });
      searchClubs();
      load(selection.id);
      return card;
    }

    cards.append(clubSlot(0));
    return section;
  }

  return {showPlayer, clubExplorer};
}
