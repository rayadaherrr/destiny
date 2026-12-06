// Build-time script: projects Natural Earth (world-atlas, public domain) onto a
// Lambert azimuthal equal-area projection centred on Europe and writes SVG path
// strings + the projection constants the browser needs to place city dots.
import fs from "node:fs";
import * as topojson from "topojson-client";
import { presimplify, simplify, quantile } from "topojson-simplify";
import { geoAzimuthalEqualArea, geoPath, geoGraticule10 } from "d3-geo";

const out = process.argv[2];
const cities = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
let topo = JSON.parse(fs.readFileSync("node_modules/world-atlas/countries-50m.json", "utf8"));
topo = presimplify(topo);
topo = simplify(topo, quantile(topo, 0.42));

const LON0 = 6, LAT0 = 50;
const W = 1000, H = 820;
const pad = 40;
const projection = geoAzimuthalEqualArea().rotate([-LON0, -LAT0]);
// Frame = the cities we cover, plus a margin, so the dots fill the map.
const lons = cities.map((c) => c.lon), lats = cities.map((c) => c.lat);
const [w, e, s, n] = [Math.min(...lons) - 3, Math.max(...lons) + 4, Math.min(...lats) - 2, Math.max(...lats) + 2];
const frame = { type: "MultiPoint", coordinates: [[w, s], [e, s], [w, n], [e, n], [(w + e) / 2, n], [(w + e) / 2, s]] };
projection.fitExtent([[pad, pad], [W - pad, H - pad]], frame);
projection.clipExtent([[-40, -40], [W + 40, H + 40]]);

const path = geoPath(projection).digits(1);
const land = topojson.merge(topo, topo.objects.countries.geometries);
const borders = topojson.mesh(topo, topo.objects.countries, (a, b) => a !== b);

const data = {
  w: W, h: H,
  lon0: LON0, lat0: LAT0,
  k: projection.scale(),
  tx: projection.translate()[0], ty: projection.translate()[1],
  land: path(land),
  borders: path(borders),
  graticule: path(geoGraticule10()),
};

// Check: the browser-side formula must match d3 for every city.
const r = Math.PI / 180;
function project(lon, lat) {
  const l = (lon - LON0) * r, p = lat * r, p0 = LAT0 * r;
  const k = Math.sqrt(2 / (1 + Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * Math.cos(l)));
  const x = k * Math.cos(p) * Math.sin(l);
  const y = k * (Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * Math.cos(l));
  return [data.tx + data.k * x, data.ty - data.k * y];
}
let worst = 0;
for (const c of cities) {
  const a = projection([c.lon, c.lat]), b = project(c.lon, c.lat);
  worst = Math.max(worst, Math.hypot(a[0] - b[0], a[1] - b[1]));
  if (a[0] < 0 || a[0] > W || a[1] < 0 || a[1] > H) console.warn("off-frame:", c.id, a);
}
console.log("max projection mismatch (px):", worst.toFixed(4));
console.log("sizes:", { land: data.land.length, borders: data.borders.length, graticule: data.graticule.length });
fs.writeFileSync(out, JSON.stringify(data));
