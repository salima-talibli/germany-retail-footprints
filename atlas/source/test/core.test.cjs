const {
  test
} = require('node:test');
const assert = require('node:assert/strict');
const C = require('../core.js');
const catalog = require('../assets/catalog.json');
const detail = require('../assets/details.json');
const M = C.model(catalog);
const query = options => C.filter(M, {
  ...C.defaults,
  ...options
});
test('full and provisional views use distinct denominators and preserve missing values', () => {
  assert.deepEqual(C.statistics(query({}).rows), {
    n: 400,
    locations: 399,
    roof: 399,
    tag: 47,
    est: 251,
    missing: 102,
    review: 42,
    hornbach: 107,
    toom: 293
  });
  assert.deepEqual(C.statistics(query({
    canonical: true
  }).rows), {
    n: 399,
    locations: 399,
    roof: 398,
    tag: 47,
    est: 251,
    missing: 101,
    review: 42,
    hornbach: 107,
    toom: 292
  });
  assert.equal(C.area(null), 'Unavailable');
  assert.equal(C.area(0), '0.00 m²');
});
test('864 filter combinations agree with an independent row-by-row count', () => {
  const brands = ['', 'hornbach', 'toom'];
  const parking = ['', 'high_operator_match', 'medium_spatial_candidate', 'unavailable'];
  const roofs = ['', 'spatial_candidate', 'shared_building_footprint', 'weak_overlap_requires_review', 'shared_building_weak_overlap_review', 'unavailable'];
  const reasons = ['', 'any', 'shared', 'weak', 'duplicate', 'secondary'];
  let combinations = 0;
  for (const brand of brands) {
    for (const park of parking) {
      for (const roof of roofs) {
        for (const flag of reasons) {
          for (const canonical of [false, true]) {
            const rows = catalog.records.filter(r => {
              if (brand && r.brand !== brand || park && r.parking_confidence !== park || roof && r.roof_status !== roof) {
                return false;
              }
              if (canonical && !r.include_in_location_view) {
                return false;
              }
              const flags = {
                shared: r.roof_status.startsWith('shared'),
                weak: r.roof_status.includes('weak_overlap'),
                duplicate: r.duplicate_status === 'requires_review',
                secondary: !!r.secondary_facility_candidate
              };
              return !flag || (flag === 'any' ? Object.values(flags).some(Boolean) : flags[flag]);
            });
            const got = query({
              brand,
              parking: park,
              roof,
              flag,
              canonical
            }).rows;
            assert.deepEqual(new Set(got.map(r => r.source_id)), new Set(rows.map(r => r.source_id)));
            const stats = C.statistics(got);
            assert.equal(stats.tag, rows.filter(r => r.parking_area_m2 != null).length);
            assert.equal(stats.est, rows.filter(r => r.estimated_parking_area_m2 != null).length);
            assert.equal(stats.roof, rows.filter(r => r.roof_footprint_proxy_m2 != null).length);
            assert.equal(stats.missing, rows.filter(r => r.parking_area_m2 == null && r.estimated_parking_area_m2 == null).length);
            assert.equal(stats.locations, new Set(rows.map(r => r.canonical_location_id)).size);
            combinations++;
          }
        }
      }
    }
  }
  assert.equal(combinations, 864);
});
test('search handles exact cities, broad text, addresses, spelling and the Jülich alias', () => {
  assert.equal(query({
    q: 'Berlin'
  }).rows.length, 6);
  assert.equal(query({
    q: 'Berlin',
    scope: 'all'
  }).rows.length, 12);
  for (const q of ['10249 Berlin', '44 Hermann Blankenstein Strasse', 'osm/node/2642243462']) {
    assert.deepEqual(query({
      q
    }).rows.map(r => r.source_id), [C.CASES.berlin.id]);
  }
  assert.equal(query({
    q: 'Juelich'
  }).rows[0].source_id, 'osm/way/266739063');
  const alias = query({
    q: 'Jülich',
    canonical: true
  });
  assert.equal(alias.rows[0].source_id, C.CASES.julich.id);
  assert.equal(alias.aliases.get(C.CASES.julich.id).source_id, 'osm/way/266739063');
  assert.equal(query({
    q: 'zzzz xxyz'
  }).rows.length, 0);
});
test('the four examples, Berlin comparison and unresolved pairs resolve to their source objects', () => {
  for (const sort of ['name', 'roof', 'parking', 'review']) {
    const ids = new Set(query({
      sort
    }).rows.map(r => r.source_id));
    for (const c of Object.values(C.CASES)) {
      assert.ok(ids.has(c.id));
    }
  }
  const [hornbach, toom] = C.BERLIN.map(id => M.byId.get(id));
  assert.deepEqual([hornbach.city, toom.city], ['Berlin', 'Berlin']);
  assert.deepEqual([hornbach.roof_footprint_proxy_m2, hornbach.parking_area_m2, toom.roof_footprint_proxy_m2, toom.estimated_parking_area_m2], [13005.42, 9830.79, 19176.28, 11640.95]);
  const ber = detail[hornbach.index].evidence;
  assert.equal(ber.filter(e => e.kind === 'Roof').length, 11);
  assert.ok(ber.some(e => e.tags?.operator?.toLowerCase() === 'hornbach'));
  const pairs = new Set();
  for (const r of M.rows) {
    for (const [peer, distance] of r.peers) {
      assert.ok(M.byId.get(peer).peers.some(([id, d]) => id === r.source_id && d === distance));
      pairs.add([r.source_id, peer].sort().join('/'));
    }
  }
  assert.equal(pairs.size, 7);
  for (const [key, n] of Object.entries({
    any: 42,
    shared: 25,
    weak: 3,
    duplicate: 11,
    secondary: 9
  })) {
    assert.equal(query({
      flag: key
    }).rows.length, n);
  }
});
test('cluster members, accessible marker spacing, zoom anchor and scale are stable', () => {
  for (const m of [9, 32, 175, 820, 1800, 2700]) {
    const groups = C.grouped(M.rows, m, 37);
    const keys = groups => groups.map(g => g.rows.map(r => r.index).sort((a, b) => a - b).join('.')).sort();
    assert.deepEqual(keys(groups), keys(C.grouped([...M.rows].reverse(), m, 37)));
    assert.equal(groups.flatMap(g => g.rows).length, 400);
    for (let i = 0; i < groups.length; i++) {
      for (let j = 0; j < i; j++) {
        assert.ok(Math.hypot(groups[i].x - groups[j].x, groups[i].y - groups[j].y) / m >= 32);
      }
    }
  }
  const a = {
      x: 28,
      y: -130,
      m: 25
    },
    w = 800,
    h = 400,
    px = 102,
    py = 180;
  const b = C.zoom(a, 2, px, py, w, h, .002, 99999);
  assert.deepEqual(C.toScreen(a.x + (px - w / 2) * a.m, a.y + (py - h / 2) * a.m, b, w, h), [px, py]);
  assert.deepEqual(C.scaleBar(25, 90), {
    label: '2 km',
    px: 80
  });
});
test('view codes preserve camera, layers, highlighted feature, filters and comparison', () => {
  const s = {
    ...C.decodeState(''),
    q: 'Berlin',
    scope: 'all',
    canonical: true,
    sort: 'parking',
    color: 'brand',
    id: C.CASES.berlin.id,
    feature: 'way/123',
    cam: {
      x: 12.25,
      y: -134,
      m: .05234
    },
    prev: {
      x: 12345,
      y: 1200,
      m: 1400.5
    },
    panel: 'find',
    compare: true,
    group: null,
    layers: {
      ...C.defaultLayers(),
      context: false
    }
  };
  assert.deepEqual(C.decodeState(C.encodeState(s)), s);
  assert.equal(C.decodeState('#v=3&cam=Infinity,0,1&selected=javascript:xx&brand=invalid').cam, null);
  assert.equal(C.decodeState('#v=3&cam=0,0,-1').cam, null);
  assert.equal(C.decodeState('#search=Berlin&review=1').flag, 'any');
  assert.equal(C.osmUrl('javascript:alert(1)'), null);
});
test('CSV retains real zeros, explicit evidence fields, quotes and spreadsheet-safe text', () => {
  const source = M.rows[0];
  const line = C.csv([{
    ...source,
    name: '=literal "formula"',
    parking_area_m2: 0
  }], catalog.snapshot);
  assert.equal(line.charCodeAt(0), 0xfeff);
  assert.match(line, /candidate_peer_ids,requested_snapshot/);
  assert.ok(line.includes('"\'=literal ""formula"""'));
  assert.ok(line.includes('"0"'));
  assert.ok(line.includes('"' + catalog.snapshot + '"'));
  assert.equal(C.csv([], catalog.snapshot).split('\r\n').length, 1);
});
