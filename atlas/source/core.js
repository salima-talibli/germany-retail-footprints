/* Pure data and cartographic functions shared by the viewer and regression tests. */
const AtlasCore = (() => {
  'use strict';

  const CASES = Object.freeze({
    berlin: {
      id: 'osm/node/2642243462',
      city: 'Berlin',
      title: 'Shared roof',
      note: 'toom · Hermann-Blankenstein-Straße'
    },
    sonneberg: {
      id: 'osm/node/684632141',
      city: 'Sonneberg',
      title: 'Shopping centre',
      note: 'toom · shared footprint'
    },
    garbsen: {
      id: 'osm/way/89133667',
      city: 'Garbsen',
      title: 'Weak overlap',
      note: 'HORNBACH · inspect the intersection'
    },
    julich: {
      id: 'osm/relation/3581506',
      city: 'Jülich',
      title: 'Linked records',
      note: 'toom · representative and member'
    }
  });
  const BERLIN = ['osm/way/288125111', CASES.berlin.id];
  const categories = {
    parking: {
      high_operator_match: ['Tag match', '#1b6691', 'circle'],
      medium_spatial_candidate: ['Spatial estimate', '#a26316', 'diamond'],
      unavailable: ['Unavailable', '#646e75', 'square']
    },
    brand: {
      hornbach: ['HORNBACH', '#a64720', 'square'],
      toom: ['toom', '#117366', 'circle']
    },
    roof: {
      spatial_candidate: ['Spatial candidate', '#176d61', 'circle'],
      shared_building_footprint: ['Shared building', '#655593', 'square'],
      weak_overlap_requires_review: ['Weak overlap', '#a84725', 'diamond'],
      shared_building_weak_overlap_review: ['Shared and weak', '#91475c', 'triangle'],
      unavailable: ['Unavailable', '#646e75', 'square']
    }
  };
  const flagLabels = {
    shared: 'Shared roof',
    weak: 'Weak roof overlap',
    duplicate: 'Unresolved duplicate',
    secondary: 'Possible secondary facility'
  };
  const defaults = {
    q: '',
    scope: 'smart',
    brand: '',
    parking: '',
    roof: '',
    flag: '',
    canonical: false,
    sort: 'name',
    color: 'parking'
  };
  const layerKeys = ['store', 'roof', 'parking', 'estimated_parking', 'context'];
  const defaultLayers = () => Object.fromEntries(layerKeys.map(k => [k, true]));
  const brandName = r => r.brand === 'hornbach' ? 'HORNBACH' : 'toom';
  const osmUrl = id => /^(?:osm\/)?(?:node|way|relation)\/[1-9]\d*$/.test(id || '') ? 'https://www.openstreetmap.org/' + id.replace(/^osm\//, '') : null;
  const tagKey = (r, mode) => mode === 'brand' ? r.brand : mode === 'roof' ? r.roof_status : r.parking_confidence;
  const flags = r => [...(r.roof_status.includes('shared') ? ['shared'] : []), ...(r.roof_status.includes('weak') ? ['weak'] : []), ...(r.duplicate_status === 'requires_review' ? ['duplicate'] : []), ...(r.secondary_facility_candidate ? ['secondary'] : [])];
  const norm = s => String(s ?? '').toLocaleLowerCase('de').replaceAll('ß', 'ss').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  const alternate = s => norm(String(s ?? '').toLocaleLowerCase('de').replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue'));
  const street = r => [r.street, r.house_number].filter(Boolean).join(' ');
  const address = r => [street(r), [r.postcode, r.city].filter(Boolean).join(' ')].filter(Boolean).join(' · ') || 'Address unavailable';
  const areaFmt = new Intl.NumberFormat('en-GB', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });
  const compactFmt = new Intl.NumberFormat('en-GB', {
    maximumFractionDigits: 0
  });
  const area = (n, exact = true) => n == null ? 'Unavailable' : (exact ? areaFmt : compactFmt).format(n) + ' m²';
  const coll = new Intl.Collator('de', {
    sensitivity: 'base',
    numeric: true
  });
  function model(catalog) {
    const rows = catalog.records,
      byId = new Map(),
      members = new Map(),
      search = new Map(),
      cities = new Set();
    rows.forEach((r, i) => {
      if (!osmUrl(r.source_id) || byId.has(r.source_id) || !Number.isFinite(r.x) || !Number.isFinite(r.y)) {
        throw Error('Invalid source index');
      }
      for (const [field, kind] of [['brand', 'brand'], ['roof_status', 'roof'], ['parking_confidence', 'parking']]) {
        if (!categories[kind][r[field]]) {
          throw Error('Unknown classification in ' + r.source_id);
        }
      }
      r.index = i;
      byId.set(r.source_id, r);
      if (!members.has(r.canonical_location_id)) {
        members.set(r.canonical_location_id, []);
      }
      members.get(r.canonical_location_id).push(r);
      const fields = [r.name, brandName(r), r.city, r.street, r.house_number, r.postcode, r.source_id].join(' ');
      const city = [norm(r.city), alternate(r.city)].filter(Boolean);
      city.forEach(c => cities.add(c));
      search.set(r.source_id, {
        city,
        text: norm(fields) + ' ' + alternate(fields)
      });
    });
    if (rows.some(r => !byId.has(r.canonical_location_id))) {
      throw Error('Invalid representative reference');
    }
    return {
      rows,
      byId,
      members,
      search,
      cities
    };
  }
  function filter(m, s) {
    const q = norm(s.q),
      tokens = q.split(' ').filter(Boolean);
    const exactCity = !!q && (s.scope === 'city' || s.scope === 'smart' && m.cities.has(q));
    const match = r => {
      const info = m.search.get(r.source_id);
      if (exactCity) {
        return info.city.some(c => s.scope === 'city' ? tokens.every(t => c.includes(t)) : c === q);
      }
      return tokens.every(t => info.text.includes(t));
    };
    const aliases = new Map();
    const rows = m.rows.filter(r => {
      if (s.canonical && !r.include_in_location_view || s.brand && r.brand !== s.brand || s.parking && r.parking_confidence !== s.parking || s.roof && r.roof_status !== s.roof) {
        return false;
      }
      if (s.flag) {
        const f = flags(r);
        if (s.flag === 'any' ? !f.length : !f.includes(s.flag)) {
          return false;
        }
      }
      if (!tokens.length || match(r)) {
        return true;
      }
      const peer = s.canonical && m.members.get(r.canonical_location_id).find(match);
      if (peer) {
        aliases.set(r.source_id, peer);
        return true;
      }
      return false;
    });
    function rank(r) {
      if (s.sort === 'roof') {
        return r.roof_footprint_proxy_m2 ?? -1;
      }
      if (s.sort === 'parking') {
        return r.parking_area_m2 ?? r.estimated_parking_area_m2 ?? -1;
      }
      return flags(r).length;
    }
    rows.sort((a, b) => (s.sort === 'name' ? 0 : rank(b) - rank(a)) || coll.compare(a.city || '\uffff', b.city || '\uffff') || coll.compare(a.name, b.name) || coll.compare(a.source_id, b.source_id));
    return {
      rows,
      aliases,
      exactCity: exactCity && s.scope === 'smart'
    };
  }
  function statistics(rows) {
    const s = {
      n: rows.length,
      locations: new Set(rows.map(r => r.canonical_location_id)).size,
      roof: 0,
      tag: 0,
      est: 0,
      missing: 0,
      review: 0,
      hornbach: 0,
      toom: 0
    };
    for (const r of rows) {
      s[r.brand]++;
      if (r.roof_footprint_proxy_m2 != null) {
        s.roof++;
      }
      if (r.parking_area_m2 != null) {
        s.tag++;
      } else if (r.estimated_parking_area_m2 != null) {
        s.est++;
      } else {
        s.missing++;
      }
      if (flags(r).length) {
        s.review++;
      }
    }
    return s;
  }
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const union = (a, b) => [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])];
  const moveBox = (b, x, y) => [b[0] + x, b[1] + y, b[2] + x, b[3] + y];
  const fieldBounds = rows => rows.reduce((b, r) => union(b, [r.x, r.y, r.x, r.y]), [Infinity, Infinity, -Infinity, -Infinity]);
  function fit(b, w, h, pad = 36, minSpan = 100) {
    return {
      x: (b[0] + b[2]) / 2,
      y: (b[1] + b[3]) / 2,
      m: Math.max(Math.max(minSpan, b[2] - b[0]) / Math.max(36, w - 2 * pad), Math.max(minSpan, b[3] - b[1]) / Math.max(36, h - 2 * pad))
    };
  }
  const toScreen = (x, y, c, w, h) => [(x - c.x) / c.m + w / 2, (y - c.y) / c.m + h / 2];
  function zoom(c, f, px, py, w, h, lo, hi) {
    const m = clamp(c.m / f, lo, hi);
    return {
      m,
      x: c.x + (px - w / 2) * (c.m - m),
      y: c.y + (py - h / 2) * (c.m - m)
    };
  }
  function grouped(rows, m, px = 35) {
    // Fixed world grid and stable identifiers keep group membership independent of pan and list sort.
    const step = m * px,
      cells = new Map();
    for (const r of rows) {
      const k = Math.floor(r.x / step) + ',' + Math.floor(r.y / step);
      if (!cells.has(k)) {
        cells.set(k, []);
      }
      cells.get(k).push(r);
    }
    const mean = rs => ({
      rows: rs,
      x: rs.reduce((v, r) => v + r.x, 0) / rs.length,
      y: rs.reduce((v, r) => v + r.y, 0) / rs.length
    });
    const list = [...cells.values()].map(rs => mean(rs.sort((a, b) => a.index - b.index))).sort((a, b) => a.x - b.x || a.y - b.y);
    const out = [];
    for (const q of list) {
      let merge = q;
      for (let i = out.length - 1; i >= 0; i--) {
        if (Math.hypot(merge.x - out[i].x, merge.y - out[i].y) < step * .88) {
          merge = mean(merge.rows.concat(out[i].rows));
          out.splice(i, 1);
          i = out.length;
        }
      }
      out.push(merge);
    }
    return out;
  }
  function decode(encoded, units = 100, close = true) {
    const bytes = atob(encoded);
    let i = 0;
    function read() {
      let n = 0,
        m = 1;
      while (i < bytes.length) {
        const b = bytes.charCodeAt(i++);
        n += (b & 127) * m;
        if (b < 128) {
          return n;
        }
        m *= 128;
        if (m > 2 ** 49) {
          break;
        }
      }
      throw Error('Invalid geometry');
    }
    const signed = n => n % 2 ? -(n + 1) / 2 : n / 2;
    const parts = [];
    for (let g = read(); g > 0; g--) {
      const count = read();
      let x = 0,
        y = 0;
      for (let j = 0; j < count; j++) {
        x += signed(read());
        y += signed(read());
        parts.push((j ? 'L' : 'M') + x / units + ' ' + y / units);
      }
      if (close) {
        parts.push('Z');
      }
    }
    if (i !== bytes.length) {
      throw Error('Unexpected geometry data');
    }
    return parts.join('');
  }
  function scaleBar(m, w = 90) {
    const max = m * w,
      p = 10 ** Math.floor(Math.log10(max));
    const v = [1, 2, 5, 10].map(n => n * p).filter(n => n <= max).pop() || p;
    return {
      px: v / m,
      label: v >= 1000 ? v / 1000 + ' km' : v >= 1 ? v + ' m' : Math.round(v * 100) + ' cm'
    };
  }
  function csv(rows, snapshot) {
    const cols = ['source_id', 'canonical_location_id', 'include_in_location_view', 'name', 'brand', 'street', 'house_number', 'postcode', 'city', 'roof_footprint_proxy_m2', 'roof_status', 'parking_area_m2', 'estimated_parking_area_m2', 'parking_confidence', 'review_reasons', 'duplicate_status', 'secondary_facility_candidate', 'candidate_peer_ids', 'requested_snapshot'];
    function quote(v) {
      let t = String(v ?? '');
      if (/^\s*[=+\-@]|^[\t\r\n]/.test(t)) {
        t = "'" + t;
      }
      return '"' + t.replaceAll('"', '""') + '"';
    }
    return '\ufeff' + [cols.join(','), ...rows.map(r => cols.map(k => quote(k === 'review_reasons' ? flags(r).join('|') : k === 'candidate_peer_ids' ? r.peers.map(p => p[0]).join('|') : k === 'requested_snapshot' ? snapshot : r[k])).join(','))].join('\r\n');
  }
  const camStr = c => c ? [c.x.toFixed(3), c.y.toFixed(3), c.m.toFixed(6)].join(',') : '';
  function parseCam(value) {
    if (!value) {
      return null;
    }
    const v = value.split(',').map(Number);
    if (v.length !== 3 || !v.every(Number.isFinite) || Math.abs(v[0]) > 2500000 || Math.abs(v[1]) > 2500000 || v[2] < .0001 || v[2] > 50000) {
      return null;
    }
    return {
      x: v[0],
      y: v[1],
      m: v[2]
    };
  }
  function encodeState(s) {
    const p = new URLSearchParams({
      v: '3'
    });
    for (const [k, def] of Object.entries(defaults)) {
      if (s[k] !== def) {
        p.set(k, String(s[k]));
      }
    }
    if (s.id) {
      p.set('selected', s.id);
    }
    if (s.feature) {
      p.set('feature', s.feature);
    }
    if (s.cam) {
      p.set('cam', camStr(s.cam));
    }
    if (s.prev) {
      p.set('return', camStr(s.prev));
    }
    p.set('layers', layerKeys.filter(k => s.layers[k]).join(','));
    if (s.panel === 'find' && s.id) {
      p.set('panel', 'find');
    }
    if (s.group?.length) {
      p.set('group', s.group.join('|'));
    }
    if (s.compare) {
      p.set('compare', '1');
    }
    return '#' + p.toString();
  }
  function decodeState(hash) {
    const p = new URLSearchParams(String(hash || '').replace(/^.*?#/, ''));
    const s = {
      ...defaults,
      id: null,
      feature: null,
      layers: defaultLayers(),
      cam: null,
      prev: null,
      group: null,
      compare: false,
      panel: 'evidence'
    };
    s.q = (p.get('q') ?? p.get('search') ?? '').slice(0, 180);
    const valid = {
      brand: ['', ...Object.keys(categories.brand)],
      parking: ['', ...Object.keys(categories.parking)],
      roof: ['', ...Object.keys(categories.roof)],
      flag: ['', 'any', ...Object.keys(flagLabels)],
      scope: ['smart', 'all', 'city'],
      sort: ['name', 'roof', 'parking', 'review'],
      color: Object.keys(categories)
    };
    for (const [k, allowed] of Object.entries(valid)) {
      const v = p.get(k);
      if (allowed.includes(v)) {
        s[k] = v;
      }
    }
    s.canonical = ['1', 'true'].includes(p.get('canonical'));
    if (p.get('review') === '1' && !s.flag) {
      s.flag = 'any';
    }
    const id = p.get('selected'),
      f = p.get('feature');
    if (osmUrl(id)) {
      s.id = id;
    }
    if (osmUrl(f)) {
      s.feature = f;
    }
    if (p.has('layers')) {
      const on = new Set(p.get('layers').split(','));
      for (const k of layerKeys) {
        s.layers[k] = on.has(k);
      }
    }
    s.cam = parseCam(p.get('cam'));
    s.prev = parseCam(p.get('return'));
    s.compare = p.get('compare') === '1';
    if (p.get('panel') === 'find') {
      s.panel = 'find';
    }
    if (p.get('group')) {
      s.group = p.get('group').split('|').filter(x => osmUrl(x)).slice(0, 400);
    }
    return s;
  }
  return {
    CASES,
    BERLIN,
    categories,
    flagLabels,
    defaults,
    layerKeys,
    defaultLayers,
    brandName,
    osmUrl,
    tagKey,
    flags,
    address,
    street,
    area,
    model,
    filter,
    statistics,
    clamp,
    union,
    moveBox,
    fieldBounds,
    fit,
    toScreen,
    zoom,
    grouped,
    decode,
    scaleBar,
    csv,
    encodeState,
    decodeState
  };
})();
if (typeof module !== 'undefined' && module.exports) {
  module.exports = AtlasCore;
}
