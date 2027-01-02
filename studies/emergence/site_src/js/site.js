/* Shared page runtime. Load in <head> without defer so the saved theme applies
   before first paint. Page work must not edit this file; see docs/contract.md.

   Site.init({page, sources})  header, nav, footer, data-fig spans; returns Site.ready
   Site.addSources(ids)        after ready: add source ids to the footer list
   Site.retrievedOf(source)    upstream date for file: copies, else the fetch date
   Site.loadJSON(path)         cached fetch of a relative URL
   Site.cssVar(name)           resolved CSS custom property
   Site.theme                  current() / set(choice) / toggle() / onChange(cb)
   Site.fmt(value, unit)       display string from raw SI (units.json); null -> en dash
   Site.figure(id)             a figure from data/figures.json (after ready)
*/
(function () {
  'use strict';

  var Site = (window.Site = window.Site || {});
  var THEME_KEY = 'site-theme';
  var EN_DASH = '–';

  // ------------------------------------------------------------------ theme
  function storedTheme() {
    try { return localStorage.getItem(THEME_KEY); } catch (e) { return null; }
  }
  function applyTheme(choice) {
    if (choice === 'light' || choice === 'dark') document.documentElement.setAttribute('data-theme', choice);
    else document.documentElement.removeAttribute('data-theme');
  }
  applyTheme(storedTheme());

  var darkQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  function emitTheme() {
    document.dispatchEvent(new CustomEvent('site:themechange', { detail: { theme: Site.theme.current() } }));
  }
  Site.theme = {
    choice: function () { return document.documentElement.getAttribute('data-theme'); },
    current: function () {
      return Site.theme.choice() || (darkQuery && darkQuery.matches ? 'dark' : 'light');
    },
    set: function (choice) {
      try {
        if (choice) localStorage.setItem(THEME_KEY, choice); else localStorage.removeItem(THEME_KEY);
      } catch (e) { /* storage blocked: theme still applies for this page view */ }
      applyTheme(choice);
      emitTheme();
    },
    toggle: function () { Site.theme.set(Site.theme.current() === 'dark' ? 'light' : 'dark'); },
    onChange: function (cb) {
      document.addEventListener('site:themechange', function (ev) { cb(ev.detail.theme); });
    }
  };
  if (darkQuery && darkQuery.addEventListener) {
    darkQuery.addEventListener('change', function () { if (!Site.theme.choice()) emitTheme(); });
  }

  Site.cssVar = function (name, el) {
    return getComputedStyle(el || document.documentElement).getPropertyValue(name).trim();
  };

  Site.prefersReducedMotion = function () {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  };

  // ------------------------------------------------------------------ data
  var cache = {};
  Site.loadJSON = function (path) {
    if (!cache[path]) {
      cache[path] = fetch(path).then(function (r) {
        if (!r.ok) throw new Error(path + ': HTTP ' + r.status);
        return r.json();
      });
    }
    return cache[path];
  };

  // ------------------------------------------------------------------ formatting
  var display = {};
  function sig(x, digits) {
    if (x === 0) return '0';
    return Number(x.toPrecision(digits || 3)).toLocaleString('en-US', { maximumFractionDigits: 12 });
  }
  function one(value, spec) {
    var v = value * spec.factor;
    var text = sig(v, 3);
    if (spec.signed && v > 0) text = '+' + text;
    if (!spec.label) return text;
    return spec.label === '%' ? text + ' %' : text + ' ' + spec.label;
  }
  /** Primary display, e.g. "2.74 per 100 km²". */
  Site.fmt = function (value, unit) {
    if (value === null || value === undefined || Number.isNaN(value)) return EN_DASH;
    var d = display[unit];
    if (!d) return typeof value === 'number' ? sig(value, 3) : String(value);
    return one(value, d.primary);
  };
  /** Both units where a secondary exists, e.g. "107 km² (41.3 mi²)". */
  Site.fmt.both = function (value, unit) {
    var d = display[unit];
    if (value === null || value === undefined || !d || !d.secondary) return Site.fmt(value, unit);
    return one(value, d.primary) + ' (' + one(value, d.secondary) + ')';
  };

  // ------------------------------------------------------------------ figures
  var figures = {};
  Site.figure = function (id) { return figures[id]; };

  function badge(kind) {
    var b = document.createElement('span');
    b.className = 'badge';
    b.setAttribute('data-kind', kind);
    b.textContent = kind;
    b.title = {
      measured: 'Observed, or taken as published by the source',
      modelled: 'Computed here from measured inputs by a stated method',
      estimated: 'Order of magnitude, wide uncertainty'
    }[kind] || kind;
    return b;
  }

  function fillFigures(root) {
    root.querySelectorAll('[data-fig]').forEach(function (el) {
      var fig = figures[el.getAttribute('data-fig')];
      if (!fig) { el.textContent = EN_DASH; return; }
      var key = el.getAttribute('data-key');
      var field = el.getAttribute('data-field');
      var text;
      if (field === 'label') text = fig.label;
      else if (field === 'note') text = fig.note || '';
      else {
        var v = key ? (fig.values || {})[key] : fig.value;
        text = Site.fmt.both(v, fig.unit);
      }
      el.textContent = text;
      if (!field && el.getAttribute('data-badge') !== 'off') el.appendChild(badge(fig.kind));
      el.title = fig.label + (fig.note ? ' — ' + fig.note : '');
    });
  }
  Site.badge = badge;

  // ------------------------------------------------------------------ chrome
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function renderHeader(site, page) {
    var header = document.getElementById('site-header');
    if (!header) return;
    header.textContent = '';
    var skip = el('a', { class: 'skip-link', href: '#main' }, 'Skip to content');
    var bar = el('div', { class: 'site-bar' });
    bar.appendChild(el('a', { class: 'site-title', href: 'index.html' }, site.title));
    var nav = el('nav', { class: 'site-nav', 'aria-label': 'Pages' });
    site.pages.forEach(function (p) {
      var a = el('a', { href: p.file }, p.title);
      if (p.id === page) a.setAttribute('aria-current', 'page');
      nav.appendChild(a);
    });
    bar.appendChild(nav);
    var btn = el('button', { type: 'button', class: 'theme-toggle' });
    function label() {
      var dark = Site.theme.current() === 'dark';
      btn.textContent = dark ? 'Light' : 'Dark';
      btn.setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
    }
    btn.addEventListener('click', function () { Site.theme.toggle(); });
    Site.theme.onChange(label);
    label();
    bar.appendChild(btn);
    header.appendChild(skip);
    header.appendChild(bar);
  }

  // When the data left the publisher: upstream_retrieved for a vendored (file:)
  // copy, otherwise the fetch date the ETL recorded.
  Site.retrievedOf = function (s) {
    return /^file:/.test(s.url || '') ? (s.upstream_retrieved || null) : (s.retrieved || null);
  };

  function renderFooter(site, sources, ids) {
    var footer = document.getElementById('site-footer');
    if (!footer) return;
    footer.textContent = '';
    var inner = el('div', { class: 'footer-inner' });
    if (ids.length) {
      inner.appendChild(el('strong', {}, 'Data on this page'));
      var ul = el('ul');
      ids.forEach(function (id) {
        var s = sources[id];
        var li = el('li');
        var a = el('a', { href: 'sources.html#' + encodeURIComponent(id) }, s ? s.name : id);
        li.appendChild(a);
        if (s) li.appendChild(document.createTextNode(' — ' + s.publisher + ', ' + s.license +
          (Site.retrievedOf(s) ? ', retrieved ' + Site.retrievedOf(s) : '')));
        ul.appendChild(li);
      });
      inner.appendChild(ul);
    }
    inner.appendChild(el('div', {}, 'Built ' + site.build_date + ' from ' + site.git_sha + '.'));
    footer.appendChild(inner);
  }

  // Site.ready exists before init runs, so page scripts may load in any order.
  var resolveReady, rejectReady;
  Site.ready = new Promise(function (res, rej) { resolveReady = res; rejectReady = rej; });
  Site.ready.catch(function () { /* reported in #main by init */ });

  Site.init = function (opts) {
    opts = opts || {};
    var ids = (opts.sources || []).slice();
    Site.page = opts.page;
    var loading = Promise.all([
      Site.loadJSON('data/site.json'),
      Site.loadJSON('data/units.json'),
      Site.loadJSON('data/figures.json').catch(function () { return { figures: [] }; }),
      Site.loadJSON('data/sources.json').catch(function () { return { sources: [] }; })
    ]).then(function (res) {
      var site = res[0];
      display = res[1].display || {};
      res[2].figures.forEach(function (f) { figures[f.id] = f; });
      var byId = {};
      res[3].sources.forEach(function (s) { byId[s.id] = s; });
      Site.site = site;
      Site.sources = byId;
      renderHeader(site, opts.page);
      renderFooter(site, byId, ids);
      // Adds source ids to the footer (e.g. the sources of the layers a map shows).
      Site.addSources = function (more) {
        (more || []).forEach(function (id) { if (ids.indexOf(id) < 0) ids.push(id); });
        renderFooter(site, byId, ids);
      };
      fillFigures(document);
      document.documentElement.setAttribute('data-site-ready', '1');
      return Site;
    });
    loading.then(resolveReady, rejectReady);
    loading.catch(function (err) {
      var main = document.getElementById('main');
      if (main) main.insertBefore(el('p', { class: 'note', role: 'alert' }, 'Could not load site data: ' + err.message), main.firstChild);
    });
    return Site.ready;
  };
})();
