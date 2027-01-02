/* Controls, timeline, legend, place panel and the elevation chart. */
(function () {
  'use strict';
  var DAYS = Flight.DAYS;
  var BANDS = [0, 300, 600, 900, 1200, 1500, 1800, 2100]; // metres, lower edges
  var NS = 'http://www.w3.org/2000/svg';
  var $ = function (id) { return document.getElementById(id); };
  var state = { group: 'both', species: null, view: 'sightings', day: 60, playing: false, hex: null, allDates: false };
  var data, docs, fm, mask, hexDaily, hexAct, first, span, bands, lastDay = 0;
  var tip = el('div', { class: 'tip', hidden: '' });

  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function svg(tag, attrs, text) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function num(n) { return n.toLocaleString('en-US'); }
  function title(t) { return t.common || t.name; }
  function ft(m) { return num(Math.round(m * 3.28084 / 100) * 100) + ' ft'; }

  /** b, m or a: whose colours the hexagons and charts use. */
  function hue() {
    if (state.species !== null) return data.taxa[state.species].butterfly ? 'b' : 'm';
    return { butterflies: 'b', moths: 'm', both: 'a' }[state.group];
  }
  function stops() { return [0, 1, 2, 3].map(function (i) { return Site.cssVar('--' + hue() + i); }); }
  function what() {
    return state.species !== null ? title(data.taxa[state.species])
      : { butterflies: 'Butterflies', moths: 'Moths', both: 'Butterflies and moths' }[state.group];
  }

  // ---------------------------------------------------------- derived data
  function reselect() {
    var m = data.meta;
    mask = data.mask(state);
    hexDaily = data.daily(mask, m.hexes, function (i) { return data.hex[i]; });
    var min = state.species !== null ? m.min_species_records : m.min_group_records;
    hexAct = Flight.activity(hexDaily, m.hexes, min, 9);
    first = Flight.firstFlight(hexDaily, m.hexes, min, m.first_flight_quantile);
    var dates = Array.from(first).filter(Boolean).sort(function (a, b) { return a - b; });
    span = dates.length ? [dates[Math.floor(dates.length * 0.05)], dates[Math.ceil(dates.length * 0.95) - 1]] : null;
    if (span && span[1] - span[0] < 7) span = [span[0] - 4, span[1] + 4];
    bands = data.daily(mask, BANDS.length, function (i) {
      return Math.min(BANDS.length - 1, Math.floor(data.elev[i] * m.elev_step_m / 300));
    });
    fm.dots.select(mask);
    fm.hexRamp(stops());
    drawSeason();
    drawClimb();
    review();
  }

  function review() {
    fm.dots.visible = state.view === 'sightings';
    drawLegend();
    lastDay = 0;
    show();
  }

  // ---------------------------------------------------------- each frame
  function show() {
    fm.dots.day = state.day;
    fm.map.triggerRepaint();
    var d = Math.floor(state.day);
    if (d === lastDay) return;
    lastDay = d;
    $('date-big').textContent = Flight.label(d);
    $('day').value = d;
    $('day').setAttribute('aria-valuetext', Flight.label(d));
    hexes(d);
    moveNow(d);
    if (!state.playing || d % 4 === 0) drawPlace(d);
  }

  function hexes(d) {
    for (var h = 0; h < data.meta.hexes; h++) {
      var v = 0;
      var o = 0;
      if (state.view === 'activity' && hexAct.ok[h]) {
        v = hexAct.values[h * DAYS + d - 1];
        o = v < 0.03 ? 0.12 : 0.3 + 0.55 * v;
      } else if (state.view === 'first' && first[h]) {
        v = Math.max(0, Math.min(1, (first[h] - span[0]) / (span[1] - span[0])));
        o = state.allDates || d >= first[h] ? 0.82 : 0;
      }
      fm.setHex(h, v, o);
    }
  }

  // ---------------------------------------------------------- legend
  function drawLegend() {
    var box = $('legend');
    box.textContent = '';
    box.appendChild(el('h2', {}, what()));
    var t = state.species !== null ? data.taxa[state.species] : null;
    if (t) {
      var p = el('p');
      p.appendChild(el('em', {}, t.name));
      p.appendChild(document.createTextNode(', ' + num(t.n) + ' records. '));
      p.appendChild(el('a', { href: 'https://www.inaturalist.org/taxa/' + t.id, target: '_blank', rel: 'noopener' }, 'Photos on iNaturalist'));
      box.appendChild(p);
    }
    if (state.view === 'sightings') {
      [['b', 'Butterfly'], ['m', 'Moth']].forEach(function (k) {
        if (hue() !== 'a' && hue() !== k[0]) return;
        var row = el('p', { class: 'key' });
        row.appendChild(el('i', { class: 'dot ' + k[0] }));
        row.appendChild(document.createTextNode(k[1] + ' sighting'));
        box.appendChild(row);
      });
      box.appendChild(el('p', { class: 'note' }, 'Each dot is one adult seen on this date or up to ' + FlightMap.TRAIL + ' days before, in any year.'));
      return;
    }
    var any = state.view === 'activity' ? hexAct.ok.some(Boolean) : span;
    if (!any) {
      box.appendChild(el('p', {}, 'Too few records in any one place for this view. Try Sightings.'));
      return;
    }
    box.appendChild(el('div', { class: 'ramp', style: 'background:linear-gradient(90deg,' + stops().join(',') + ')' }));
    var ends = el('div', { class: 'ends' });
    (state.view === 'activity' ? ['Quiet', 'Yearly peak'] : [Flight.label(span[0]), Flight.label(span[1])])
      .forEach(function (s) { ends.appendChild(el('span', {}, s)); });
    box.appendChild(ends);
    if (state.view === 'activity') {
      box.appendChild(el('p', { class: 'note' }, 'How busy each hexagon is now, compared with its own busiest time of year.'));
      return;
    }
    box.appendChild(el('p', { class: 'note' }, 'Hexagons appear on the date their season opens.'));
    var lab = el('label', { class: 'check' });
    var cb = el('input', { type: 'checkbox', id: 'all-dates' });
    cb.checked = state.allDates;
    cb.addEventListener('change', function () { state.allDates = cb.checked; lastDay = 0; show(); });
    lab.appendChild(cb);
    lab.appendChild(document.createTextNode('Show the whole year at once'));
    box.appendChild(lab);
  }

  // ---------------------------------------------------------- place panel
  function nearest(hex) {
    var ring = docs.hexes.features[hex].geometry.coordinates[0];
    var x = 0;
    var y = 0;
    ring.slice(1).forEach(function (p) { x += p[0] / (ring.length - 1); y += p[1] / (ring.length - 1); });
    var here = new maplibregl.LngLat(x, y);
    var best = null;
    docs.places.features.concat(docs.peaks.features).forEach(function (f) {
      var d = here.distanceTo(new maplibregl.LngLat(f.geometry.coordinates[0], f.geometry.coordinates[1]));
      if (!best || d < best.d) best = { d: d, name: f.properties.name };
    });
    var mi = best.d / 1609.344;
    return mi < 6 ? 'Around ' + best.name : Math.round(mi) + ' miles from ' + best.name;
  }

  function drawPlace(d) {
    var box = $('place');
    var top = box.scrollTop;
    box.textContent = '';
    if (state.hex === null) {
      box.appendChild(el('h2', {}, 'Pick a place'));
      box.appendChild(el('p', {}, 'Click anywhere on the map to list the species recorded there around this date.'));
      return;
    }
    box.appendChild(el('h2', {}, nearest(state.hex)));
    if (first[state.hex]) box.appendChild(el('p', {}, 'Season opens about ' + Flight.label(first[state.hex]) + '.'));
    var rows = data.speciesAt(state.hex, d, 7, mask);
    box.appendChild(el('p', {}, rows.length
      ? rows.length + ' species within a week of ' + Flight.label(d) + ', all years:'
      : 'No records within a week of ' + Flight.label(d) + '.'));
    var ol = el('ol');
    rows.slice(0, 15).forEach(function (r) {
      var li = el('li');
      li.appendChild(el('i', { class: 'dot ' + (r.taxon.butterfly ? 'b' : 'm') }));
      var b = el('button', { type: 'button', title: 'Show only this species' }, title(r.taxon));
      b.addEventListener('click', function () { pickSpecies(r.taxon.i); });
      li.appendChild(b);
      li.appendChild(el('span', { class: 'n' }, num(r.n)));
      ol.appendChild(li);
    });
    box.appendChild(ol);
    if (rows.length > 15) box.appendChild(el('p', { class: 'note' }, 'and ' + (rows.length - 15) + ' more.'));
    box.scrollTop = top;
  }

  // ---------------------------------------------------------- timeline
  function weekly(daily, row) {
    var out = new Array(52).fill(0);
    for (var d = 0; d < DAYS; d++) out[Math.min(51, Math.floor(d / 7))] += daily[row * DAYS + d];
    return out;
  }

  function drawSeason() {
    var s = $('season');
    var w = s.clientWidth;
    s.textContent = '';
    var pad = 8; // half the slider thumb
    var all = data.daily(mask, 1, function () { return 0; });
    var wk = weekly(all, 0);
    var max = Math.max.apply(null, wk) || 1;
    var bw = (w - 2 * pad) / 52;
    wk.forEach(function (v, i) {
      var h = 42 * v / max;
      s.appendChild(svg('rect', { x: pad + i * bw, y: 44 - h, width: Math.max(1, bw - 1.5), height: h, rx: 1.5, fill: Site.cssVar('--' + hue() + '2') }));
    });
    var months = $('months');
    if (!months.childElementCount) {
      Flight.MONTHS.forEach(function (m, i) {
        months.appendChild(el('span', { style: 'flex:' + Flight.LENGTHS[i] + ' 1 0' }, m));
      });
    }
    Array.from(months.children).forEach(function (c, i) { c.textContent = w < 480 ? Flight.MONTHS[i][0] : Flight.MONTHS[i]; });
  }

  function play(on) {
    state.playing = on;
    $('play').textContent = on ? 'Pause' : 'Play';
    if (!on) { lastDay = 0; show(); return; }
    var prev = null;
    requestAnimationFrame(function step(now) {
      if (!state.playing) return;
      if (prev !== null) {
        state.day += Math.min(0.1, (now - prev) / 1000) * +$('speed').value;
        if (state.day >= DAYS + 1) state.day -= DAYS;
      }
      prev = now;
      show();
      requestAnimationFrame(step);
    });
  }

  // ---------------------------------------------------------- elevation chart
  var plot = null;
  function bandName(i) {
    return i === BANDS.length - 1 ? 'Above ' + ft(BANDS[i]) : i === 0 ? 'Below ' + ft(BANDS[1]) : ft(BANDS[i]).replace(' ft', '') + ' to ' + ft(BANDS[i + 1]);
  }
  function drawClimb() {
    var s = $('climb');
    var w = s.clientWidth;
    var left = w < 560 ? 112 : 142;
    var rowH = 26;
    var H = BANDS.length * rowH + 24;
    s.textContent = '';
    s.setAttribute('height', H);
    $('climb-title').textContent = what() + ': flight activity by elevation through the year';
    var act = Flight.activity(bands, BANDS.length, 30, 7);
    var c = stops();
    var bw = (w - left) / 52;
    var table = $('climb-table');
    table.textContent = '';
    var head = table.appendChild(el('tr'));
    ['Elevation', 'Records', 'First flight', 'Busiest'].forEach(function (x) { head.appendChild(el('th', { scope: 'col' }, x)); });
    var ff = Flight.firstFlight(bands, BANDS.length, 30, data.meta.first_flight_quantile);
    BANDS.forEach(function (_, b) {
      var y = (BANDS.length - 1 - b) * rowH; // highest ground on top
      s.appendChild(svg('text', { x: left - 8, y: y + 17, 'text-anchor': 'end' }, bandName(b)));
      var total = 0;
      for (var d = 0; d < DAYS; d++) total += bands[b * DAYS + d];
      var peak = 0;
      for (var k = 0; k < 52; k++) {
        var v = act.values[b * DAYS + k * 7 + 3];
        if (v > act.values[b * DAYS + peak * 7 + 3]) peak = k;
        var r = svg('rect', { x: left + k * bw, y: y + 1, width: bw + 0.4, height: rowH - 2, fill: act.ok[b] ? mix(c, v) : 'none' });
        r.dataset.tip = bandName(b) + ', week of ' + Flight.label(k * 7 + 1) + ': ' + (act.ok[b] ? Math.round(v * 100) + '% of its peak' : 'too few records');
        s.appendChild(r);
      }
      var tr = table.appendChild(el('tr'));
      tr.appendChild(el('th', { scope: 'row' }, bandName(b)));
      [num(total), ff[b] ? Flight.label(ff[b]) : '–', act.ok[b] ? Flight.label(peak * 7 + 4) : '–'].forEach(function (x) { tr.appendChild(el('td', {}, x)); });
    });
    var at = 1;
    Flight.MONTHS.forEach(function (m, i) {
      s.appendChild(svg('text', { x: left + (at - 1) / DAYS * (w - left), y: H - 5 }, w < 640 ? m[0] : m));
      at += Flight.LENGTHS[i];
    });
    plot = { left: left, width: w - left, line: svg('line', { class: 'now', y1: 0, y2: BANDS.length * rowH }) };
    s.appendChild(plot.line);
    moveNow(Math.floor(state.day));
  }
  function moveNow(d) {
    if (!plot) return;
    var x = plot.left + (d - 0.5) / DAYS * plot.width;
    plot.line.setAttribute('x1', x);
    plot.line.setAttribute('x2', x);
  }
  function mix(c, v) {
    var k = Math.min(2, Math.floor(v * 3));
    return 'color-mix(in srgb, ' + c[k + 1] + ' ' + Math.round((v * 3 - k) * 100) + '%, ' + c[k] + ')';
  }

  // ---------------------------------------------------------- species search
  var active = -1;
  function pickSpecies(i) {
    state.species = i;
    $('species-input').value = i === null ? '' : title(data.taxa[i]);
    $('species-clear').hidden = i === null;
    closeList();
    reselect();
  }
  function closeList() {
    $('species-list').hidden = true;
    $('species-input').setAttribute('aria-expanded', 'false');
    $('species-input').removeAttribute('aria-activedescendant');
    active = -1;
  }
  function openList() {
    var list = $('species-list');
    var q = $('species-input').value;
    list.textContent = '';
    active = -1;
    var hits = data.search(q, 40);
    hits.forEach(function (t, k) {
      var li = el('li', { role: 'option', id: 'sp-' + k, 'aria-selected': 'false' });
      li.dataset.i = t.i;
      li.appendChild(el('i', { class: 'dot ' + (t.butterfly ? 'b' : 'm') }));
      var s = el('span', {}, title(t));
      if (t.common) s.appendChild(el('small', {}, t.name));
      li.appendChild(s);
      li.appendChild(el('small', {}, num(t.n)));
      list.appendChild(li);
    });
    if (!hits.length) list.appendChild(el('li', { class: 'none' }, 'No species by that name in this area.'));
    list.hidden = false;
    $('species-input').setAttribute('aria-expanded', 'true');
  }

  function bind() {
    var input = $('species-input');
    input.addEventListener('input', openList);
    input.addEventListener('focus', function () { input.select(); openList(); });
    input.addEventListener('blur', function () {
      closeList();
      input.value = state.species === null ? '' : title(data.taxa[state.species]);
    });
    input.addEventListener('keydown', function (ev) {
      var opts = $('species-list').querySelectorAll('li[data-i]');
      if (ev.key === 'Escape') { closeList(); return; }
      if (ev.key === 'Enter' && opts.length) { pickSpecies(+opts[Math.max(0, active)].dataset.i); ev.preventDefault(); return; }
      if (ev.key !== 'ArrowDown' && ev.key !== 'ArrowUp') return;
      ev.preventDefault();
      if ($('species-list').hidden) { openList(); return; }
      if (!opts.length) return;
      if (active >= 0) opts[active].setAttribute('aria-selected', 'false');
      active = (active + (ev.key === 'ArrowDown' ? 1 : -1) + opts.length) % opts.length;
      opts[active].setAttribute('aria-selected', 'true');
      opts[active].scrollIntoView({ block: 'nearest' });
      input.setAttribute('aria-activedescendant', opts[active].id);
    });
    // mousedown, not click: it runs before the input's blur closes the list
    $('species-list').addEventListener('mousedown', function (ev) {
      ev.preventDefault();
      var li = ev.target.closest('li[data-i]');
      if (li) { pickSpecies(+li.dataset.i); input.blur(); }
    });
    $('species-clear').addEventListener('click', function () { pickSpecies(null); });
    document.querySelectorAll('input[name="group"]').forEach(function (r) {
      r.addEventListener('change', function () { state.group = r.value; pickSpecies(null); });
    });
    document.querySelectorAll('input[name="view"]').forEach(function (r) {
      r.addEventListener('change', function () { state.view = r.value; review(); });
    });
    $('play').addEventListener('click', function () { play(!state.playing); });
    $('day').addEventListener('input', function () {
      state.day = +this.value; // before pausing, which redraws the slider
      play(false);
    });
    fm.map.on('click', function (ev) {
      var f = fm.map.queryRenderedFeatures(ev.point, { layers: ['hexes'] })[0];
      state.hex = f ? f.properties.hex : null;
      fm.pick(state.hex);
      drawPlace(Math.floor(state.day));
      if (f && window.innerWidth < 1000) $('place').scrollIntoView({ block: 'nearest', behavior: Site.prefersReducedMotion() ? 'auto' : 'smooth' });
    });
    fm.map.on('mousemove', 'hexes', function () { fm.map.getCanvas().style.cursor = 'pointer'; });
    fm.map.on('mouseleave', 'hexes', function () { fm.map.getCanvas().style.cursor = ''; });
    document.body.appendChild(tip);
    $('climb').addEventListener('pointermove', function (ev) {
      var t = ev.target.dataset.tip;
      tip.hidden = !t;
      if (!t) return;
      tip.textContent = t;
      tip.style.left = Math.min(ev.clientX + 12, window.innerWidth - tip.offsetWidth - 8) + 'px';
      tip.style.top = ev.clientY + 16 + 'px';
    });
    $('climb').addEventListener('pointerleave', function () { tip.hidden = true; });
    var width = window.innerWidth;
    window.addEventListener('resize', function () {
      if (window.innerWidth !== width) { width = window.innerWidth; drawSeason(); drawClimb(); }
    });
    Site.theme.onChange(function () { fm.hexRamp(stops()); drawLegend(); drawSeason(); drawClimb(); });
  }

  // ---------------------------------------------------------- start
  Site.ready.then(function () {
    var names = ['hexes', 'states', 'rivers', 'lakes', 'roads', 'places', 'peaks'];
    return Promise.all([
      Flight.load(function (p) { $('load-note').textContent = 'Loading the records, ' + Math.round(p * 100) + '%'; }),
      Site.loadJSON('data/relief.json')
    ].concat(names.map(function (n) { return Site.loadJSON('data/layers/' + n + '.geojson'); }))).then(function (res) {
      data = res[0];
      docs = { relief: res[1] };
      names.forEach(function (n, i) { docs[n] = res[i + 2]; });
      $('years').textContent = data.meta.years.join(' to ');
      fm = FlightMap.create(data, docs);
      Site.maps = { index: fm.map };
      window.Emergence = { state: state, data: data, show: function (d) { play(false); state.day = d; lastDay = 0; show(); } };
      return fm.ready;
    });
  }).then(function () {
    bind();
    reselect();
    $('load-note').hidden = true;
    if (!Site.prefersReducedMotion()) play(true);
    fm.map.once('idle', function () { document.documentElement.setAttribute('data-map-ready', '1'); });
    if (state.playing) document.documentElement.setAttribute('data-map-ready', '1');
  }).catch(function (err) {
    $('load-note').hidden = false;
    $('load-note').textContent = 'The map could not load: ' + err.message;
    throw err;
  });
})();
