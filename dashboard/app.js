// Asset-management (ISO 55001) sections. Targets are example values the asset owner would set.
window.RM_T = { peer: 90, grid: 20, avail: { Solar: 95, Wind: 95 } };

dash.draw('tgt', (el) => {
  const T = window.RM_T, k = el.dataset.k;
  el.textContent = k === 'peer' ? String(T.peer) : k === 'grid' ? T.grid + '%' : T.avail[k] + '%';
});

dash.calc('targets', {
  inputs: ['farms'],
  title: 'Portfolio vs example targets',
  description: 'How many farms meet each example target. Output and grid use rated farms; availability uses farms that reported on 90 days or more.',
  fn: (farms) => {
    const T = window.RM_T;
    const rated = farms.filter((f) => f.status !== 'New / limited data');
    const reporting = farms.filter((f) => f.equip_report_days >= 90 && f.equip_avail_pct != null);
    return [{
      rated: rated.length,
      output_ok: rated.filter((f) => f.peer_index_recent != null && f.peer_index_recent >= T.peer).length,
      grid_ok: rated.filter((f) => f.grid_curtail_pct != null && f.grid_curtail_pct < T.grid).length,
      reporting: reporting.length,
      avail_ok: reporting.filter((f) => f.equip_avail_pct >= T.avail[f.fuel]).length,
      red: farms.filter((f) => f.status === 'Red').length
    }];
  }
});

dash.calc('losses', {
  inputs: ['farms'],
  title: 'Portfolio energy breakdown, 12 months',
  description: 'Sum over farms with an available-output series: expected energy, what was lost and where, and what was delivered.',
  fn: (farms) => {
    const f = farms.filter((r) => r.expected_mwh != null);
    const s = (k) => d3.sum(f, (r) => +r[k] || 0);
    const expected = s('expected_mwh');
    const below = s('below_typical_mwh'), grid = s('grid_loss_mwh'), price = s('price_loss_mwh');
    return [{
      farms: f.length,
      expected_gwh: expected / 1000,
      below_typical_gwh: below / 1000,
      grid_gwh: grid / 1000,
      price_gwh: price / 1000,
      actual_gwh: s('actual_mwh') / 1000,
      lost_pct: (below + grid + price) / expected * 100,
      below_typical_pct: below / expected * 100,
      grid_pct: grid / expected * 100,
      price_pct: price / expected * 100,
      grid_value_aud: s('grid_loss_aud'),
      below_typical_value_aud: s('below_typical_aud')
    }];
  }
});

dash.calc('wxsum', {
  inputs: ['farms'],
  title: 'Weather check summary',
  description: 'How many Red and Amber farms still look weak after allowing for the sunshine or wind each site actually had (weather-adjusted output under 85 = confirmed; 95 or more = not confirmed).',
  fn: (farms) => {
    const n = (s, c) => farms.filter((f) => f.status === s && (!c || f.weather_check === c)).length;
    return [{
      red: n('Red'), red_confirmed: n('Red', 'Confirmed'), red_partly: n('Red', 'Partly'),
      amber: n('Amber'), amber_confirmed: n('Amber', 'Confirmed'), amber_partly: n('Amber', 'Partly'), amber_not: n('Amber', 'Not confirmed')
    }];
  }
});

dash.draw('wxtable', (tb) => {
  const d = dash.data('farms');
  tb.replaceChildren();
  if (d.status !== 'ok') { if (d.status === 'error') { const td = tb.insertRow().insertCell(); td.colSpan = 7; td.textContent = 'The farm data could not be loaded.'; } return; }
  const order = { Confirmed: 0, Partly: 1, 'Not confirmed': 2 };
  const rows = d.data.filter((f) => f.weather_check)
    .sort((a, b) => (RM.order[a.status] - RM.order[b.status]) || (order[a.weather_check] - order[b.weather_check]) || (a.wx_index_recent - b.wx_index_recent));
  const chip = (td, txt, cls) => { const s = document.createElement('span'); s.className = 'rm-chip ' + cls; s.textContent = txt; td.appendChild(s); };
  rows.forEach((r) => {
    const tr = tb.insertRow();
    tr.dataset.key = r.duid;
    const cell = (t, cls) => { const td = tr.insertCell(); td.textContent = t; if (cls) td.className = cls; return td; };
    cell(r.station);
    chip(cell(''), r.status, r.status === 'Red' ? 'red' : 'amber');
    cell(RM.fmt(r.peer_index_recent, 'idx'), 'n');
    cell(RM.fmt(r.wx_index_recent, 'idx'), 'n');
    cell(RM.fmt(r.wx_index_12m, 'idx'), 'n');
    chip(cell(''), r.weather_check, { Confirmed: 'red', Partly: 'amber', 'Not confirmed': 'grey' }[r.weather_check]);
    cell(/^Town/.test(r.location_source || '') ? 'Town (approx.)' : 'Site');
  });
});

const tipAt = (tip, el, ev, lines) => {
  const [px, py] = d3.pointer(ev, el);
  tip.style('opacity', 1).selectAll('*').remove();
  lines.forEach((l, i) => tip.append('div').style('font-weight', i === 0 ? 600 : null).text(l));
  const tw = tip.node().offsetWidth;
  tip.style('left', Math.max(0, Math.min(px + 12, el.clientWidth - tw - 4)) + 'px').style('top', Math.max(0, py - 10) + 'px');
};

dash.draw('waterfall', (el) => {
  const d = dash.data('losses');
  if (d.status === 'loading') return;
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  if (d.status !== 'ok' || !d.data || !d.data.length) { el.textContent = d.status === 'error' ? 'The energy breakdown could not be worked out.' : '—'; return; }
  const v = d.data[0];
  const steps = [
    { k: 'Expected', v: v.expected_gwh, total: true, c: 'var(--cds-chart-muted)' },
    { k: 'Below typical farm', v: -v.below_typical_gwh, c: dash.colors[0] },
    { k: 'Grid limits', v: -v.grid_gwh, c: dash.colors[1] },
    { k: 'Negative prices', v: -v.price_gwh, c: dash.colors[2] },
    { k: 'Delivered', v: v.actual_gwh, total: true, c: 'var(--cds-chart-muted)' }
  ];
  let run = 0;
  steps.forEach((s) => {
    if (s.total) { s.y0 = 0; s.y1 = s.v; run = s.v; } else { s.y1 = run; s.y0 = run + s.v; run = s.y0; }
  });
  const W = el.clientWidth || 600, H = 300, m = { t: 22, r: 10, b: 40, l: 52 };
  const x = d3.scaleBand().domain(steps.map((s) => s.k)).range([m.l, W - m.r]).padding(0.25);
  const y = d3.scaleLinear().domain([0, v.expected_gwh * 1.06]).range([H - m.b, m.t]);
  const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img')
    .attr('aria-label', 'Waterfall chart: expected energy, the energy lost below a typical farm, to grid limits and to negative prices, and the energy delivered, in gigawatt-hours.');
  const short = W < 520;
  svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).tickSizeOuter(0).tickFormat((k) => short ? k.split(' ')[0] : k));
  svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat((t) => d3.format(',')(t)).tickSizeOuter(0));
  svg.append('text').attr('transform', `translate(14,${(m.t + H - m.b) / 2}) rotate(-90)`).attr('text-anchor', 'middle').text('GWh');
  const tip = d3.select(el).append('div').attr('class', 'rm-tip').style('opacity', 0);
  svg.append('g').selectAll('rect').data(steps).join('rect')
    .attr('x', (s) => x(s.k)).attr('width', x.bandwidth())
    .attr('y', (s) => y(Math.max(s.y0, s.y1))).attr('height', (s) => Math.max(1, Math.abs(y(s.y0) - y(s.y1))))
    .style('fill', (s) => s.c)
    .on('pointerenter pointermove', (ev, s) => tipAt(tip, el, ev, [s.k, d3.format(',.0f')(Math.abs(s.v)) + ' GWh', s.total ? '' : d3.format('.1f')(Math.abs(s.v) / v.expected_gwh * 100) + '% of expected']))
    .on('pointerleave', () => tip.style('opacity', 0));
  svg.append('g').selectAll('text').data(steps).join('text')
    .attr('x', (s) => x(s.k) + x.bandwidth() / 2).attr('y', (s) => y(Math.max(s.y0, s.y1)) - 6).attr('text-anchor', 'middle')
    .style('fill', 'var(--color-fg)').text((s) => d3.format(',.0f')(Math.abs(s.v)));
});

dash.draw('riskgrid', (el) => {
  const d = dash.data('farms');
  if (d.status === 'loading') return;
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  if (d.status !== 'ok') { el.textContent = d.status === 'error' ? 'The farm data could not be loaded.' : '—'; return; }
  const rated = d.data.filter((f) => f.risk_score != null);
  const grid = document.createElement('div');
  grid.className = 'rm-risk';
  const head = (t, cls) => { const c = document.createElement('div'); c.className = cls; c.textContent = t; grid.appendChild(c); };
  head('', 'rm-risk-ax');
  [1, 2, 3, 4, 5].forEach((l) => head(String(l), 'rm-risk-ax'));
  [5, 4, 3, 2, 1].forEach((c) => {
    head(String(c), 'rm-risk-ax');
    [1, 2, 3, 4, 5].forEach((l) => {
      const s = l * c;
      const cell = document.createElement('div');
      cell.className = 'rm-risk-cell ' + (s >= 15 ? 'hi' : s >= 8 ? 'md' : 'lo');
      const here = rated.filter((f) => f.risk_likelihood === l && f.risk_consequence === c);
      if (s >= 8) {
        here.forEach((f) => {
          const n = document.createElement('span');
          n.className = 'rm-risk-name';
          n.textContent = f.station.replace(/ (Solar|Wind) (Farm|Plant)/, '').replace(/ Renewable Energy/, '') + (f.fuel === 'Wind' ? ' (W)' : ' (S)');
          n.title = `${f.station}: likelihood ${l}, consequence ${c}, score ${s}`;
          cell.appendChild(n);
        });
      } else if (here.length) {
        const n = document.createElement('span');
        n.className = 'rm-risk-count';
        n.textContent = here.length + (here.length === 1 ? ' farm' : ' farms');
        cell.appendChild(n);
      }
      grid.appendChild(cell);
    });
  });
  el.appendChild(grid);
});

dash.draw('availbars', (el) => {
  const d = dash.data('farms');
  if (d.status === 'loading') return;
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  if (d.status !== 'ok') { el.textContent = d.status === 'error' ? 'The farm data could not be loaded.' : '—'; return; }
  const T = window.RM_T;
  const rows = d.data.filter((f) => f.equip_report_days >= 90 && f.equip_avail_pct != null)
    .sort((a, b) => (a.equip_avail_pct - T.avail[a.fuel]) - (b.equip_avail_pct - T.avail[b.fuel]));
  const W = el.clientWidth || 600, rh = 20, m = { t: 6, r: 44, b: 24, l: Math.min(190, W * 0.42) };
  const H = m.t + m.b + rows.length * rh;
  const lo = Math.min(50, Math.floor((d3.min(rows, (r) => r.equip_avail_pct) || 50) / 10) * 10);
  const x = d3.scaleLinear().domain([lo, 100]).range([m.l, W - m.r]);
  const y = d3.scaleBand().domain(rows.map((r) => r.duid)).range([m.t, H - m.b]).padding(0.2);
  const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img')
    .attr('aria-label', 'Bar chart of reported equipment availability for each farm over 12 months, against the example KPI.');
  svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(5).tickFormat((t) => t + '%').tickSizeOuter(0));
  const tip = d3.select(el).append('div').attr('class', 'rm-tip').style('opacity', 0);
  const g = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (r) => `translate(0,${y(r.duid)})`);
  g.append('text').attr('x', m.l - 6).attr('y', y.bandwidth() / 2).attr('dy', '0.35em').attr('text-anchor', 'end')
    .text((r) => r.station.length > 26 && W < 520 ? r.station.slice(0, 24) + '…' : r.station);
  g.append('rect').attr('x', x(lo)).attr('height', y.bandwidth()).attr('width', (r) => Math.max(0, x(r.equip_avail_pct) - x(lo)))
    .style('fill', (r) => r.equip_avail_pct < 85 ? 'var(--color-bad)' : r.equip_avail_pct < T.avail[r.fuel] ? 'var(--color-warn)' : dash.colors[0])
    .on('pointerenter pointermove', (ev, r) => tipAt(tip, el, ev, [r.station, `${r.fuel} · example KPI ${T.avail[r.fuel]}%`, `Reported available: ${RM.fmt(r.equip_avail_pct, 'pct')}`, `Days reported: ${r.equip_report_days}`]))
    .on('pointerleave', () => tip.style('opacity', 0));
  g.append('line').attr('x1', (r) => x(T.avail[r.fuel])).attr('x2', (r) => x(T.avail[r.fuel])).attr('y1', -2).attr('y2', y.bandwidth() + 2)
    .style('stroke', 'var(--color-fg)').attr('stroke-width', 1.5);
  g.append('text').attr('x', (r) => x(r.equip_avail_pct) + 4).attr('y', y.bandwidth() / 2).attr('dy', '0.35em')
    .style('fill', 'var(--color-fg)').text((r) => RM.fmt(r.equip_avail_pct, 'pct'));
});

dash.draw('calcpick', (sel) => {
  const d = dash.data('farms');
  const rows = d.status === 'ok' ? d.data.filter((f) => (f.status === 'Red' || f.status === 'Amber') && f.lost_value_per_month_recent > 0)
    .sort((a, b) => b.lost_value_per_month_recent - a.lost_value_per_month_recent) : [];
  window.RM_CALC = window.RM_CALC || 'FINLYSF1';
  sel.replaceChildren(...rows.map((r) => new Option(`${r.station} (${r.status})`, r.duid)));
  if (rows.length && !rows.some((r) => r.duid === window.RM_CALC)) window.RM_CALC = rows[0].duid;
  sel.value = window.RM_CALC;
  sel.onchange = () => { window.RM_CALC = sel.value; dash.draw('calcout'); dash.draw('calcmonth'); };
});

dash.draw('calcmonth', (el) => {
  const d = dash.data('farms');
  if (d.status === 'loading') return;
  el.classList.remove('dash-skeleton');
  const r = d.status === 'ok' ? d.data.find((f) => f.duid === window.RM_CALC) : null;
  el.dataset.where = 'duid=' + encodeURIComponent(window.RM_CALC || '');
  el.textContent = r ? RM.fmt(r.lost_value_per_month_recent, 'aud') : '—';
});

dash.draw('calcout', (el) => {
  const d = dash.data('farms');
  el.replaceChildren();
  if (d.status !== 'ok') { el.textContent = '—'; return; }
  const r = d.data.find((f) => f.duid === window.RM_CALC);
  const cost = +(document.querySelector('#rm-cost') || {}).value || 0;
  const months = +(document.querySelector('#rm-months') || {}).value || 0;
  if (!r || !(r.lost_value_per_month_recent > 0)) { el.textContent = 'No recent lost value for this farm.'; return; }
  const per = r.lost_value_per_month_recent;
  const line = (label, val) => { const p = document.createElement('div'); p.className = 'rm-calc-line'; const a = document.createElement('span'); a.textContent = label; const b = document.createElement('b'); b.textContent = val; p.append(a, b); el.appendChild(p); };
  line('Revenue lost while the repair takes ' + months + ' months', RM.fmt(per * months, 'aud'));
  line('Repair pays for itself after', cost > 0 ? d3.format('.1f')(cost / per) + ' months of restored output' : '—');
  line('Cost of waiting 6 more months before starting', RM.fmt(per * 6, 'aud'));
});
document.querySelectorAll('#rm-cost, #rm-months').forEach((i) => i.addEventListener('input', () => dash.draw('calcout')));

dash.draw('ramp', (el) => {
  const d = dash.data('monthly');
  if (d.status === 'loading') return;
  el.classList.remove('dash-skeleton');
  el.replaceChildren();
  if (d.status !== 'ok') { el.textContent = d.status === 'error' ? 'The monthly data could not be loaded.' : '—'; return; }
  const rows = d.data.filter((r) => r.duid === el.dataset.duid && r.peer_index != null).sort((a, b) => a.month.localeCompare(b.month));
  if (!rows.length) { el.textContent = 'No data yet.'; return; }
  const W = el.clientWidth || 260, H = 150, m = { t: 10, r: 8, b: 22, l: 30 };
  const x = d3.scalePoint().domain(rows.map((r) => r.month)).range([m.l, W - m.r]);
  const y = d3.scaleLinear().domain([0, Math.max(120, d3.max(rows, (r) => r.peer_index) + 10)]).range([H - m.b, m.t]);
  const lab = (mo) => d3.utcFormat('%b')(new Date(mo + '-01T00:00:00Z'));
  const svg = d3.select(el).append('svg').attr('width', W).attr('height', H).attr('role', 'img')
    .attr('aria-label', 'Line chart of monthly output versus peers for this new farm.');
  const ends = rows.length > 1 ? [rows[0].month, rows[rows.length - 1].month] : [rows[0].month];
  svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).tickValues(ends).tickFormat(lab).tickSizeOuter(0));
  svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(3).tickSizeOuter(0));
  svg.append('line').attr('x1', m.l).attr('x2', W - m.r).attr('y1', y(100)).attr('y2', y(100)).style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 4');
  svg.append('path').datum(rows).attr('fill', 'none').style('stroke', dash.colors[0]).attr('stroke-width', 2)
    .attr('d', d3.line().x((r) => x(r.month)).y((r) => y(r.peer_index)));
  const tip = d3.select(el).append('div').attr('class', 'rm-tip').style('opacity', 0);
  svg.append('g').selectAll('circle').data(rows).join('circle').attr('cx', (r) => x(r.month)).attr('cy', (r) => y(r.peer_index)).attr('r', 4)
    .style('fill', dash.colors[0])
    .on('pointerenter pointermove', (ev, r) => tipAt(tip, el, ev, [d3.utcFormat('%b %Y')(new Date(r.month + '-01T00:00:00Z')), 'Output vs peers: ' + RM.fmt(r.peer_index, 'idx')]))
    .on('pointerleave', () => tip.style('opacity', 0));
});

dash.draw('acts', (tb) => {
  const d = dash.data('actions');
  tb.replaceChildren();
  if (d.status !== 'ok') { if (d.status === 'error') { const td = tb.insertRow().insertCell(); td.colSpan = 7; td.textContent = 'The action list could not be loaded.'; } return; }
  d.data.forEach((a) => {
    const tr = tb.insertRow();
    tr.dataset.key = a.id;
    [a.id, a.station, a.action, a.iso_clause, a.priority, a.owner, a.due_in_days + ' days', a.status].forEach((t, i) => {
      const td = tr.insertCell(); td.textContent = t; if (i === 6) td.className = 'n';
    });
  });
});

dash.draw('evid', (tb) => {
  const d = dash.data('evidence');
  tb.replaceChildren();
  if (d.status !== 'ok') { if (d.status === 'error') { const td = tb.insertRow().insertCell(); td.colSpan = 6; td.textContent = 'The evidence list could not be loaded.'; } return; }
  d.data.forEach((e) => {
    const tr = tb.insertRow();
    tr.dataset.key = encodeURIComponent(e.duid) + ',' + encodeURIComponent(e.url);
    [e.station, e.supports, e.finding].forEach((t) => { tr.insertCell().textContent = t; });
    const td = tr.insertCell();
    if (/^https?:\/\//.test(e.url)) {
      const link = document.createElement('a'); link.href = e.url; link.target = '_blank'; link.rel = 'noopener'; link.textContent = e.publisher; td.appendChild(link);
    } else td.textContent = e.publisher;
    tr.insertCell().textContent = e.date;
    tr.insertCell().textContent = e.strength;
  });
});
