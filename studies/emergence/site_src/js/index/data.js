/* Loads the record columns and answers questions about them. No DOM, no map.
   Records are ordered by day; day d is rows off[d - 1] to off[d]. */
(function () {
  'use strict';
  var DAYS = 366;
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var LENGTHS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  var TYPES = { '<u2': Uint16Array, '<u1': Uint8Array };

  function decode(col) {
    var bin = atob(col.data);
    var bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TYPES[col.dtype](bytes.buffer);
  }

  function load(onProgress) {
    return Site.loadJSON('data/records/index.json').then(function (ix) {
      var done = 0;
      return Promise.all(ix.columns.map(function (c) {
        return Site.loadJSON('data/records/' + c + '.json').then(function (col) {
          onProgress(++done / ix.columns.length);
          return decode(col);
        });
      })).then(function (cols) { return new Flights(ix, cols); });
    });
  }

  function Flights(ix, cols) {
    var self = this;
    self.meta = ix;
    self.n = ix.count;
    self.off = ix.day_offsets;
    ix.columns.forEach(function (c, i) { self[c] = cols[i]; });
    self.taxa = ix.species.map(function (s, i) {
      return { i: i, id: s[0], name: s[1], common: s[2], family: s[3], butterfly: !!s[4], n: 0 };
    });
    for (var i = 0; i < self.n; i++) self.taxa[self.species[i]].n++;
    self.day = new Uint16Array(self.n);
    for (var d = 1; d <= DAYS; d++) self.day.fill(d, self.off[d - 1], self.off[d]);
  }

  /** 1 for each species in the selection {group, species}. */
  Flights.prototype.mask = function (sel) {
    return Uint8Array.from(this.taxa, function (t) {
      if (sel.species !== null) return t.i === sel.species ? 1 : 0;
      return sel.group === 'both' || (sel.group === 'butterflies') === t.butterfly ? 1 : 0;
    });
  };

  /** Records per day for each of `rows` classes: Float32Array(rows * 366). */
  Flights.prototype.daily = function (mask, rows, classOf) {
    var out = new Float32Array(rows * DAYS);
    for (var i = 0; i < this.n; i++) {
      if (!mask[this.species[i]]) continue;
      var c = classOf(i);
      if (c >= 0) out[c * DAYS + this.day[i] - 1]++;
    }
    return out;
  };

  /** Circular Gaussian smoothing of one year in place at row r of `a`. */
  function smoothRow(a, r, sigma, out) {
    var half = Math.ceil(sigma * 3);
    var k = [];
    var sum = 0;
    for (var j = -half; j <= half; j++) { var w = Math.exp(-(j * j) / (2 * sigma * sigma)); k.push(w); sum += w; }
    var o = r * DAYS;
    for (var d = 0; d < DAYS; d++) {
      var v = a[o + d];
      if (!v) continue;
      for (j = -half; j <= half; j++) out[o + (d + j + DAYS) % DAYS] += v * k[j + half] / sum;
    }
  }

  /** Each row smoothed and divided by its own peak; rows under `min` records are null. */
  function activity(daily, rows, min, sigma) {
    var out = new Float32Array(daily.length);
    var ok = new Uint8Array(rows);
    for (var r = 0; r < rows; r++) {
      var total = 0;
      for (var d = 0; d < DAYS; d++) total += daily[r * DAYS + d];
      if (total < min) continue;
      ok[r] = 1;
      smoothRow(daily, r, sigma, out);
      var peak = 0;
      for (d = 0; d < DAYS; d++) peak = Math.max(peak, out[r * DAYS + d]);
      for (d = 0; d < DAYS; d++) out[r * DAYS + d] /= peak;
    }
    return { values: out, ok: ok };
  }

  /** Day by which a share `q` of a row's records had occurred; 0 when under `min`. */
  function firstFlight(daily, rows, min, q) {
    var out = new Uint16Array(rows);
    for (var r = 0; r < rows; r++) {
      var total = 0;
      for (var d = 0; d < DAYS; d++) total += daily[r * DAYS + d];
      if (total < min) continue;
      var run = 0;
      for (d = 0; d < DAYS; d++) { run += daily[r * DAYS + d]; if (run >= q * total) { out[r] = d + 1; break; } }
    }
    return out;
  }

  /** Species seen in hexagon `hex` within `half` days of `day`: [{taxon, n}], most first. */
  Flights.prototype.speciesAt = function (hex, day, half, mask) {
    var counts = new Map();
    for (var k = -half; k <= half; k++) {
      var d = (day - 1 + k + DAYS) % DAYS + 1;
      for (var i = this.off[d - 1]; i < this.off[d]; i++) {
        if (this.hex[i] === hex && mask[this.species[i]]) counts.set(this.species[i], (counts.get(this.species[i]) || 0) + 1);
      }
    }
    var taxa = this.taxa;
    return Array.from(counts, function (e) { return { taxon: taxa[e[0]], n: e[1] }; })
      .sort(function (a, b) { return b.n - a.n || a.taxon.name.localeCompare(b.taxon.name); });
  };

  Flights.prototype.search = function (q, limit) {
    var words = q.toLowerCase().split(/\s+/).filter(Boolean);
    return this.taxa.filter(function (t) {
      var text = (t.common + ' ' + t.name + ' ' + t.family).toLowerCase();
      return words.every(function (w) { return text.indexOf(w) >= 0; });
    }).sort(function (a, b) { return b.n - a.n; }).slice(0, limit);
  };

  function label(day) {
    var m = 0;
    while (day > LENGTHS[m]) day -= LENGTHS[m++];
    return MONTHS[m] + ' ' + day;
  }

  window.Flight = { DAYS: DAYS, MONTHS: MONTHS, LENGTHS: LENGTHS, load: load, activity: activity, firstFlight: firstFlight, label: label };
})();
