const {
  test
} = require('node:test');
const assert = require('node:assert/strict');
const {
  openAtlas
} = require('./dom.cjs');
const C = require('../core.js');
const catalog = require('../assets/catalog.json');
const bundles = require('../assets/details.json');
const byText = (root, label) => root.querySelectorAll('button').find(e => e.textContent === label);
const pick = (a, key) => a.el('cases').querySelectorAll('button').find(b => b.dataset.case === key).click();
const layer = (a, id) => a.el('layers').querySelectorAll('input').find(i => i.value === id);
const toggle = (a, id, on) => {
  const i = layer(a, id);
  i.checked = on;
  i.fire('change');
};
const camera = a => a.params().get('cam').split(',').map(Number);
test('the compiled offline interface handles exact/broad search, combined filters, empty results, reset and CSV', async () => {
  const a = openAtlas();
  assert.deepEqual(['kN', 'kRoof', 'kTag', 'kEst', 'kMiss'].map(k => Number(a.el(k).textContent)), [400, 399, 47, 251, 102]);
  assert.equal(a.el('filterControls').hidden, true);
  a.el('filterBtn').click();
  assert.equal(a.el('filterBtn').getAttribute('aria-expanded'), 'true');
  a.change('search', 'Berlin');
  assert.equal(a.el('kN').textContent, '6');
  a.change('scope', 'all');
  assert.equal(a.el('kN').textContent, '12');
  a.change('scope', 'smart');
  a.change('brand', 'toom');
  a.change('parking', 'medium_spatial_candidate');
  assert.equal(a.el('kN').textContent, '1');
  a.el('exportBtn').click();
  const csv = await a.blobs.at(-1).text();
  assert.ok(csv.includes(C.CASES.berlin.id));
  assert.equal(csv.split('\r\n').length, 2);
  a.change('roof', 'unavailable');
  assert.equal(a.el('kN').textContent, '0');
  assert.ok(a.el('fit').disabled);
  assert.match(a.el('results').textContent, /No matching records/);
  a.el('exportBtn').click();
  assert.equal((await a.blobs.at(-1).text()).split('\r\n').length, 1);
  byText(a.el('results'), 'Clear filters').click();
  assert.equal(a.el('kN').textContent, '400');
  a.el('reviewQueue').click();
  assert.equal(a.el('kN').textContent, '42');
  a.el('reviewQueue').click();
  a.change('canonical', true);
  assert.equal(a.el('kN').textContent, '399');
  assert.equal(a.el('kMiss').textContent, '101');
  a.el('reset').click();
  assert.equal(a.el('filterControls').hidden, true);
  assert.equal(a.el('canonical').checked, false);
  assert.equal(a.el('kN').textContent, '400');
});
test('all four case buttons open the intended object under all four sorts and under unrelated filters', () => {
  const a = openAtlas();
  for (const sort of ['name', 'roof', 'parking', 'review']) {
    for (const [key, entry] of Object.entries(C.CASES)) {
      a.el('reset').click();
      a.change('sort', sort);
      a.change('search', 'Hagen');
      pick(a, key);
      assert.equal(a.params().get('selected'), entry.id);
      assert.equal(a.el('siteHeading').textContent, entry.city);
      assert.equal(a.params().get('sort') || 'name', sort);
      assert.equal(a.el('search').value, '');
      if (key === 'garbsen') {
        assert.equal(a.params().get('feature'), 'way/1442837993');
      }
      a.el('backResults').click();
      assert.equal(a.params().get('selected'), null);
    }
  }
});
test('all 400 site inspectors, every source polygon and all 884 feature rows work', () => {
  const a = openAtlas();
  let associations = 0;
  for (const [i, r] of catalog.records.entries()) {
    a.navigate('#v=3&selected=' + encodeURIComponent(r.source_id));
    assert.equal(a.params().get('selected'), r.source_id);
    const source = a.el('detailPane').querySelector('.sourceid').querySelector('a');
    assert.equal(source.href, C.osmUrl(r.source_id));
    assert.equal(source.rel, 'noopener noreferrer');
    let buttons = a.el('detailPane').querySelectorAll('.feature-btn');
    assert.equal(buttons.length, bundles[i].evidence.length);
    const paths = a.el('local').querySelectorAll('[data-feature]');
    assert.equal(paths.length, buttons.length);
    const ids = buttons.map(b => b.dataset.featureButton);
    for (const id of ids) {
      buttons = a.el('detailPane').querySelectorAll('.feature-btn');
      buttons.find(b => b.dataset.featureButton === id).click();
      const f = bundles[i].evidence.find(e => e.id === id);
      assert.equal(a.params().get('feature'), id);
      assert.equal(a.el('activeEvidence').querySelector('a').href, C.osmUrl(id));
      assert.strictEqual(a.el('overlayWorld').querySelector('path').getAttribute('d'), C.decode(f.p));
      if (f.cut) {
        assert.equal(a.el('overlayWorld').querySelectorAll('path').at(-1).getAttribute('d'), C.decode(f.cut, catalog.overlapUnits));
      }
      if (f.weak) {
        assert.match(a.el('activeEvidence').textContent, /Weak overlap/);
      }
      associations++;
    }
  }
  assert.equal(associations, 884);
  assert.deepEqual(a.errors, []);
});
test('Garbsen source and overlap zoom, conditional legend, layer toggles, camera and portable view restoration', async () => {
  const a = openAtlas({
    clipboard: false
  });
  a.change('search', 'Garbsen');
  a.el('minus').click();
  const overview = camera(a);
  pick(a, 'garbsen');
  assert.match(a.el('activeEvidence').textContent, /0\.0999 m²/);
  assert.match(a.el('legend').textContent, /Store–roof overlap/);
  assert.doesNotMatch(a.el('legend').textContent, /Estimated parking/);
  const atSite = camera(a);
  byText(a.el('activeEvidence'), 'Zoom to overlap').click();
  assert.ok(camera(a)[2] < atSite[2]);
  toggle(a, 'context', false);
  assert.doesNotMatch(a.el('legend').textContent, /Nearby context/);
  a.el('shareBtn').click();
  await a.el('copyCode').click().completion;
  assert.match(a.el('shareStatus').textContent, /selected/);
  assert.equal(a.document.selectedText, a.el('viewCode').value);
  const code = a.el('viewCode').value,
    savedCam = camera(a);
  a.el('reset').click();
  a.el('viewCode').value = 'invalid';
  a.el('openCode').click();
  assert.match(a.el('shareStatus').textContent, /Paste a view code/);
  a.el('viewCode').value = code;
  a.el('openCode').click();
  assert.deepEqual(camera(a), savedCam);
  assert.equal(layer(a, 'context').checked, false);
  assert.equal(a.params().get('feature'), 'way/1442837993');
  assert.equal(a.el('search').value, 'Garbsen');
  toggle(a, 'roof', false);
  assert.equal(a.params().get('feature'), null);
  assert.equal(a.el('activeEvidence'), null);
  a.el('backResults').click();
  assert.deepEqual(camera(a), overview);
  assert.equal(a.el('search').value, 'Garbsen');
});
test('same-scale Berlin diagrams and object links distinguish direct tag support from a spatial estimate', async () => {
  const a = openAtlas();
  a.el('compareBtn').click();
  assert.ok(a.el('compareDialog').open);
  const cards = a.el('comparison').querySelectorAll('article');
  assert.equal(cards.length, 2);
  assert.match(cards[0].textContent, /9,830\.79 m²/);
  assert.match(cards[0].textContent, /operator=Hornbach/);
  assert.match(cards[1].textContent, /11,640\.95 m²/);
  assert.match(cards[1].textContent, /shared building/);
  const scales = cards.map(c => c.querySelector('g').getAttribute('transform').split('scale(')[1]);
  assert.equal(scales[0], scales[1]);
  assert.equal(a.params().get('compare'), '1');
  const reopened = openAtlas({
    hash: a.loc.hash
  });
  assert.equal(reopened.el('compareDialog').open, true);
  byText(cards[0], 'Inspect this store').click();
  assert.equal(a.params().get('selected'), C.BERLIN[0]);
  assert.ok(!a.el('compareDialog').open);
  a.el('methodsBtn').click();
  assert.equal(a.el('exactTime').textContent, catalog.snapshot);
  a.el('boundarySource').click();
  assert.equal(a.document.download, 'germany-boundary-source.zip');
  const bytes = new Uint8Array(await a.blobs.at(-1).arrayBuffer());
  assert.equal(String.fromCharCode(...bytes.slice(0, 2)), 'PK');
  a.el('shareBtn').click();
  await a.el('copyCode').click().completion;
  assert.ok(a.getCopied().startsWith('#v=3'));
});
test('all seven unresolved pairs and the Jülich member are navigable in both directions', () => {
  const a = openAtlas();
  const pairs = new Set();
  for (const row of catalog.records) {
    for (const [peer, dist] of row.peers) {
      a.navigate('#v=3&selected=' + encodeURIComponent(row.source_id));
      const btn = a.el('detailPane').querySelectorAll('.related-btn').find(e => e.textContent.includes(peer));
      assert.ok(btn.textContent.includes(dist.toFixed(2) + ' m'));
      btn.click();
      assert.equal(a.params().get('selected'), peer);
      pairs.add([row.source_id, peer].sort().join('|'));
    }
  }
  assert.equal(pairs.size, 7);
  a.el('reset').click();
  a.change('canonical', true);
  a.change('search', 'Juelich');
  assert.match(a.el('results').textContent, /Member match/);
  a.el('results').querySelector('button').click();
  assert.equal(a.params().get('selected'), C.CASES.julich.id);
  a.el('detailPane').querySelector('.related-btn').click();
  assert.equal(a.params().get('selected'), 'osm/way/266739063');
});
test('keyboard navigation, cluster membership and previous extent survive a site drill-down', () => {
  const a = openAtlas();
  let marks = a.el('markers').querySelectorAll('[data-mark]');
  assert.equal(marks.filter(n => n.getAttribute('tabindex') === '0').length, 1);
  const start = marks[0];
  start.focus();
  start.fire('keydown', {
    key: 'ArrowRight'
  });
  assert.equal(a.document.activeElement, marks[1]);
  const group = marks.find(e => e.getAttribute('aria-label').includes('Inspect cluster'));
  group.fire('keydown', {
    key: 'Enter'
  });
  assert.match(a.el('clusterHeading').textContent, /records in this cluster/);
  const extent = camera(a),
    groupIds = a.params().get('group');
  a.el('clusterPane').querySelector('.result-row').click();
  assert.ok(a.params().get('selected'));
  a.el('backResults').click();
  assert.deepEqual(camera(a), extent);
  assert.equal(a.params().get('group'), groupIds);
  assert.ok(!a.el('clusterPane').hidden);
  byText(a.el('clusterPane'), 'Zoom to group').click();
  assert.ok(camera(a)[2] < extent[2]);
  a.el('home').click();
  a.el('results').fire('keydown', {
    key: 'End'
  });
  assert.match(a.el('resultPage').textContent, /Page 29 of 29/);
  a.document.activeElement.fire('keydown', {
    key: 'Home'
  });
  assert.match(a.el('resultPage').textContent, /Page 1 of 29/);
  a.el('results').fire('keydown', {
    key: 'Enter'
  });
  assert.ok(a.params().get('selected'));
  a.el('map').fire('keydown', {
    key: 'Escape'
  });
  assert.equal(a.params().get('selected'), null);
});
test('synthetic desktop and phone pointer input pans, pinches, selects map evidence and returns to the inspector', () => {
  const a = openAtlas({
      w: 810,
      h: 490,
      screen: 1300
    }),
    map = a.el('map');
  const original = camera(a);
  map.fire('wheel', {
    clientX: 150,
    clientY: 155,
    deltaY: -1
  });
  assert.ok(camera(a)[2] < original[2]);
  function pointer(target, kind, id, x, y, type = 'touch') {
    target.fire(kind, {
      pointerId: id,
      clientX: x,
      clientY: y,
      pointerType: type,
      button: 0
    });
  }
  const start = camera(a);
  pointer(map, 'pointerdown', 1, 100, 100, 'mouse');
  pointer(map, 'pointermove', 1, 142, 100, 'mouse');
  pointer(map, 'pointerup', 1, 142, 100, 'mouse');
  assert.ok(camera(a)[0] < start[0]);
  a.el('reset').click();
  a.resize(365, 340, 390);
  assert.equal(map.getAttribute('viewBox'), '0 0 365 340');
  let old = camera(a);
  pointer(map, 'pointerdown', 1, 100, 120);
  pointer(map, 'pointerdown', 2, 190, 120);
  pointer(map, 'pointermove', 2, 240, 120);
  pointer(map, 'pointerup', 2, 240, 120);
  pointer(map, 'pointerup', 1, 100, 120);
  assert.ok(camera(a)[2] < old[2]);
  pick(a, 'berlin');
  assert.equal(a.document.scrolled.id, 'mapPanel');
  const feature = a.el('local').querySelector('[data-feature]');
  pointer(feature, 'pointerdown', 3, 80, 90);
  pointer(map, 'pointerup', 3, 80, 90);
  assert.equal(a.params().get('feature'), feature.getAttribute('data-feature'));
  a.el('jumpEvidence').click();
  assert.equal(a.document.scrolled.id, 'inspector');
  a.el('jump').click();
  assert.equal(a.document.activeElement.id, 'search');
  const previous = camera(a);
  pointer(map, 'pointerdown', 4, 150, 90);
  pointer(map, 'pointercancel', 4, 150, 90);
  assert.deepEqual(camera(a), previous);
  a.resize(810, 490, 1300);
  assert.equal(map.getAttribute('viewBox'), '0 0 810 490');
});
