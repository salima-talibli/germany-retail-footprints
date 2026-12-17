/* SVG layers stay mounted during pointer movement. Map coordinates are projected
   metres relative to the catalog origin, with the display y-axis pointing south. */
const AtlasDrawing = (() => {
  'use strict';

  const C = AtlasCore,
    NS = 'http://www.w3.org/2000/svg';
  function svg(tag, attrs = {}, parent, text) {
    const e = document.createElementNS(NS, tag);
    for (const [key, val] of Object.entries(attrs)) {
      e.setAttribute(key, String(val));
    }
    if (text != null) {
      e.textContent = text;
    }
    if (parent) {
      parent.appendChild(e);
    }
    return e;
  }
  const lineStyle = {
    'vector-effect': 'non-scaling-stroke',
    'stroke-linejoin': 'round',
    'stroke-linecap': 'round'
  };
  const palette = {
    roof: {
      fill: '#b0a1cc',
      stroke: '#634d83'
    },
    parking: {
      fill: '#91c0d3',
      stroke: '#1b648a'
    },
    estimated_parking: {
      fill: 'url(#hatch)',
      stroke: '#8f5418',
      'stroke-dasharray': '5 3'
    },
    store: {
      fill: 'none',
      stroke: '#263c36'
    }
  };
  function decodeDetail(d, overlapUnits) {
    const shapes = Object.fromEntries(Object.entries(d.shapes).map(([k, v]) => [k, C.decode(v)]));
    return {
      ...d,
      shapes,
      context: d.context.map(([k, v]) => [k, C.decode(v, 2)]),
      evidence: d.evidence.map(e => ({
        ...e,
        path: C.decode(e.p),
        intersection: e.cut ? C.decode(e.cut, overlapUnits) : null
      }))
    };
  }
  function drawSite(target, d, layers, hatchId = 'hatch') {
    if (layers.context) {
      const group = svg('g', {}, target);
      for (const [isParking, path] of d.context) {
        svg('path', {
          d: path,
          fill: isParking ? '#e9e6d9' : '#dce3d9',
          stroke: '#a8b6a9',
          'stroke-width': .65,
          'fill-rule': 'evenodd',
          ...lineStyle
        }, group);
      }
    }
    for (const k of ['roof', 'parking', 'estimated_parking', 'store']) {
      if (!d.shapes[k] || !layers[k]) {
        continue;
      }
      const style = {
        ...palette[k]
      };
      if (k === 'estimated_parking') {
        style.fill = 'url(#' + hatchId + ')';
      }
      svg('path', {
        d: d.shapes[k],
        ...style,
        'fill-rule': 'evenodd',
        'stroke-width': k === 'store' ? 2.2 : 1.5,
        ...lineStyle
      }, target);
    }
  }
  const evLayer = e => e.kind === 'Roof' ? 'roof' : e.kind === 'Matched parking' ? 'parking' : 'estimated_parking';
  function symbol(target, x, y, r, kind, color) {
    const a = {
      fill: color,
      stroke: '#fffef7',
      'stroke-width': 1.35
    };
    if (kind === 'square') {
      return svg('rect', {
        ...a,
        x: x - r,
        y: y - r,
        width: 2 * r,
        height: 2 * r,
        rx: 1.4
      }, target);
    }
    if (kind === 'diamond') {
      return svg('path', {
        ...a,
        d: 'M' + x + ' ' + (y - r - 1) + 'l' + (r + 1) + ' ' + (r + 1) + ' -' + (r + 1) + ' ' + (r + 1) + ' -' + (r + 1) + ' -' + (r + 1) + 'Z'
      }, target);
    }
    if (kind === 'triangle') {
      return svg('path', {
        ...a,
        d: 'M' + x + ' ' + (y - r - 1) + 'l' + (r + 2) + ' ' + (2 * r + 2) + 'h-' + (2 * r + 4) + 'Z'
      }, target);
    }
    return svg('circle', {
      ...a,
      cx: x,
      cy: y,
      r
    }, target);
  }
  function composition(target, group, mode) {
    const counts = new Map();
    for (const r of group.rows) {
      const k = C.tagKey(r, mode);
      counts.set(k, (counts.get(k) || 0) + 1);
    }
    const radius = group.rows.length > 20 ? 13 : group.rows.length > 5 ? 11 : 9.5;
    svg('circle', {
      r: radius + 3,
      fill: '#fffdf1',
      stroke: '#aebdb2',
      'stroke-width': .7
    }, target);
    const circum = 2 * Math.PI * radius;
    let taken = 0;
    const parts = [];
    for (const [k, [label, color]] of Object.entries(C.categories[mode])) {
      const n = counts.get(k) || 0;
      if (!n) {
        continue;
      }
      const arc = circum * n / group.rows.length;
      svg('circle', {
        r: radius,
        fill: 'none',
        stroke: color,
        'stroke-width': 4,
        'stroke-dasharray': arc + ' ' + (circum - arc),
        'stroke-dashoffset': -taken,
        transform: 'rotate(-90)'
      }, target);
      taken += arc;
      parts.push(label + ' ' + n);
    }
    svg('text', {
      x: 0,
      y: .5,
      fill: '#1a3935',
      'font-size': group.rows.length > 99 ? 9 : 10,
      'font-weight': 720,
      'dominant-baseline': 'central',
      'text-anchor': 'middle'
    }, target, group.rows.length);
    return parts.join(', ');
  }
  function transform(cam, w, h, origin = [0, 0]) {
    const [x, y] = C.toScreen(origin[0], origin[1], cam, w, h);
    return 'translate(' + x + ' ' + y + ') scale(' + 1 / cam.m + ')';
  }
  class MapView {
    constructor(base, events) {
      this.base = base;
      this.events = events;
      this.node = document.getElementById('map');
      this.w = 780;
      this.h = 470;
      this.panes = {};
      for (const id of ['basemap', 'local', 'overlayWorld', 'cities', 'markers', 'annotation']) {
        this.panes[id] = document.getElementById(id);
      }
      this.pointers = new Map();
      this.markerNodes = [];
      this.actions = new Map();
      this.roving = null;
      this.sel = null;
      this.rows = [];
      this.layers = C.defaultLayers();
      this.color = 'parking';
      this.cacheKey = '';
      this.pending = 0;
      this.settled = null;
      const bg = this.panes.basemap;
      for (const g of base.countries) {
        svg('path', {
          d: C.decode(g.p, 1),
          fill: '#e7eae0',
          stroke: g.name === 'DEU' ? 'none' : '#b7c2b4',
          'stroke-width': .8,
          'fill-rule': 'evenodd',
          ...lineStyle
        }, bg);
      }
      const border = C.decode(base.national, 1);
      svg('path', {
        d: border,
        fill: '#fcfbef',
        stroke: 'none',
        'fill-rule': 'evenodd'
      }, bg);
      for (const g of base.states) {
        svg('path', {
          d: C.decode(g.p, 1, false),
          fill: 'none',
          stroke: '#b1bfaf',
          'stroke-width': .8,
          ...lineStyle
        }, bg);
      }
      svg('path', {
        d: border,
        fill: 'none',
        stroke: '#677e70',
        'stroke-width': 1.35,
        ...lineStyle
      }, bg);
      this.measure();
      this.cam = this.countryCamera();
      this.bind();
      if (typeof ResizeObserver === 'function') {
        this.observer = new ResizeObserver(() => this.resized());
        this.observer.observe(this.node);
      } else {
        window.addEventListener('resize', () => this.resized());
      }
    }
    measure() {
      const box = this.node.getBoundingClientRect();
      this.w = Math.max(100, box.width || 780);
      this.h = Math.max(100, box.height || 470);
      this.node.setAttribute('viewBox', '0 0 ' + this.w + ' ' + this.h);
    }
    resized() {
      const oldWidth = this.w,
        oldHeight = this.h;
      const oldHome = this.countryCamera();
      const wasHome = this.cam && !this.sel && Math.abs(this.cam.m - oldHome.m) < .02 && Math.abs(this.cam.x - oldHome.x) < 1 && Math.abs(this.cam.y - oldHome.y) < 1;
      this.measure();
      if (Math.abs(oldWidth - this.w) < .5 && Math.abs(oldHeight - this.h) < .5) {
        return;
      }
      if (wasHome) {
        this.cam = this.countryCamera();
      }
      this.render();
      this.events.camera();
    }
    countryCamera() {
      return C.fit(this.base.bounds, this.w, this.h, Math.min(32, this.w * .065));
    }
    siteCamera(row, d) {
      return C.fit(C.moveBox(d.bounds, row.x, row.y), this.w, this.h, Math.min(55, this.w * .14), 115);
    }
    fieldCamera(rows) {
      if (!rows.length) {
        return this.countryCamera();
      }
      const c = C.fit(C.fieldBounds(rows), this.w, this.h, 38, 1000);
      c.m = Math.max(11, c.m);
      return c;
    }
    clampCam(c) {
      const b = this.base.bounds;
      const m = C.clamp(c.m, this.sel ? 0.002 : 9, this.countryCamera().m * 2.1);
      if (this.sel && m < 10) {
        const box = C.moveBox(this.sel.detail.bounds, this.sel.row.x, this.sel.row.y);
        const margin = 200 + .2 * Math.min(this.w, this.h) * m;
        return {
          m,
          x: C.clamp(c.x, box[0] - margin, box[2] + margin),
          y: C.clamp(c.y, box[1] - margin, box[3] + margin)
        };
      }
      return {
        m,
        x: C.clamp(c.x, b[0] - 85000, b[2] + 85000),
        y: C.clamp(c.y, b[1] - 85000, b[3] + 85000)
      };
    }
    setScene(rows, sel, layers, color) {
      this.rows = rows;
      this.sel = sel;
      this.layers = layers;
      this.color = color;
    }
    setCamera(c, announce = true) {
      this.cam = this.clampCam(c);
      this.render();
      if (announce) {
        this.events.camera();
      }
    }
    featureCamera(e, cut) {
      const b = (cut ? e.cutBox : e.box) || e.box;
      const r = this.sel.row;
      const c = C.fit(C.moveBox(b, r.x, r.y), this.w, this.h, Math.min(55, this.w * .12), cut ? 4 : 25);
      this.setCamera(c);
    }
    localVisible() {
      return !!this.sel && this.cam.m < 12;
    }
    schedule() {
      if (!this.pending) {
        this.pending = requestAnimationFrame(() => {
          this.pending = 0;
          this.render(true);
        });
      }
    }
    render(moving = false) {
      if (!this.cam) {
        return;
      }
      const c = this.cam,
        w = this.w,
        h = this.h,
        p = this.panes,
        local = this.localVisible();
      p.basemap.style.display = local ? 'none' : '';
      this.node.style.background = local ? '#f3f4eb' : '#dce9e7';
      p.basemap.setAttribute('transform', transform(c, w, h));
      const r = this.sel?.row,
        d = this.sel?.detail,
        feat = this.sel?.feature;
      p.local.style.display = p.overlayWorld.style.display = local ? '' : 'none';
      const key = local ? [r.source_id, ...Object.values(this.layers), feat?.id || ''].join('|') : '';
      if (key !== this.cacheKey) {
        this.cacheKey = key;
        p.local.replaceChildren();
        p.overlayWorld.replaceChildren();
        if (local) {
          drawSite(p.local, d, this.layers);
          for (const e of d.evidence) {
            if (this.layers[evLayer(e)]) {
              svg('path', {
                d: e.path,
                fill: '#ffffff',
                'fill-opacity': 0,
                stroke: 'none',
                'pointer-events': 'fill',
                'fill-rule': 'evenodd',
                'data-feature': e.id,
                style: 'cursor:pointer'
              }, p.local);
            }
          }
          if (feat) {
            svg('path', {
              d: feat.path,
              fill: 'none',
              stroke: '#a62952',
              'stroke-width': 2.8,
              'stroke-dasharray': '6 3',
              ...lineStyle,
              'pointer-events': 'none'
            }, p.overlayWorld);
            if (feat.intersection) {
              if (feat.weak) {
                svg('path', {
                  d: feat.intersection,
                  fill: 'none',
                  stroke: '#fffcef',
                  'stroke-width': 4,
                  ...lineStyle,
                  'pointer-events': 'none'
                }, p.overlayWorld);
              }
              svg('path', {
                d: feat.intersection,
                fill: '#ad2a55',
                stroke: '#83173e',
                'fill-opacity': .48,
                'stroke-width': 1.8,
                ...lineStyle,
                'fill-rule': 'evenodd',
                'pointer-events': 'none'
              }, p.overlayWorld);
            }
          }
        }
      }
      if (local) {
        p.local.setAttribute('transform', transform(c, w, h, [r.x, r.y]));
        p.overlayWorld.setAttribute('transform', transform(c, w, h, [r.x, r.y]));
        document.getElementById('hatch').setAttribute('patternTransform', 'scale(' + c.m + ') rotate(38)');
      }
      const scale = C.scaleBar(c.m, Math.min(94, w * .22));
      document.getElementById('scaleText').textContent = scale.label;
      document.getElementById('scaleLine').style.width = scale.px + 'px';
      const localModeChanged = this.lastLocal !== local;
      this.lastLocal = local;
      if (moving && this.settled && !localModeChanged) {
        const a = this.settled,
          k = a.m / c.m,
          dx = (a.x - c.x) / c.m + w / 2 * (1 - k),
          dy = (a.y - c.y) / c.m + h / 2 * (1 - k);
        const v = 'translate(' + dx + ' ' + dy + ') scale(' + k + ')';
        for (const pane of [p.markers, p.cities, p.annotation]) {
          pane.setAttribute('transform', v);
        }
      } else {
        this.settled = {
          ...c
        };
        for (const pane of [p.markers, p.cities, p.annotation]) {
          pane.removeAttribute('transform');
        }
        this.drawMarkers(local);
        this.labels(local);
        this.annotate(local);
      }
      this.events.view(local);
    }
    labels(local) {
      const g = this.panes.cities;
      g.replaceChildren();
      if (local) {
        return;
      }
      const occupied = [];
      const total = this.cam.m > 1150 ? 6 : this.base.cities.length;
      for (const [name, x, y] of this.base.cities.slice(0, total)) {
        const [sx, sy] = C.toScreen(x, y, this.cam, this.w, this.h);
        if (sx < 10 || sx > this.w - 16 || sy < 10 || sy > this.h - 20) {
          continue;
        }
        const width = name.length * 6.2 + 5;
        let pos = null,
          leader = false;
        for (const [dx, dy] of [[9, -13], [9, 21], [-width - 5, -13], [-width - 5, 21], [9, -26], [-width - 8, -27], [20, 31], [-width - 20, 31], [23, -30], [-width - 22, -32]]) {
          const b = [sx + dx, sy + dy - 11, sx + dx + width, sy + dy + 2];
          if (b[0] < 4 || b[2] > this.w - 4 || b[1] < 3 || b[3] > this.h - 4) {
            continue;
          }
          const hit = occupied.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]) || this.centres.some(o => o[0] + o[2] > b[0] && o[0] - o[2] < b[2] && o[1] + o[2] > b[1] && o[1] - o[2] < b[3]);
          if (!hit) {
            pos = b;
            leader = Math.abs(dy) > 25;
            break;
          }
        }
        if (!pos) {
          continue;
        }
        occupied.push(pos);
        if (leader) {
          svg('path', {
            d: 'M' + sx + ' ' + sy + 'L' + C.clamp(sx, pos[0], pos[2]) + ' ' + (pos[1] + 6),
            stroke: '#7c9182',
            'stroke-width': .8,
            fill: 'none',
            'pointer-events': 'none'
          }, g);
        }
        svg('text', {
          x: pos[0],
          y: pos[3] - 2,
          fill: '#334d42',
          'font-size': 11,
          'font-weight': 620,
          stroke: '#fffcf0',
          'stroke-width': 3,
          'paint-order': 'stroke',
          'pointer-events': 'none'
        }, g, name);
      }
      if (this.cam.m < 450) {
        return;
      }
      for (const [name, gx, gy] of this.base.countryLabels) {
        const [x, y] = C.toScreen(gx, gy, this.cam, this.w, this.h),
          half = 3.6 * name.length;
        const b = [x - half, y - 10, x + half, y + 4];
        if (b[0] < 8 || b[2] > this.w - 8 || b[1] < 9 || b[3] > this.h - 10) {
          continue;
        }
        if (occupied.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]) || this.centres.some(([mx, my, rad]) => mx + rad > b[0] && mx - rad < b[2] && my + rad > b[1] && my - rad < b[3])) {
          continue;
        }
        occupied.push(b);
        svg('text', {
          x,
          y,
          'text-anchor': 'middle',
          fill: '#536b5f',
          'font-size': 11,
          'letter-spacing': .7,
          'font-style': 'italic',
          stroke: '#e9ede4',
          'stroke-width': 2.5,
          'paint-order': 'stroke',
          'pointer-events': 'none'
        }, g, name);
      }
    }
    annotate(local) {
      const g = this.panes.annotation;
      g.replaceChildren();
      if (!local) {
        return;
      }
      const s = this.sel,
        r = s.row;
      const [x, y] = C.toScreen(r.x, r.y, this.cam, this.w, this.h);
      if (this.layers.store) {
        svg('circle', {
          cx: x,
          cy: y,
          r: 5,
          stroke: '#263c36',
          'stroke-width': 2,
          fill: '#fffef5',
          'pointer-events': 'none'
        }, g);
        svg('path', {
          d: 'M' + (x - 8) + ' ' + y + 'h16M' + x + ' ' + (y - 8) + 'v16',
          stroke: '#243c32',
          'stroke-width': 1.4,
          'pointer-events': 'none'
        }, g);
      }
      if (!s.feature && this.layers.store && x > 10 && y > 25 && x < this.w - 20 && y < this.h - 15 && C.street(r)) {
        const right = x < this.w * .56,
          txt = C.street(r),
          space = right ? this.w - x - 12 : x - 12;
        if (txt.length * 6.1 < space) {
          svg('text', {
            x: x + (right ? 10 : -10),
            y: y - 10,
            'text-anchor': right ? 'start' : 'end',
            fill: '#233f30',
            'font-size': 11,
            stroke: '#fffff5',
            'stroke-width': 4,
            'paint-order': 'stroke',
            'pointer-events': 'none'
          }, g, txt);
        }
      }
      const e = s.feature;
      if (!e?.weak || !e.cutBox) {
        return;
      }
      const b = e.cutBox,
        [sx, sy] = C.toScreen(r.x + (b[0] + b[2]) / 2, r.y + (b[1] + b[3]) / 2, this.cam, this.w, this.h);
      if (Math.max(b[2] - b[0], b[3] - b[1]) / this.cam.m < 30) {
        svg('circle', {
          cx: sx,
          cy: sy,
          r: 11,
          fill: 'none',
          stroke: 'white',
          'stroke-width': 4,
          'pointer-events': 'none'
        }, g);
        svg('circle', {
          cx: sx,
          cy: sy,
          r: 11,
          fill: 'none',
          stroke: '#9d2850',
          'stroke-width': 2,
          'stroke-dasharray': '4 2',
          'pointer-events': 'none'
        }, g);
      }
    }
    drawMarkers(local) {
      const g = this.panes.markers;
      const focused = g.contains(document.activeElement);
      g.replaceChildren();
      this.actions.clear();
      this.markerNodes = [];
      this.centres = [];
      let groups = C.grouped(local ? this.rows.filter(r => r !== this.sel.row && Math.abs(r.x - this.cam.x) < this.cam.m * this.w && Math.abs(r.y - this.cam.y) < this.cam.m * this.h) : this.rows, this.cam.m, this.w < 460 ? 34 : 37);
      groups = groups.filter(a => {
        const [x, y] = C.toScreen(a.x, a.y, this.cam, this.w, this.h);
        return x >= -8 && x <= this.w + 8 && y >= -8 && y <= this.h + 8;
      });
      for (const group of groups) {
        const [x, y] = C.toScreen(group.x, group.y, this.cam, this.w, this.h),
          first = group.rows[0];
        const key = group.rows.map(r => r.index).sort((a, b) => a - b).join('.');
        const marker = svg('g', {
          transform: 'translate(' + x + ' ' + y + ')',
          class: 'storeMark',
          role: 'button',
          tabindex: -1,
          'data-mark': key
        }, g);
        svg('circle', {
          r: 16,
          fill: '#ffffff',
          'fill-opacity': 0,
          'pointer-events': 'all'
        }, marker);
        svg('circle', {
          r: 16,
          fill: 'none',
          class: 'keyhalo',
          opacity: 0
        }, marker);
        let label;
        if (group.rows.length > 1) {
          label = group.rows.length + ' records. ' + composition(marker, group, this.color) + '. Inspect cluster';
          this.centres.push([x, y, 14]);
        } else {
          const [cat, color, kind] = C.categories[this.color][C.tagKey(first, this.color)];
          symbol(marker, 0, 0, 6, kind, color);
          label = C.brandName(first) + ' · ' + (first.city || first.name) + ' · ' + cat + ' · ' + first.source_id;
          this.centres.push([x, y, 7]);
        }
        marker.setAttribute('aria-label', label);
        svg('title', {}, marker, label);
        this.markerNodes.push(marker);
        this.actions.set(key, group);
      }
      const active = this.markerNodes.find(n => n.getAttribute('data-mark') === this.roving) || this.markerNodes[0];
      if (active) {
        active.setAttribute('tabindex', '0');
        if (focused) {
          active.focus({
            preventScroll: true
          });
        }
      } else if (focused) {
        this.node.focus({
          preventScroll: true
        });
      }
    }
    activate(target) {
      const marker = target?.closest?.('[data-mark]');
      if (marker) {
        const key = marker.getAttribute('data-mark'),
          g = this.actions.get(key);
        if (!g) {
          return;
        }
        this.roving = key;
        if (g.rows.length === 1) {
          this.events.site(g.rows[0]);
        } else {
          this.events.group(g.rows);
        }
        return;
      }
      const f = target?.closest?.('[data-feature]');
      if (f) {
        this.events.evidence(f.getAttribute('data-feature'));
      }
    }
    bind() {
      const n = this.node,
        pos = e => {
          const b = n.getBoundingClientRect();
          return [e.clientX - b.left, e.clientY - b.top];
        };
      const midpoint = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      const distance = (a, b) => Math.max(1, Math.hypot(a[0] - b[0], a[1] - b[1]));
      const rebase = () => {
        const points = [...this.pointers.values()].map(o => o.now);
        if (!points.length) {
          return;
        }
        this.startCam = {
          ...this.cam
        };
        this.gesture = points.length > 1 ? {
          p: midpoint(points[0], points[1]),
          d: distance(points[0], points[1])
        } : {
          p: points[0],
          d: 0
        };
      };
      n.addEventListener('pointerdown', e => {
        if (e.button !== 0 && e.pointerType !== 'touch') {
          return;
        }
        const p = pos(e);
        if (!this.pointers.size) {
          this.moved = false;
        } else {
          this.moved = true;
        }
        this.pointers.set(e.pointerId, {
          now: p,
          down: p,
          target: e.target
        });
        n.setPointerCapture?.(e.pointerId);
        rebase();
        n.classList.add('dragging');
      });
      n.addEventListener('pointermove', e => {
        const pt = this.pointers.get(e.pointerId);
        if (!pt) {
          return;
        }
        pt.now = pos(e);
        if (Math.hypot(pt.now[0] - pt.down[0], pt.now[1] - pt.down[1]) > 4) {
          this.moved = true;
        }
        if (!this.moved) {
          return;
        }
        const pts = [...this.pointers.values()].map(p => p.now);
        const start = this.startCam,
          anchor = this.gesture.p;
        const end = pts.length > 1 ? midpoint(pts[0], pts[1]) : pts[0];
        const m = pts.length > 1 && this.gesture.d ? C.clamp(start.m * this.gesture.d / distance(pts[0], pts[1]), this.sel ? 0.002 : 9, this.countryCamera().m * 2.1) : start.m;
        this.cam = this.clampCam({
          m,
          x: start.x + (anchor[0] - this.w / 2) * start.m - (end[0] - this.w / 2) * m,
          y: start.y + (anchor[1] - this.h / 2) * start.m - (end[1] - this.h / 2) * m
        });
        this.schedule();
      });
      const end = (e, cancelled) => {
        const pt = this.pointers.get(e.pointerId);
        if (!pt) {
          return;
        }
        this.pointers.delete(e.pointerId);
        if (this.pointers.size) {
          this.moved = true;
          rebase();
          return;
        }
        n.classList.remove('dragging');
        if (this.pending) {
          cancelAnimationFrame(this.pending);
          this.pending = 0;
        }
        this.lastPointer = Date.now();
        if (!cancelled && !this.moved) {
          this.activate(pt.target);
        } else {
          this.render();
          this.events.camera();
        }
      };
      n.addEventListener('pointerup', e => end(e, false));
      n.addEventListener('pointercancel', e => end(e, true));
      n.addEventListener('lostpointercapture', e => end(e, true));
      n.addEventListener('click', e => {
        if (!this.lastPointer || Date.now() - this.lastPointer > 450) {
          this.activate(e.target);
        }
      });
      n.addEventListener('wheel', e => {
        e.preventDefault();
        const [x, y] = pos(e);
        this.zoom(e.deltaY < 0 ? 1.25 : .8, x, y);
      }, {
        passive: false
      });
      n.addEventListener('keydown', e => {
        const marker = e.target.closest?.('[data-mark]');
        if (marker && ['Enter', ' '].includes(e.key)) {
          e.preventDefault();
          this.activate(marker);
          return;
        }
        const dirs = {
          ArrowLeft: [-1, 0],
          ArrowRight: [1, 0],
          ArrowUp: [0, -1],
          ArrowDown: [0, 1]
        };
        if (marker && dirs[e.key]) {
          e.preventDefault();
          const [dx, dy] = dirs[e.key],
            i = this.markerNodes.indexOf(marker),
            j = (i + dx + dy + this.markerNodes.length) % this.markerNodes.length;
          marker.setAttribute('tabindex', '-1');
          const next = this.markerNodes[j];
          next.setAttribute('tabindex', '0');
          next.focus({
            preventScroll: true
          });
          this.roving = next.getAttribute('data-mark');
          return;
        }
        if (dirs[e.key]) {
          e.preventDefault();
          const [dx, dy] = dirs[e.key];
          this.setCamera({
            ...this.cam,
            x: this.cam.x + dx * 52 * this.cam.m,
            y: this.cam.y + dy * 52 * this.cam.m
          });
        } else if (['+', '=', '-'].includes(e.key)) {
          e.preventDefault();
          this.zoom(e.key === '-' ? .8 : 1.25);
        } else if (e.key === 'Home') {
          e.preventDefault();
          this.events.home();
        } else if (e.key === 'Escape') {
          e.preventDefault();
          if (marker) {
            n.focus();
          } else {
            this.events.back();
          }
        }
      });
    }
    zoom(f, x = this.w / 2, y = this.h / 2) {
      this.setCamera(C.zoom(this.cam, f, x, y, this.w, this.h, this.sel ? 0.002 : 9, this.countryCamera().m * 2.1));
    }
  }
  return {
    MapView,
    svg,
    drawSite,
    decodeDetail,
    evLayer,
    transform,
    palette
  };
})();
