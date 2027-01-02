/* The MapLibre map: relief, basemap lines, labels, hexagons and a WebGL layer that
   draws every record and lets the shader fade it by its age at the current date. */
(function () {
  'use strict';
  var RELIEF = ['relief_wide', 'relief']; // bottom first
  var TRAIL = 14; // days a sighting stays visible

  function css(v) { return Site.cssVar(v); }
  function rgb(hex) { return [1, 3, 5].map(function (i) { return parseInt(hex.slice(i, i + 2), 16) / 255; }); }

  var VERT = 'precision highp float; uniform mat4 m; uniform float day, size; attribute vec2 p; attribute vec2 a;' +
    'varying float v, g; void main(){ float age = mod(day - a.x + 366.0, 366.0);' +
    'v = a.y < 0.5 || age >= ' + TRAIL + '.0 ? 0.0 : 1.0 - age / ' + TRAIL + '.0; g = a.y;' +
    'gl_Position = v > 0.0 ? m * vec4(p, 0.0, 1.0) : vec4(2.0, 2.0, 2.0, 1.0);' +
    'gl_PointSize = size * (1.0 + 0.9 * max(0.0, 1.0 - age / 3.0)); }';
  var FRAG = 'precision mediump float; uniform vec3 cb, cm, ring; varying float v, g; void main(){' +
    'float r = length(gl_PointCoord - 0.5) * 2.0; if (r > 1.0) discard;' +
    'vec3 c = g < 1.5 ? cb : cm; c = mix(c, ring, smoothstep(0.72, 0.8, r));' +
    'float al = v * 0.92 * (1.0 - smoothstep(0.9, 1.0, r)); gl_FragColor = vec4(c * al, al); }';

  function dots(data) {
    var b = data.meta.bbox;
    var layer = {
      id: 'dots', type: 'custom', renderingMode: '2d', day: 1, visible: true, palette: null,
      pos: new Float32Array(data.n * 2), attr: new Float32Array(data.n * 2), dirty: true
    };
    for (var i = 0; i < data.n; i++) {
      var c = maplibregl.MercatorCoordinate.fromLngLat([
        b[0] + data.lon[i] / 65535 * (b[2] - b[0]), b[1] + data.lat[i] / 65535 * (b[3] - b[1])]);
      layer.pos[2 * i] = c.x; layer.pos[2 * i + 1] = c.y;
      layer.attr[2 * i] = data.day[i];
    }
    /** mask: 1 for each species drawn. Butterflies are 1 and moths 2 in the shader. */
    layer.select = function (mask) {
      for (var i = 0; i < data.n; i++) {
        var s = data.species[i];
        layer.attr[2 * i + 1] = mask[s] ? (data.taxa[s].butterfly ? 1 : 2) : 0;
      }
      layer.dirty = true;
    };
    layer.onAdd = function (map, gl) {
      function shader(type, src) {
        var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        return s;
      }
      layer.map = map;
      layer.prog = gl.createProgram();
      gl.attachShader(layer.prog, shader(gl.VERTEX_SHADER, VERT));
      gl.attachShader(layer.prog, shader(gl.FRAGMENT_SHADER, FRAG));
      gl.linkProgram(layer.prog);
      layer.u = {};
      ['m', 'day', 'size', 'cb', 'cm', 'ring'].forEach(function (n) { layer.u[n] = gl.getUniformLocation(layer.prog, n); });
      layer.loc = ['p', 'a'].map(function (n) { return gl.getAttribLocation(layer.prog, n); });
      layer.buf = [gl.createBuffer(), gl.createBuffer()];
      gl.bindBuffer(gl.ARRAY_BUFFER, layer.buf[0]);
      gl.bufferData(gl.ARRAY_BUFFER, layer.pos, gl.STATIC_DRAW);
      layer.dirty = true;
    };
    layer.render = function (gl, matrix) {
      if (!layer.visible) return;
      if (layer.dirty) {
        gl.bindBuffer(gl.ARRAY_BUFFER, layer.buf[1]);
        gl.bufferData(gl.ARRAY_BUFFER, layer.attr, gl.DYNAMIC_DRAW);
        layer.dirty = false;
      }
      gl.useProgram(layer.prog);
      gl.uniformMatrix4fv(layer.u.m, false, matrix);
      gl.uniform1f(layer.u.day, layer.day);
      var z = layer.map.getZoom();
      gl.uniform1f(layer.u.size, (window.devicePixelRatio || 1) * Math.max(4.5, Math.min(13, 4.5 + (z - 5) * 1.6)));
      gl.uniform3fv(layer.u.cb, layer.palette.b);
      gl.uniform3fv(layer.u.cm, layer.palette.m);
      gl.uniform3fv(layer.u.ring, layer.palette.ring);
      layer.loc.forEach(function (l, k) {
        gl.bindBuffer(gl.ARRAY_BUFFER, layer.buf[k]);
        gl.enableVertexAttribArray(l);
        gl.vertexAttribPointer(l, 2, gl.FLOAT, false, 0, 0);
      });
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      // Only the rows in the trailing window can be visible: draw that slice of the year.
      var hi = Math.min(366, Math.ceil(layer.day));
      var lo = Math.floor(layer.day) - TRAIL;
      gl.drawArrays(gl.POINTS, data.off[Math.max(0, lo)], data.off[hi] - data.off[Math.max(0, lo)]);
      if (lo < 0) gl.drawArrays(gl.POINTS, data.off[366 + lo], data.n - data.off[366 + lo]);
    };
    return layer;
  }

  /** Everything but the study area, to dim ground without records. */
  function outside(b) {
    var world = [[-180, -80], [180, -80], [180, 80], [-180, 80], [-180, -80]];
    var hole = [[b[0], b[1]], [b[0], b[3]], [b[2], b[3]], [b[2], b[1]], [b[0], b[1]]];
    return { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [world, hole] } };
  }

  // Zoom at which a label appears, by Natural Earth rank; the exceptions keep the
  // crowded corridors readable and let the gaps in the south and east show a name.
  var ZOOM_BY_RANK = { 0: 0, 1: 0, 2: 0, 3: 0, 4: 5, 5: 5.2, 6: 5.2, 7: 6.6, 8: 7.2, 9: 7.8, 10: 8.2 };
  var ZOOM_BY_NAME = { Spokane: 0, Bend: 0, Medford: 0, Victoria: 5, Vancouver: 7.5, Olympia: 6.2, Tacoma: 6.6, 'Coos Bay': 5.6, Redding: 5.2, 'Crescent City': 6 };

  function create(data, docs) {
    var b = data.meta.bbox;
    var map = new maplibregl.Map({
      container: 'map',
      style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': css('--surface-2') } }] },
      bounds: b, fitBoundsOptions: { padding: 4 },
      maxBounds: data.meta.map_bbox,
      maxZoom: 11, attributionControl: false, dragRotate: false, pitchWithRotate: false, cooperativeGestures: false
    });
    map.touchZoomRotate.disableRotation();
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    map.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'bottom-right');
    var layer = dots(data);
    var tags = [];
    function inside(doc) {
      return doc.features.filter(function (f) {
        var c = f.geometry.coordinates;
        return c[0] >= b[0] && c[0] <= b[2] && c[1] >= b[1] && c[1] <= b[3];
      });
    }

    function tag(f, cls, minZoom) {
      var el = document.createElement('div');
      el.className = 'tag ' + cls;
      el.textContent = f.properties.name;
      new maplibregl.Marker({ element: el, anchor: 'center' }).setLngLat(f.geometry.coordinates).addTo(map);
      tags.push({ el: el, z: minZoom });
    }
    function showTags() {
      var z = map.getZoom();
      tags.forEach(function (t) { t.el.style.display = z >= t.z ? '' : 'none'; });
    }

    function theme() {
      var dark = Site.theme.current() === 'dark';
      document.documentElement.toggleAttribute('data-dark', dark);
      layer.palette = { b: rgb(css('--bfly')), m: rgb(css('--moth')), ring: rgb(css('--halo')) };
      if (!map.getLayer('relief')) return;
      map.setPaintProperty('bg', 'background-color', css('--surface-2'));
      RELIEF.forEach(function (id) {
        map.setPaintProperty(id, 'raster-brightness-max', +css('--relief-bright'));
        map.setPaintProperty(id, 'raster-saturation', +css('--relief-sat'));
      });
      map.setPaintProperty('outside', 'fill-color', css('--surface-2'));
      map.setPaintProperty('lakes', 'fill-color', css('--water'));
      map.setPaintProperty('rivers', 'line-color', css('--water'));
      map.setPaintProperty('roads', 'line-color', css('--halo'));
      map.setPaintProperty('states', 'line-color', css('--label'));
      map.setPaintProperty('picked', 'line-color', css('--label'));
      map.triggerRepaint();
    }

    var ready = new Promise(function (resolve) {
      map.on('load', function () {
        RELIEF.forEach(function (id) {
          map.addSource(id, { type: 'image', url: new URL('data/' + id + '.jpg', document.baseURI).href, coordinates: docs.relief[id] });
          map.addLayer({ id: id, type: 'raster', source: id, paint: { 'raster-fade-duration': 0 } });
        });
        ['lakes', 'rivers', 'roads', 'states'].forEach(function (id) { map.addSource(id, { type: 'geojson', data: docs[id] }); });
        map.addSource('hexes', { type: 'geojson', data: docs.hexes, promoteId: 'hex' });
        map.addLayer({ id: 'lakes', type: 'fill', source: 'lakes' });
        map.addLayer({ id: 'rivers', type: 'line', source: 'rivers', paint: { 'line-width': ['interpolate', ['linear'], ['zoom'], 5, 0.7, 9, 2] } });
        map.addLayer({
          id: 'roads', type: 'line', source: 'roads',
          paint: { 'line-opacity': 0.75, 'line-width': ['interpolate', ['linear'], ['zoom'], 5, ['case', ['get', 'major'], 1, 0.35], 9, ['case', ['get', 'major'], 3, 1.5]] }
        });
        map.addLayer({
          id: 'hexes', type: 'fill', source: 'hexes',
          paint: {
            'fill-antialias': false, 'fill-color': 'rgba(0,0,0,0)',
            'fill-opacity': ['coalesce', ['feature-state', 'o'], 0]
          }
        });
        map.addSource('outside', { type: 'geojson', data: outside(b) });
        map.addLayer({ id: 'outside', type: 'fill', source: 'outside', paint: { 'fill-opacity': 0.55 } });
        map.addLayer({ id: 'states', type: 'line', source: 'states', paint: { 'line-width': 1.2, 'line-opacity': 0.7, 'line-dasharray': [4, 2] } });
        map.addLayer(layer);
        map.addLayer({ id: 'picked', type: 'line', source: 'hexes', filter: ['==', ['get', 'hex'], -1], paint: { 'line-width': 2.5 } });
        inside(docs.places).forEach(function (f) {
          var r = f.properties.rank;
          var n = f.properties.name;
          tag(f, r <= 4 ? 'city' : 'town', n in ZOOM_BY_NAME ? ZOOM_BY_NAME[n] : ZOOM_BY_RANK[r]);
        });
        inside(docs.peaks).forEach(function (f) { tag(f, 'peak', 6.3); });
        map.on('zoom', showTags);
        showTags();
        theme();
        resolve();
      });
    });
    Site.theme.onChange(theme);
    theme();

    return {
      map: map, dots: layer, ready: ready,
      pick: function (hex) { map.setFilter('picked', ['==', ['get', 'hex'], hex === null ? -1 : hex]); },
      /** Hexagon colours from feature-state v (0-1) along four colour stops. */
      hexRamp: function (stops) {
        map.setPaintProperty('hexes', 'fill-color', ['interpolate', ['linear'], ['coalesce', ['feature-state', 'v'], 0],
          0, stops[0], 0.34, stops[1], 0.67, stops[2], 1, stops[3]]);
      },
      setHex: function (i, v, o) { map.setFeatureState({ source: 'hexes', id: i }, { v: v, o: o }); }
    };
  }

  window.FlightMap = { create: create, TRAIL: TRAIL };
})();
