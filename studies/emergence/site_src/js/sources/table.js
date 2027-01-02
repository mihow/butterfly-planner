/* Sources page: fills the three tables from sources.json, layers.json, figures.json. */
(function () {
  'use strict';

  function cell(row, content) {
    var td = document.createElement('td');
    if (content instanceof Node) td.appendChild(content); else td.textContent = content == null ? '–' : String(content);
    row.appendChild(td);
    return td;
  }

  function link(href, text) {
    var a = document.createElement('a');
    a.href = href;
    a.textContent = text;
    a.rel = 'noopener';
    return a;
  }

  Site.ready.then(function () {
    return Promise.all([
      Site.loadJSON('data/sources.json'),
      Site.loadJSON('data/layers.json'),
      Site.loadJSON('data/figures.json')
    ]);
  }).then(function (res) {
    var reg = res[0], layers = res[1].layers, figs = res[2].figures;

    var tbody = document.querySelector('#sources-table tbody');
    reg.sources.forEach(function (s) {
      var tr = document.createElement('tr');
      tr.id = s.id;
      var name = document.createElement('div');
      var href = /^https?:/.test(s.url) ? s.url : s.upstream_url;
      name.appendChild(href ? link(href, s.name) : document.createTextNode(s.name));
      if (/^file:/.test(s.url)) {
        var note = document.createElement('div');
        note.className = 'src-note';
        note.textContent = (s.origin === 'project' ? 'Project input: ' : 'Vendored copy: ') +
          s.url.replace(/^file:/, '');
        name.appendChild(note);
      }
      if (s.attribution) {
        var credit = document.createElement('div');
        credit.className = 'src-note';
        credit.textContent = s.attribution;
        name.appendChild(credit);
      }
      var id = document.createElement('span');
      id.className = 'src-id';
      id.textContent = s.id;
      name.appendChild(id);
      cell(tr, name);
      cell(tr, s.publisher);
      cell(tr, s.license_url ? link(s.license_url, s.license) : s.license);
      cell(tr, Site.retrievedOf(s));
      cell(tr, s.used_for);
      cell(tr, layers.filter(function (l) { return l.sources.indexOf(s.id) >= 0; }).map(function (l) { return l.title; }).join('; ') || '–');
      tbody.appendChild(tr);
    });
    if (location.hash) {
      var t = document.getElementById(decodeURIComponent(location.hash.slice(1)));
      if (t) t.scrollIntoView();
    }

    var mbody = document.querySelector('#methods-table tbody');
    reg.methods.forEach(function (m) {
      var tr = document.createElement('tr');
      tr.id = 'method-' + m.id;
      cell(tr, m.id);
      cell(tr, m.summary);
      var code = document.createElement('code');
      code.textContent = m.code;
      cell(tr, code);
      mbody.appendChild(tr);
    });

    var fbody = document.querySelector('#figures-table tbody');
    figs.forEach(function (f) {
      var tr = document.createElement('tr');
      var label = document.createElement('div');
      label.textContent = f.label;
      label.appendChild(Site.badge(f.kind));
      cell(tr, label);
      if (f.values) {
        var ul = document.createElement('ul');
        ul.className = 'fig-values';
        Object.keys(f.values).forEach(function (k) {
          var li = document.createElement('li');
          li.textContent = k + ': ' + Site.fmt.both(f.values[k], f.unit);
          ul.appendChild(li);
        });
        cell(tr, ul);
      } else {
        cell(tr, Site.fmt.both(f.value, f.unit));
      }
      var srcs = document.createElement('span');
      f.source_ids.forEach(function (id, i) {
        if (i) srcs.appendChild(document.createTextNode(', '));
        srcs.appendChild(link('#' + id, id));
      });
      cell(tr, srcs);
      cell(tr, f.method_id ? link('#method-' + f.method_id, f.method_id) : '–');
      fbody.appendChild(tr);
    });
  });
})();
