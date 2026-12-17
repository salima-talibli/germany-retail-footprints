// Minimal event/DOM test double for exercising the shipped script without network or a browser.
// It does not implement layout, accessibility trees, native dialogs or a CSS renderer.
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const decode = s => s.replaceAll('&amp;', '&').replaceAll('&quot;', '"').replaceAll('&#39;', "'").replaceAll('&lt;', '<').replaceAll('&gt;', '>');
const escape = s => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
const camel = s => s.replace(/-([a-z])/g, (_, c) => c.toUpperCase());
const kebab = s => s.replace(/[A-Z]/g, c => '-' + c.toLowerCase());
const voids = new Set(['br', 'input', 'meta', 'link', 'hr', 'img']);
class Element {
  constructor(tag, document) {
    this.tag = tag;
    this.document = document;
    this.attrs = {};
    this.style = {};
    this.dataset = {};
    this.children = [];
    this.listeners = {};
    this.classList = {
      add: key => {
        this.className = [...new Set([...this.className.split(' ').filter(Boolean), key])].join(' ');
      },
      remove: key => {
        this.className = this.className.split(' ').filter(k => k !== key).join(' ');
      }
    };
  }
  get className() {
    return this.attrs.class || '';
  }
  set className(val) {
    this.attrs.class = val;
  }
  get id() {
    return this.attrs.id || '';
  }
  set id(val) {
    this.attrs.id = val;
  }
  get value() {
    return this._value ?? this.attrs.value ?? (this.tag === 'select' ? this.querySelector('option')?.value : '') ?? '';
  }
  set value(val) {
    this._value = val;
  }
  get lastChild() {
    return this.children.at(-1);
  }
  get textContent() {
    return this.children.map(n => typeof n === 'string' ? n : n.textContent).join('');
  }
  set textContent(val) {
    this.children = [String(val ?? '')];
  }
  getAttribute(key) {
    if (key.startsWith('data-')) {
      return this.dataset[camel(key.slice(5))] ?? null;
    }
    return this.attrs[key] ?? null;
  }
  setAttribute(key, val) {
    const s = String(val);
    this.attrs[key] = s;
    if (key.startsWith('data-')) {
      this.dataset[camel(key.slice(5))] = s;
    }
    if (['disabled', 'checked', 'hidden', 'open'].includes(key)) {
      this[key] = true;
    }
    if (key === 'type') {
      this.type = s;
    }
  }
  removeAttribute(key) {
    delete this.attrs[key];
    if (key === 'open') {
      this.open = false;
    }
  }
  appendChild(n) {
    if (typeof n !== 'string') {
      n.parentElement = this;
    }
    this.children.push(n);
    return n;
  }
  append(...nodes) {
    for (const n of nodes) {
      this.appendChild(n);
    }
  }
  prepend(...nodes) {
    for (const n of nodes) {
      if (typeof n !== 'string') {
        n.parentElement = this;
      }
    }
    this.children.unshift(...nodes);
  }
  replaceChildren(...nodes) {
    for (const n of this.children) {
      if (typeof n !== 'string') {
        n.parentElement = null;
      }
    }
    this.children = [];
    this.append(...nodes);
  }
  remove() {
    if (this.parentElement) {
      const p = this.parentElement;
      p.children = p.children.filter(n => n !== this);
      this.parentElement = null;
    }
  }
  *descendants() {
    for (const c of this.children) {
      if (typeof c !== 'string') {
        yield c;
        yield* c.descendants();
      }
    }
  }
  contains(target) {
    for (let n = target; n; n = n.parentElement) {
      if (n === this) {
        return true;
      }
    }
    return false;
  }
  matches(q) {
    if (q[0] === '.') {
      return this.className.split(' ').includes(q.slice(1));
    }
    if (q[0] === '#') {
      return this.id === q.slice(1);
    }
    if (q[0] === '[') {
      return this.getAttribute(q.slice(1, -1)) != null;
    }
    return this.tag === q;
  }
  closest(q) {
    return this.matches(q) ? this : this.parentElement?.closest(q);
  }
  querySelectorAll(q) {
    return [...this.descendants()].filter(e => e.matches(q));
  }
  querySelector(q) {
    return this.querySelectorAll(q)[0] || null;
  }
  addEventListener(k, fn) {
    (this.listeners[k] ??= []).push(fn);
  }
  fire(type, props = {}) {
    const event = {
      type,
      target: this,
      preventDefault() {
        this.defaultPrevented = true;
      },
      stopPropagation() {
        this.stopped = true;
      },
      ...props
    };
    for (let n = this; n; n = n.parentElement) {
      event.currentTarget = n;
      for (const fn of n.listeners[type] || []) {
        fn.call(n, event);
      }
      if (n['on' + type]) {
        event.completion = n['on' + type].call(n, event);
      }
      if (event.stopped) {
        break;
      }
    }
    return event;
  }
  click() {
    if (this.disabled) {
      return;
    }
    if (this.tag === 'a' && this.download) {
      this.document.download = this.download;
    }
    return this.fire('click');
  }
  focus() {
    this.document.activeElement = this;
  }
  select() {
    this.document.selectedText = this.value;
  }
  scrollIntoView() {
    this.document.scrolled = this;
  }
  setPointerCapture() {}
  showModal() {
    this.open = true;
  }
  close() {
    this.open = false;
    this.fire('close');
  }
  getBoundingClientRect() {
    return {
      width: this.document.w,
      height: this.document.h,
      left: 0,
      top: 0,
      right: this.document.w,
      bottom: this.document.h
    };
  }
  markup() {
    const attrs = {
      ...this.attrs
    };
    const style = Object.entries(this.style).filter(([, v]) => v !== '').map(([k, v]) => kebab(k) + ':' + v).join(';');
    if (style) {
      attrs.style = [attrs.style, style].filter(Boolean).join(';');
    }
    return '<' + this.tag + Object.entries(attrs).map(([k, v]) => ' ' + k + '="' + escape(v) + '"').join('') + '>' + this.children.map(n => typeof n === 'string' ? escape(n) : n.markup()).join('') + '</' + this.tag + '>';
  }
}
function markup(fragment, root) {
  const stack = [root];
  for (const token of fragment.matchAll(/<\/?[^>]+>|[^<]+/g)) {
    const t = token[0],
      parent = stack.at(-1);
    if (!t.startsWith('<')) {
      parent.append(decode(t));
      continue;
    }
    if (t.startsWith('<!')) {
      continue;
    }
    if (t.startsWith('</')) {
      const name = t.slice(2, -1).trim();
      const i = stack.findLastIndex(e => e.tag === name);
      if (i > 0) {
        stack.length = i;
      }
      continue;
    }
    const tag = t.match(/^<([\w:-]+)/)?.[1];
    if (!tag) {
      continue;
    }
    const e = new Element(tag, root.document);
    for (const a of t.slice(tag.length + 1, -1).matchAll(/([\w:-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) {
      e.setAttribute(a[1], decode(a[2] ?? a[3] ?? a[4] ?? ''));
    }
    parent.appendChild(e);
    if (!voids.has(tag) && !t.endsWith('/>')) {
      stack.push(e);
    }
  }
}
const defaultFile = path.resolve(__dirname, '../../TASK-CRE-35-Footprint-Atlas.html');
function openAtlas({
  file = process.env.ATLAS_HTML || defaultFile,
  w = 860,
  h = 480,
  screen = 1420,
  hash = '',
  clipboard = true
} = {}) {
  const src = fs.readFileSync(file, 'utf8');
  const document = {
    w,
    h,
    createTextNode: String,
    createElement(tag) {
      return new Element(tag, this);
    },
    createElementNS(_, tag) {
      return new Element(tag, this);
    }
  };
  const root = document.body = document.createElement('body');
  markup(src.slice(src.indexOf('<body>') + 6, src.indexOf('<script type="application/json" id="catalog">')), root);
  const ids = new Map([...root.descendants()].filter(n => n.id).map(n => [n.id, n]));
  for (const m of src.matchAll(/<script type="application\/(?:json|octet-stream)" id="([^"]+)">([\s\S]*?)<\/script>/g)) {
    if (ids.has(m[1])) {
      throw Error('Duplicate ID ' + m[1]);
    }
    const e = document.createElement('script');
    e.id = m[1];
    e.textContent = m[2];
    ids.set(e.id, e);
  }
  document.querySelectorAll = q => root.querySelectorAll(q);
  document.getElementById = id => ids.get(id) || root.querySelector('#' + id);
  document.activeElement = root;
  const winEvents = {},
    errors = [],
    blobs = [],
    timers = new Map(),
    frames = new Map(),
    resize = [];
  let next = 1,
    copied = '';
  const loc = {
      hash
    },
    win = {
      matchMedia: () => ({
        matches: screen <= 740
      }),
      addEventListener: (k, f) => {
        (winEvents[k] ??= []).push(f);
      }
    };
  const env = {
    document,
    window: win,
    history: {
      replaceState(_a, _b, hash) {
        loc.hash = hash;
      }
    },
    location: loc,
    URLSearchParams,
    URL: {
      createObjectURL(blob) {
        blobs.push(blob);
        return 'blob:local-' + blobs.length;
      },
      revokeObjectURL() {}
    },
    Blob,
    atob,
    Uint8Array,
    navigator: {
      clipboard: {
        writeText: async val => {
          if (!clipboard) {
            throw Error('Permission denied');
          }
          copied = val;
        }
      }
    },
    ResizeObserver: class {
      constructor(f) {
        resize.push(f);
      }
      observe() {}
    },
    setTimeout: (f, delay) => {
      const k = next++;
      timers.set(k, [f, delay]);
      return k;
    },
    clearTimeout: k => timers.delete(k),
    requestAnimationFrame: f => {
      const k = next++;
      frames.set(k, f);
      return k;
    },
    cancelAnimationFrame: k => frames.delete(k),
    console: {
      error(...args) {
        errors.push(args.map(e => e?.stack || e).join(' '));
      }
    }
  };
  vm.createContext(env);
  const source = src.match(/<script>([\s\S]*?)<\/script>/)[1];
  vm.runInContext(source, env, {
    filename: 'compiled-atlas.js'
  });
  if (errors.length) {
    throw Error(errors.join('\n'));
  }
  const el = id => document.getElementById(id);
  function flush() {
    while (frames.size) {
      const jobs = [...frames.values()];
      frames.clear();
      for (const f of jobs) {
        f();
      }
    }
    const jobs = [...timers.values()];
    timers.clear();
    for (const [f] of jobs) {
      f();
    }
  }
  function change(id, value) {
    const e = el(id);
    if (e.type === 'checkbox') {
      e.checked = value;
    } else {
      e.value = value;
    }
    e.fire(id === 'search' ? 'input' : 'change');
  }
  function params() {
    flush();
    return new URLSearchParams(loc.hash.slice(1));
  }
  return {
    document,
    el,
    change,
    params,
    flush,
    loc,
    errors,
    blobs,
    getCopied: () => copied,
    resize(width, height, screenWidth) {
      document.w = width;
      document.h = height;
      screen = screenWidth;
      resize.forEach(f => f());
    },
    navigate(fragment) {
      loc.hash = fragment;
      for (const fn of winEvents.hashchange || []) {
        fn();
      }
    }
  };
}
module.exports = {
  openAtlas
};
