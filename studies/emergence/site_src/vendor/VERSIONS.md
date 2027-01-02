# Vendored libraries

Pinned third-party files, committed unmodified so the site makes no external
requests. `*.md` files are not published. Checksums are asserted by
`tests/test_site_invariants.py`.

| File | Library and version | Licence | Source URL | sha256 |
|---|---|---|---|---|
| `maplibre/maplibre-gl.js` | MapLibre GL JS 4.7.1 | BSD-3-Clause | https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js | `be9633c4d870e26fb37f1cfe5c5a77181667114003ea16207ac7850d8da8add1` |
| `maplibre/maplibre-gl.css` | MapLibre GL JS 4.7.1 | BSD-3-Clause | https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css | `576b085fdd9487a65a19215328c1e086c07ce5bf6da09b666b3806d3d008dae9` |
| `maplibre/LICENSE.txt` | MapLibre GL JS 4.7.1 licence | | https://unpkg.com/maplibre-gl@4.7.1/LICENSE.txt | `ee5fc05a0677eaf69601d2c7db0d9ecd6cc27c3abc1d0733bc9ed34707cf8ef2` |

## Use

```html
<link rel="stylesheet" href="vendor/maplibre/maplibre-gl.css">
<script src="vendor/maplibre/maplibre-gl.js"></script>   <!-- global: maplibregl -->
```


`maplibre-gl.js` starts its worker from a blob URL. Under a content security policy
that forbids blob workers, vendor the `maplibre-gl-csp.js` / `-csp-worker.js` pair
from the same release instead.

To upgrade: download the new files from the URLs above with the new version, compare
against a second CDN (jsDelivr), update this table and run `make ci e2e`.
