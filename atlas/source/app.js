/* Bind controls to one view state. OSM attributes are added as DOM text. */
(() => {
  'use strict';

  const C = AtlasCore,
    D = AtlasDrawing,
    $ = id => document.getElementById(id);
  const read = id => JSON.parse($(id).textContent);
  function node(tag, text, cls) {
    const e = document.createElement(tag);
    if (text != null) {
      e.textContent = text;
    }
    if (cls) {
      e.className = cls;
    }
    return e;
  }
  function button(label, cls, action) {
    const e = node('button', label, cls);
    e.type = 'button';
    e.addEventListener('click', action);
    return e;
  }
  function sourceLink(id) {
    const url = C.osmUrl(id),
      e = node(url ? 'a' : 'span', id);
    if (url) {
      e.href = url;
      e.target = '_blank';
      e.rel = 'noopener noreferrer';
    }
    return e;
  }
  function notice(t, warn = false) {
    return node('p', t, 'notice' + (warn ? ' warning' : ''));
  }
  const say = t => {
    $('announce').textContent = t;
  };
  const mobile = () => window.matchMedia('(max-width:740px)').matches;
  const safeFocus = e => e?.focus({
    preventScroll: true
  });
  function goToMap() {
    safeFocus($('map'));
    $('mapPanel').scrollIntoView({
      block: 'start'
    });
  }
  function saveBlob(blob, name) {
    const url = URL.createObjectURL(blob),
      a = node('a');
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }
  try {
    const catalog = read('catalog'),
      basemap = read('baseData'),
      model = C.model(catalog),
      cache = new Map();
    const forms = ['scope', 'brand', 'parking', 'roof', 'flag', 'sort', 'color'],
      PAGE = 14;
    let state = C.decodeState(location.hash),
      matches,
      page = 0,
      map = null,
      legendKey = '',
      previousDialogFocus = null,
      timer = null;
    const getRow = () => model.byId.get(state.id);
    const getFeature = () => {
      const r = getRow();
      return r ? detail(r).evidence.find(e => e.id === state.feature) : null;
    };
    const city = r => r.city || model.members.get(r.canonical_location_id)?.find(x => x.city)?.city || '';
    function detail(r) {
      if (!cache.has(r.index)) {
        if (cache.size >= 6) {
          cache.delete(cache.keys().next().value);
        }
        cache.set(r.index, D.decodeDetail(read('site-' + r.index), catalog.overlapUnits));
      }
      return cache.get(r.index);
    }
    function currentHash() {
      return C.encodeState({
        ...state,
        cam: map?.cam || state.cam,
        compare: $('compareDialog').open
      });
    }
    function remember() {
      clearTimeout(timer);
      timer = setTimeout(() => {
        try {
          history.replaceState(null, '', currentHash());
        } catch {/* A view code is also available in a standalone file. */}
      }, 100);
    }
    function syncForms() {
      $('search').value = state.q;
      for (const k of forms) {
        $(k).value = state[k];
      }
      $('canonical').checked = state.canonical;
      for (const i of $('layers').querySelectorAll('input')) {
        i.checked = !!state.layers[i.value];
      }
    }
    function compute() {
      matches = C.filter(model, state);
    }
    function setScene() {
      const r = getRow(),
        s = r ? {
          row: r,
          detail: detail(r),
          feature: getFeature()
        } : null;
      map.setScene(matches.rows, s, state.layers, state.color);
    }
    function activeFilters() {
      return ['brand', 'parking', 'roof', 'flag'].filter(k => state[k]).length + Number(state.canonical) + Number(state.scope !== 'smart');
    }
    function stats() {
      const s = C.statistics(matches.rows);
      $('kN').textContent = s.n;
      $('kLoc').textContent = s.locations + ' provisional ' + (s.locations === 1 ? 'ID' : 'IDs') + ' represented';
      $('recordLabel').textContent = state.canonical ? 'Filtered provisional locations' : 'Filtered source records';
      $('kRoof').textContent = s.roof;
      $('kRoofSub').textContent = 'of ' + s.n + ' filtered · ' + (s.n ? (100 * s.roof / s.n).toFixed(1) + '%' : '—');
      $('kTag').textContent = s.tag;
      $('kEst').textContent = s.est;
      $('kMiss').textContent = s.missing;
      $('parkingDen').textContent = '· ' + s.n + ' filtered';
      const bar = $('parkingBar');
      bar.replaceChildren();
      for (const [n, color] of [[s.tag, '#1b6691'], [s.est, '#a26316'], [s.missing, '#646e75']]) {
        const strip = node('i');
        strip.style.width = (s.n ? 100 * n / s.n : 0) + '%';
        strip.style.backgroundColor = color;
        bar.appendChild(strip);
      }
      $('mapScope').textContent = s.hornbach + ' HORNBACH · ' + s.toom + ' toom';
      const review = state.flag ? C.filter(model, {
        ...state,
        flag: ''
      }).rows.filter(r => C.flags(r).length).length : s.review;
      $('reviewQueue').textContent = state.flag === 'any' ? 'Show all review statuses' : 'Review ' + review + ' flagged ' + (review === 1 ? 'record' : 'records');
      $('reviewQueue').disabled = !review;
      $('reviewQueue').setAttribute('aria-pressed', String(state.flag === 'any'));
      const active = activeFilters();
      $('filterLabel').textContent = active ? 'Filters (' + active + ')' : 'Filters';
      $('filterSummary').hidden = !active && !state.q;
      $('filterText').textContent = matches.exactCity ? 'Exact city matches' : state.q ? 'Matching search terms' : active + ' active ' + (active === 1 ? 'filter' : 'filters');
      $('fit').disabled = !matches.rows.length;
    }
    function rowButton(r, alias, action) {
      const b = button('', 'result-row', action);
      b.dataset.source = r.source_id;
      b.setAttribute('aria-current', String(r.source_id === state.id));
      b.append(node('strong', (city(r) || r.name || C.brandName(r)) + ' · ' + C.brandName(r)));
      const line = alias ? 'Member match · ' + C.address(alias) : C.street(r) || r.postcode || r.source_id;
      b.append(node('small', line));
      if (state.sort === 'parking') {
        const n = r.parking_area_m2 ?? r.estimated_parking_area_m2;
        b.append(node('small', n == null ? 'Parking unavailable' : C.area(n) + ' · ' + C.categories.parking[r.parking_confidence][0], 'rank'));
      }
      if (state.sort === 'roof') {
        b.append(node('small', C.area(r.roof_footprint_proxy_m2) + ' · ' + C.categories.roof[r.roof_status][0], 'rank'));
      }
      if (state.sort === 'review' && C.flags(r).length) {
        b.append(node('small', C.flags(r).map(k => C.flagLabels[k]).join(' · '), 'rank'));
      }
      return b;
    }
    function results() {
      const n = matches.rows.length,
        count = Math.max(1, Math.ceil(n / PAGE));
      page = C.clamp(page, 0, count - 1);
      const el = $('results');
      el.replaceChildren();
      el.setAttribute('tabindex', '0');
      $('resultCount').textContent = n + ' ' + (n === 1 ? 'result' : 'results');
      $('resultPage').textContent = n ? 'Page ' + (page + 1) + ' of ' + count : '';
      $('pager').hidden = n <= PAGE;
      $('pagePrev').disabled = page === 0;
      $('pageNext').disabled = page + 1 >= count;
      if (!n) {
        const e = node('div', null, 'empty');
        e.append(node('strong', 'No matching records'), node('p', 'Change your search terms or clear the filters.'), button('Clear filters', 'text-btn', clearFilters));
        el.appendChild(e);
        return;
      }
      for (const r of matches.rows.slice(page * PAGE, (page + 1) * PAGE)) {
        el.appendChild(rowButton(r, matches.aliases.get(r.source_id), () => choose(r, {
          scroll: true
        })));
      }
    }
    function displayPanes() {
      const group = state.group?.length && !state.id,
        inspecting = !!state.id && state.panel !== 'find';
      $('finder').hidden = !!group || inspecting;
      $('detailPane').hidden = !inspecting;
      $('clusterPane').hidden = !group;
      $('findTab').setAttribute('aria-pressed', String(!group && !inspecting));
      $('evidenceTab').setAttribute('aria-pressed', String(inspecting));
      $('evidenceTab').disabled = !state.id;
      $('backResults').hidden = !state.id && !group;
      $('groupBack').hidden = !group;
      $('jumpEvidence').hidden = !state.id;
      $('siteFit').hidden = !state.id;
    }
    function legend(local) {
      const selected = local ? getFeature() : null,
        site = local ? detail(getRow()) : null;
      const key = local ? ['site', state.id, selected?.id, ...Object.values(state.layers)].join('|') : state.color;
      if (legendKey === key) {
        return;
      }
      legendKey = key;
      const box = $('legend');
      box.replaceChildren();
      const add = (label, cls, style) => {
        const t = node('span'),
          i = node('i', null, 'key ' + cls);
        Object.assign(i.style, style);
        t.append(i, document.createTextNode(label));
        box.appendChild(t);
      };
      if (local) {
        if (state.layers.store) {
          add('Store', 'circle', {
            background: '#fffef5',
            border: '2px solid #263c36'
          });
        }
        if (state.layers.roof && site.shapes.roof) {
          add('Roof', 'square', {
            background: '#b0a1cc',
            border: '1px solid #634d83'
          });
        }
        if (state.layers.parking && site.shapes.parking) {
          add('Tag match', 'square', {
            background: '#91c0d3',
            border: '1px solid #1b648a'
          });
        }
        if (state.layers.estimated_parking && site.shapes.estimated_parking) {
          add('Estimated parking', 'square', {
            background: 'repeating-linear-gradient(45deg,#f5ddb4 0 3px,#986016 3px 5px)'
          });
        }
        if (state.layers.context && site.context.length) {
          add('Nearby context', 'square', {
            background: '#dce3d9',
            border: '1px solid #88998a'
          });
        }
        if (selected) {
          add('Selected feature', 'square', {
            border: '2px dashed #a62952'
          });
        }
        if (selected?.intersection) {
          add('Store–roof overlap', 'square', {
            background: '#ad2a55',
            border: '1px solid #83173e'
          });
        }
        if (!box.children.length) {
          box.append(node('span', 'Site layers are hidden. Select a layer to show it.'));
        }
      } else {
        for (const [name, col, shape] of Object.values(C.categories[state.color])) {
          add(name, shape, {
            background: col
          });
        }
        box.append(node('span', 'Cluster rings show the mix · numbers count records', 'group-note'));
      }
    }
    function mapMode(local) {
      const r = getRow(),
        f = getFeature();
      $('layers').hidden = !local;
      $('colorWrap').hidden = local;
      $('mapTitle').textContent = local ? city(r) || r.name || 'Selected site' : state.group?.length && !state.id ? 'Cluster inspection' : state.q || activeFilters() ? 'Filtered map' : 'National overview';
      $('mapSub').textContent = local ? [C.brandName(r), C.street(r) || C.categories.roof[r.roof_status][0]].filter(Boolean).join(' · ') : 'Germany · 16 federal states';
      $('mapCaption').textContent = local ? f?.weak ? 'Weak overlap · outline enlarged for visibility' : 'Extracted local polygons · grid north' : 'ETRS89 / UTM 32N';
      if (local) {
        const d = detail(r);
        for (const ck of $('layers').querySelectorAll('input')) {
          const k = ck.value;
          ck.checked = !!state.layers[k];
          ck.disabled = k === 'context' ? !d.context.length : k === 'store' ? false : !d.shapes[k];
          ck.parentElement.title = ck.disabled ? 'No geometry in this layer for this record' : '';
        }
      }
      legend(local);
    }
    function clearFilterFields() {
      for (const k of ['q', 'scope', 'brand', 'parking', 'roof', 'flag', 'canonical']) {
        state[k] = C.defaults[k];
      }
    }
    function refreshFilter(fit = true) {
      compute();
      if (state.id && !matches.rows.some(r => r.source_id === state.id)) {
        state.id = null;
        state.feature = null;
        state.prev = null;
        state.panel = 'find';
      }
      state.group = null;
      page = 0;
      stats();
      results();
      displayPanes();
      if (state.id) {
        renderDetails();
      }
      setScene();
      if (fit && !state.id) {
        map.setCamera(matches.rows.length ? map.fieldCamera(matches.rows) : map.countryCamera(), false);
      } else {
        map.render();
      }
      remember();
    }
    function clearFilters() {
      clearFilterFields();
      state.id = null;
      state.feature = null;
      state.prev = null;
      state.group = null;
      state.panel = 'find';
      syncForms();
      refreshFilter(false);
      map.setCamera(map.countryCamera());
      safeFocus($('search'));
    }
    function choose(r, {
      feature = null,
      scroll = false,
      independent = false
    } = {}) {
      if (!r) {
        return;
      }
      const before = state.id ? state.prev : map.cam;
      let cleared = false;
      if (independent && !matches.rows.includes(r)) {
        clearFilterFields();
        syncForms();
        compute();
        stats();
        cleared = true;
      }
      if (!matches.rows.includes(r)) {
        return;
      }
      state.prev = cleared ? map.fieldCamera(matches.rows) : {
        ...(before || map.countryCamera())
      };
      state.id = r.source_id;
      if (!state.group?.includes(r.source_id)) {
        state.group = null;
      }
      state.panel = 'evidence';
      state.feature = detail(r).evidence.find(e => e.id === feature)?.id || null;
      if (state.feature) {
        state.layers[D.evLayer(getFeature())] = true;
      }
      page = Math.max(0, Math.floor(matches.rows.indexOf(r) / PAGE));
      results();
      displayPanes();
      renderDetails();
      setScene();
      map.setCamera(map.siteCamera(r, detail(r)));
      say('Selected ' + C.brandName(r) + ' ' + (city(r) || r.source_id) + (cleared ? '. Filters cleared to open this record.' : ''));
      if (scroll && mobile()) {
        goToMap();
      } else {
        safeFocus($('siteHeading'));
      }
    }
    function back(country = false) {
      const previousId = state.id,
        group = !country && previousId ? state.group : null;
      const c = country ? map.countryCamera() : state.prev || map.fieldCamera(matches.rows);
      state.id = null;
      state.feature = null;
      state.group = group;
      state.prev = group ? c : null;
      state.panel = 'find';
      results();
      displayPanes();
      if (group) {
        renderGroup();
      }
      setScene();
      map.setCamera(c);
      const previousRow = Array.from($('results').querySelectorAll('button')).find(b => b.dataset.source === previousId);
      safeFocus(country ? $('map') : group ? $('clusterHeading') : previousRow || $('results'));
    }
    function showGroup(rows) {
      state.prev = state.id ? state.prev : {
        ...map.cam
      };
      state.id = null;
      state.feature = null;
      state.group = rows.map(r => r.source_id);
      renderGroup();
      displayPanes();
      setScene();
      map.render();
      remember();
      say(rows.length + ' records in this cluster');
      if (mobile()) {
        $('inspector').scrollIntoView({
          block: 'start'
        });
      }
      safeFocus($('clusterHeading'));
    }
    function renderGroup() {
      const rows = (state.group || []).map(id => model.byId.get(id)).filter(Boolean);
      const e = $('clusterPane');
      e.replaceChildren();
      const h = node('h3', rows.length + ' records in this cluster', 'cluster-heading');
      h.id = 'clusterHeading';
      h.tabIndex = -1;
      const tally = C.statistics(rows),
        buttons = node('div', null, 'site-tools');
      buttons.append(button('Zoom to group', 'small', () => {
        const c = map.fieldCamera(rows);
        state.group = null;
        displayPanes();
        map.setCamera(c);
        if (mobile()) {
          goToMap();
        }
      }), button('All results', 'small', () => back()));
      e.append(h, node('p', tally.hornbach + ' HORNBACH · ' + tally.toom + ' toom', 'muted'), buttons);
      for (const r of rows) {
        e.appendChild(rowButton(r, null, () => choose(r, {
          scroll: true
        })));
      }
    }
    function highlight(id, fromMap = false) {
      const r = getRow();
      if (!r) {
        return;
      }
      const f = detail(r).evidence.find(e => e.id === id);
      if (!f) {
        return;
      }
      state.feature = f.id;
      state.panel = 'evidence';
      state.layers[D.evLayer(f)] = true;
      displayPanes();
      renderDetails();
      setScene();
      map.render();
      remember();
      say('Highlighted ' + f.kind + ' ' + f.id);
      if (fromMap && !mobile()) {
        $('activeEvidence')?.scrollIntoView({
          block: 'nearest'
        });
      }
      if (!fromMap) {
        safeFocus($('activeEvidence')?.querySelector('button'));
      }
    }
    function miniMetric(label, value, note) {
      const el = node('div', null, 'readout');
      el.append(node('span', label), node('b', value), node('small', note));
      return el;
    }
    function renderDetails() {
      const r = getRow();
      if (!r) {
        return;
      }
      const d = detail(r),
        p = $('detailPane');
      p.replaceChildren();
      const t = node('div', null, 'detail-meta'),
        chips = node('div', null, 'tagline');
      chips.append(node('span', C.brandName(r)));
      for (const k of C.flags(r)) {
        chips.append(node('span', C.flagLabels[k], 'warn'));
      }
      t.append(chips, button('×', 'close', () => back()));
      t.lastChild.setAttribute('aria-label', 'Close site and restore previous map');
      p.append(t);
      const heading = node('h2', city(r) || r.name || C.brandName(r), 'site-title');
      heading.id = 'siteHeading';
      heading.tabIndex = -1;
      p.append(heading);
      const alt = matches.aliases.get(r.source_id) || (!r.city ? model.members.get(r.canonical_location_id).find(a => a !== r && a.city) : null);
      p.append(node('p', r.name + ' · ' + C.address(r), 'site-address'));
      if (alt) {
        p.append(notice('Member address from ' + alt.source_id + ' · ' + C.address(alt) + '. The representative retains its own source address.'));
      }
      const id = node('div', null, 'sourceid');
      id.append(document.createTextNode('OSM source · '), sourceLink(r.source_id));
      p.append(id);
      const nav = node('div', null, 'site-tools'),
        idx = matches.rows.indexOf(r);
      const pre = button('Previous', 'small', () => choose(matches.rows[idx - 1])),
        next = button('Next', 'small', () => choose(matches.rows[idx + 1]));
      pre.disabled = idx <= 0;
      next.disabled = idx + 1 >= matches.rows.length;
      nav.append(pre, next, button('Fit site', 'small', () => {
        map.setCamera(map.siteCamera(r, d));
        if (mobile()) {
          goToMap();
        }
      }), button('Back to map ↑', 'small mobile-back', goToMap));
      p.append(nav);
      const metrics = node('div', null, 'readouts'),
        pArea = r.parking_area_m2 ?? r.estimated_parking_area_m2;
      metrics.append(miniMetric('Gross footprint', C.area(r.roof_footprint_proxy_m2), C.categories.roof[r.roof_status][0]), miniMetric('Surface parking', C.area(pArea), C.categories.parking[r.parking_confidence][0]));
      p.append(metrics);
      if (r.roof_status.includes('shared')) {
        p.append(notice('The footprint includes the whole shared building. Tenant allocation and usable solar area need separate assessment.', true));
      }
      if (r.roof_status.includes('weak')) {
        p.append(notice('The gross area retains the full building even where the overlap is small. Inspect the flagged feature below.', true));
      }
      if (r.parking_confidence === 'unavailable') {
        p.append(notice('The snapshot supplies no accepted parking measurement.'));
      } else if (r.parking_confidence === 'medium_spatial_candidate') {
        p.append(notice('Customer surface parking was associated by proximity. Exclusive use is unverified.'));
      } else {
        p.append(notice('OSM operator or brand tags support this parking association. Ownership remains unverified.'));
      }
      const related = model.members.get(r.canonical_location_id).filter(a => a !== r);
      if (related.length || r.peers.length) {
        p.append(node('h3', 'Related records', 'detail-heading'));
        for (const other of related) {
          p.append(button((other.include_in_location_view ? 'Representative' : 'Known member') + ' · ' + other.source_id, 'related-btn', () => choose(other, {
            independent: true
          })));
        }
        for (const [other, dist] of r.peers) {
          p.append(button('Unresolved pair · ' + dist.toFixed(2) + ' m · ' + other, 'related-btn', () => choose(model.byId.get(other), {
            independent: true
          })));
        }
      }
      p.append(node('h3', 'Association evidence · ' + d.evidence.length, 'detail-heading'), node('p', 'Select a feature to highlight its source polygon.', 'muted'));
      const list = node('div', null, 'evidence-list');
      for (const e of [...d.evidence].sort((a, b) => Number(!!b.weak) - Number(!!a.weak))) {
        const active = state.feature === e.id,
          wrap = node('div', null, 'feature-row');
        if (active) {
          wrap.id = 'activeEvidence';
        }
        const b = button('', 'feature-btn', () => highlight(e.id));
        b.dataset.featureButton = e.id;
        b.setAttribute('aria-pressed', String(active));
        b.append(node('b', e.kind + (e.weak ? ' · Weak overlap' : '')), node('small', e.id + ' · ' + C.area(e.area)));
        wrap.append(b);
        if (active) {
          const notes = node('div', null, 'feature-notes');
          notes.append(node('p', 'Distance to store geometry · ' + e.distance.toFixed(2) + ' m'));
          if (e.overlap != null) {
            notes.append(node('p', 'Overlap · ' + e.overlap.toFixed(4) + ' m² (' + e.ratio.toFixed(4) + '% of this building)'));
          } else if (e.kind === 'Roof') {
            notes.append(node('p', 'The mapped store point falls inside this building.'));
          }
          const tags = Object.entries(e.tags || {}).map(([k, v]) => k + '=' + v);
          if (tags.length) {
            notes.append(node('p', tags.join(' · ')));
          }
          notes.append(sourceLink(e.id), node('br'), button('Zoom to feature', 'small', () => {
            map.featureCamera(e, false);
            if (mobile()) {
              goToMap();
            }
          }));
          if (e.cutBox) {
            notes.append(button('Zoom to overlap', 'small', () => {
              map.featureCamera(e, true);
              if (mobile()) {
                goToMap();
              }
            }));
          }
          wrap.append(notes);
        }
        list.append(wrap);
      }
      p.append(list);
      const more = node('details', null, 'details-more');
      more.append(node('summary', 'Exact fields and provenance'));
      more.append(node('p', 'Footprint proxy · ' + C.area(r.roof_footprint_proxy_m2)), node('p', 'Tag-matched parking · ' + C.area(r.parking_area_m2)), node('p', 'Spatial parking estimate · ' + C.area(r.estimated_parking_area_m2)));
      const canon = node('p');
      canon.append(document.createTextNode('Provisional representative · '), sourceLink(r.canonical_location_id));
      more.append(canon);
      more.append(node('p', 'Source classification · ' + r.duplicate_status.replaceAll('_', ' ')), node('p', 'OSM snapshot · ' + catalog.snapshot), node('p', 'Nearby context · ' + d.context.length + ' of ' + d.contextTotal + ' extracted polygons included.'));
      if (d.unverified.length) {
        const q = node('p', 'Unverified parking objects · ');
        d.unverified.forEach((u, i) => {
          if (i) {
            q.append(document.createTextNode(', '));
          }
          q.append(sourceLink(u));
        });
        more.append(q);
      }
      p.append(more);
    }
    function showDialog(id) {
      const d = $(id);
      if (!d.open) {
        previousDialogFocus = document.activeElement;
        if (typeof d.showModal === 'function') {
          d.showModal();
        } else {
          d.setAttribute('open', '');
        }
      }
    }
    function hideDialog(id) {
      const d = $(id);
      if (typeof d.close === 'function') {
        d.close();
      } else {
        d.removeAttribute('open');
        safeFocus(previousDialogFocus);
      }
    }
    function compare() {
      const rows = C.BERLIN.map(id => model.byId.get(id)),
        ds = rows.map(detail),
        w = 340,
        h = 210;
      const cameras = ds.map(d => C.fit(d.bounds, w, h, 20, 115)),
        m = Math.max(...cameras.map(c => c.m));
      const wrapper = $('comparison');
      wrapper.replaceChildren();
      rows.forEach((r, i) => {
        const card = node('article', null, 'compare-card'),
          head = node('header');
        head.append(node('h3', C.brandName(r)), node('p', C.street(r), 'muted'));
        card.append(head);
        const v = D.svg('svg', {
          viewBox: '0 0 ' + w + ' ' + h,
          role: 'img',
          'aria-label': C.brandName(r) + ' footprint and parking at the common Berlin scale'
        }, card);
        const defs = D.svg('defs', {}, v),
          pat = D.svg('pattern', {
            id: 'cmp-' + i,
            width: 7,
            height: 7,
            patternUnits: 'userSpaceOnUse',
            patternTransform: 'scale(' + m + ') rotate(38)'
          }, defs);
        D.svg('rect', {
          width: 7,
          height: 7,
          fill: '#f5ddb4'
        }, pat);
        D.svg('path', {
          d: 'M0 0V7',
          stroke: '#986016',
          'stroke-width': 2
        }, pat);
        const c = {
            ...cameras[i],
            m
          },
          g = D.svg('g', {
            transform: D.transform(c, w, h)
          }, v);
        D.drawSite(g, ds[i], C.defaultLayers(), 'cmp-' + i);
        const sc = C.scaleBar(m, 60),
          sx = 10,
          sy = h - 10;
        D.svg('rect', {
          x: 4,
          y: sy - 22,
          width: sc.px + 14,
          height: 27,
          fill: '#fffdf2',
          'fill-opacity': .92
        }, v);
        D.svg('path', {
          d: 'M' + sx + ' ' + (sy - 4) + 'v4h' + sc.px + 'v-4',
          fill: 'none',
          stroke: '#263a32',
          'stroke-width': 1.5
        }, v);
        D.svg('text', {
          x: sx,
          y: sy - 6,
          fill: '#21362e',
          'font-size': 10
        }, v, sc.label);
        const copy = node('div', null, 'compare-copy'),
          dl = node('dl');
        for (const [label, val] of [['Gross footprint', r.roof_footprint_proxy_m2], ['Tag-matched parking', r.parking_area_m2], ['Spatial estimate', r.estimated_parking_area_m2]]) {
          dl.append(node('dt', label), node('dd', C.area(val)));
        }
        copy.append(dl, node('p', i === 0 ? 'The parking polygon carries operator=Hornbach. The roof proxy includes 11 building features.' : 'The roof covers a shared building. The nearby surface parking has customer access and no operator or brand tag.'));
        copy.append(button('Inspect this store', 'small', () => {
          hideDialog('compareDialog');
          choose(r, {
            independent: true,
            scroll: true
          });
        }));
        card.append(copy);
        wrapper.append(card);
      });
      showDialog('compareDialog');
      remember();
    }
    function restore(hash) {
      const next = C.decodeState(hash);
      state = next;
      compute();
      let r = getRow();
      if (!r || !matches.rows.includes(r)) {
        state.id = state.feature = null;
        r = null;
      }
      if (r && !detail(r).evidence.some(e => e.id === state.feature)) {
        state.feature = null;
      }
      if (r && state.feature) {
        state.layers[D.evLayer(getFeature())] = true;
      }
      if (state.group) {
        state.group = state.group.filter(id => matches.rows.includes(model.byId.get(id)));
        if (!state.group.length) {
          state.group = null;
        }
      }
      page = r ? Math.floor(matches.rows.indexOf(r) / PAGE) : 0;
      syncForms();
      stats();
      results();
      displayPanes();
      if (r) {
        renderDetails();
      }
      if (state.group) {
        renderGroup();
      }
      setScene();
      const c = state.cam || (r ? map.siteCamera(r, detail(r)) : state.q || activeFilters() ? map.fieldCamera(matches.rows) : map.countryCamera());
      if (r && !state.prev) {
        state.prev = map.fieldCamera(matches.rows);
      }
      map.setCamera(c, false);
      if (state.compare) {
        compare();
      } else if ($('compareDialog').open) {
        hideDialog('compareDialog');
      }
      remember();
    }
    function wire() {
      for (const link of document.querySelectorAll('.skip')) {
        link.addEventListener('click', e => {
          e.preventDefault();
          const target = link.getAttribute('href').slice(1);
          if (target === 'search') {
            if (state.group) {
              back();
            }
            state.panel = 'find';
            displayPanes();
          }
          $(target).scrollIntoView({
            block: 'nearest'
          });
          safeFocus($(target));
          remember();
        });
      }
      $('filterBtn').onclick = () => {
        const open = $('filterControls').hidden;
        $('filterControls').hidden = !open;
        $('filterBtn').setAttribute('aria-expanded', String(open));
      };
      $('search').addEventListener('input', () => {
        state.q = $('search').value;
        refreshFilter();
      });
      for (const id of [...forms, 'canonical']) {
        $(id).addEventListener('change', () => {
          state[id] = id === 'canonical' ? $(id).checked : $(id).value;
          if (id === 'color') {
            setScene();
            map.render();
            remember();
          } else {
            refreshFilter(id !== 'sort');
          }
        });
      }
      $('clearFilters').onclick = clearFilters;
      $('reviewQueue').onclick = () => {
        state.flag = state.flag === 'any' ? '' : 'any';
        syncForms();
        refreshFilter();
        safeFocus($('resultCount'));
      };
      const changePage = delta => {
        page += delta;
        results();
        $('results').scrollTop = 0;
        safeFocus($('results'));
      };
      $('pagePrev').onclick = () => changePage(-1);
      $('pageNext').onclick = () => changePage(1);
      $('results').addEventListener('keydown', e => {
        if (!matches.rows.length || !['ArrowDown', 'ArrowUp', 'Home', 'End', 'Enter'].includes(e.key)) {
          return;
        }
        const id = e.target.closest?.('[data-source]')?.dataset.source;
        if (e.key === 'Enter') {
          if (!id) {
            e.preventDefault();
            choose(matches.rows[page * PAGE], {
              scroll: true
            });
          }
          return;
        }
        e.preventDefault();
        let i = id ? matches.rows.indexOf(model.byId.get(id)) : page * PAGE + (e.key === 'ArrowDown' ? -1 : 1);
        i = e.key === 'Home' ? 0 : e.key === 'End' ? matches.rows.length - 1 : C.clamp(i + (e.key === 'ArrowDown' ? 1 : -1), 0, matches.rows.length - 1);
        const p = Math.floor(i / PAGE);
        if (p !== page) {
          page = p;
          results();
        }
        const b = $('results').querySelectorAll('button')[i % PAGE];
        safeFocus(b);
        b?.scrollIntoView({
          block: 'nearest'
        });
      });
      for (const [name, entry] of Object.entries(C.CASES)) {
        const b = button('', 'case-btn', () => {
          const r = model.byId.get(entry.id),
            weak = name === 'garbsen' ? detail(r).evidence.find(e => e.weak)?.id : null;
          choose(r, {
            feature: weak,
            independent: true,
            scroll: true
          });
        });
        b.dataset.case = name;
        b.append(node('strong', entry.city), node('small', entry.title));
        b.title = entry.note;
        $('cases').appendChild(b);
      }
      $('findTab').onclick = () => {
        if (state.group) {
          back();
        }
        state.panel = 'find';
        displayPanes();
        safeFocus($('search'));
        remember();
      };
      $('evidenceTab').onclick = () => {
        if (state.id) {
          state.panel = 'evidence';
          displayPanes();
          renderDetails();
          remember();
        }
      };
      $('jump').onclick = () => {
        state.group = null;
        state.panel = 'find';
        displayPanes();
        $('inspector').scrollIntoView({
          block: 'start'
        });
        safeFocus($('search'));
        remember();
      };
      $('jumpEvidence').onclick = () => {
        state.panel = 'evidence';
        displayPanes();
        $('inspector').scrollIntoView({
          block: 'start'
        });
        safeFocus($('evidenceTab'));
        remember();
      };
      $('backResults').onclick = () => back();
      $('groupBack').onclick = () => back();
      $('home').onclick = () => back(true);
      $('plus').onclick = () => map.zoom(1.5);
      $('minus').onclick = () => map.zoom(1 / 1.5);
      $('fit').onclick = () => {
        if (state.id || state.group) {
          state.group = null;
          back();
        }
        map.setCamera(map.fieldCamera(matches.rows));
      };
      $('siteFit').onclick = () => {
        const r = getRow();
        if (r) {
          map.setCamera(map.siteCamera(r, detail(r)));
        }
      };
      for (const b of $('layers').querySelectorAll('input')) {
        b.addEventListener('change', () => {
          state.layers[b.value] = b.checked;
          const f = getFeature();
          if (f && !b.checked && D.evLayer(f) === b.value) {
            state.feature = null;
            renderDetails();
          }
          setScene();
          map.render();
          remember();
        });
      }
      $('reset').onclick = () => {
        restore('');
        $('filterControls').hidden = true;
        $('filterBtn').setAttribute('aria-expanded', 'false');
        say('Atlas reset');
      };
      $('compareBtn').onclick = compare;
      $('methodsBtn').onclick = () => showDialog('methodsDialog');
      $('shareBtn').onclick = () => {
        const code = currentHash();
        $('viewCode').value = code;
        $('shareStatus').textContent = '';
        showDialog('shareDialog');
      };
      $('copyCode').onclick = async () => {
        const code = currentHash();
        $('viewCode').value = code;
        try {
          await navigator.clipboard.writeText(code);
          $('shareStatus').textContent = 'View code copied. Paste it into this atlas on another device.';
        } catch {
          $('viewCode').focus();
          $('viewCode').select();
          $('shareStatus').textContent = 'The code is selected. Use your device’s Copy command.';
        }
      };
      $('openCode').onclick = () => {
        const t = $('viewCode').value.trim();
        const h = t.includes('#') ? t.slice(t.indexOf('#')) : '';
        if (!/(?:[#&]v=3(?:&|$)|[#&](?:selected|search|brand|parking|roof)=)/.test(h)) {
          $('shareStatus').textContent = 'Paste a view code beginning with #v=3.';
          return;
        }
        hideDialog('shareDialog');
        restore(h);
        say('Saved view restored');
      };
      $('exportBtn').onclick = () => {
        saveBlob(new Blob([C.csv(matches.rows, catalog.snapshot)], {
          type: 'text/csv;charset=utf-8'
        }), 'TASK-CRE-35-filtered-stores.csv');
        say('Exported ' + matches.rows.length + ' filtered records');
      };
      $('boundarySource').onclick = () => {
        const blob = Uint8Array.from(atob($('boundaryArchive').textContent.trim()), c => c.charCodeAt(0));
        saveBlob(new Blob([blob], {
          type: 'application/zip'
        }), 'germany-boundary-source.zip');
      };
      for (const b of document.querySelectorAll('[data-close]')) {
        b.addEventListener('click', () => hideDialog(b.dataset.close));
      }
      for (const d of document.querySelectorAll('dialog')) {
        d.addEventListener('close', () => {
          if (document.activeElement === document.body || d.contains(document.activeElement)) {
            safeFocus(previousDialogFocus);
          }
          remember();
        });
        d.addEventListener('click', e => {
          if (e.target !== d) {
            return;
          }
          const rect = d.getBoundingClientRect();
          if (e.clientX < rect.left || e.clientX > rect.right || e.clientY < rect.top || e.clientY > rect.bottom) {
            hideDialog(d.id);
          }
        });
      }
      window.addEventListener('hashchange', () => restore(location.hash));
    }
    $('exactTime').textContent = catalog.snapshot;
    $('snapshotDate').textContent = new Intl.DateTimeFormat('en-GB', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      timeZone: 'UTC'
    }).format(new Date(catalog.snapshot));
    map = new D.MapView(basemap, {
      camera: remember,
      view: mapMode,
      site: r => choose(r),
      group: showGroup,
      evidence: id => highlight(id, true),
      home: () => back(true),
      back: () => back()
    });
    wire();
    restore(location.hash);
  } catch (error) {
    $('mapSub').textContent = 'The atlas could not open its embedded snapshot.';
    $('announce').textContent = error.message;
    const message = node('p', 'The atlas could not initialize. ' + error.message, 'notice warning');
    $('finder').prepend(message);
    console.error(error);
  }
})();
