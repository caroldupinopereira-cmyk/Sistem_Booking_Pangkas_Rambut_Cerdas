const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../frontend/static/loading.js'), 'utf8');
function page() {
  const handlers = {}, message = {}, detail = {};
  const overlay = { hidden: true, querySelector: selector => selector.includes('message') ? message : detail };
  const attributes = new Map();
  const body = { setAttribute: (key, value) => attributes.set(key, value), removeAttribute: key => attributes.delete(key), classList: { remove() {} } };
  vm.runInNewContext(source, {
    document: { querySelector: () => overlay, querySelectorAll: () => [], body },
    window: { addEventListener: (name, callback) => handlers[name] = callback },
    location: { href: 'https://example.com/admin', origin: 'https://example.com', pathname: '/admin', search: '' },
    URL, setTimeout: () => 1, clearTimeout() {},
  });
  const dispatch = (name, target, options = {}) => {
    const event = { target, button: 0, defaultPrevented: false, preventDefault() { this.defaultPrevented = true; }, ...options };
    handlers[name](event);
    return event;
  };
  const link = (href, extra = {}) => ({ href, target: '', hasAttribute: () => false, closest() { return this; }, ...extra });
  const form = (method, action) => ({ method, action, target: '', hasAttribute: () => false });
  return { overlay, message, detail, attributes, dispatch, link, form };
}
test('admin and booking navigation display the shared loader without blocking navigation', () => {
  for (const href of ['https://example.com/admin/settings', 'https://example.com/booking/abc']) {
    const p = page();
    assert.equal(p.dispatch('click', p.link(href)).defaultPrevented, false);
    assert.equal(p.overlay.hidden, false);
    assert.equal(p.attributes.get('aria-busy'), 'true');
  }
});
test('anchors, external links and new tabs do not block the current page', () => {
  for (const link of [
    ['https://example.com/admin#notifikasi', {}], ['https://elsewhere.com/', {}],
    ['https://example.com/dasbor', { target: '_blank' }],
    ['https://example.com/file', { hasAttribute: name => name === 'download' }],
  ]) {
    const p = page(); p.dispatch('click', p.link(...link)); assert.equal(p.overlay.hidden, true);
  }
  for (const options of [{ ctrlKey: true }, { button: 1 }, { defaultPrevented: true }]) {
    const p = page(); p.dispatch('click', p.link('https://example.com/dasbor'), options); assert.equal(p.overlay.hidden, true);
  }
});
test('login, logout, saves and GET filters all show loading', () => {
  for (const [method, action, text] of [
    ['post', '/masuk', 'Sedang masuk…'], ['post', '/logout', 'Sedang keluar…'],
    ['post', '/admin/settings', 'Menyimpan perubahan…'], ['get', '/admin', 'Memuat hasil…'],
  ]) {
    const p = page(); p.dispatch('submit', p.form(method, `https://example.com${action}`));
    assert.equal(p.message.textContent, text); assert.equal(p.overlay.hidden, false);
  }
});
test('cancelled or invalidated submissions never show the overlay', () => {
  const p = page(); p.dispatch('submit', p.form('post', 'https://example.com/book'), { defaultPrevented: true });
  assert.equal(p.overlay.hidden, true);
});
test('duplicate submissions are prevented, then back navigation resets loading', () => {
  const p = page(), form = p.form('post', 'https://example.com/book');
  assert.equal(p.dispatch('submit', form).defaultPrevented, false);
  assert.equal(p.dispatch('submit', form).defaultPrevented, true);
  p.dispatch('pageshow', null, { persisted: true });
  assert.equal(p.overlay.hidden, true); assert.equal(p.attributes.has('aria-busy'), false);
  assert.equal(p.dispatch('submit', form).defaultPrevented, false);
});

test('header offsets follow responsive height changes without redundant writes', () => {
  let height = 142, observerCallback, writes = [];
  const header = { getBoundingClientRect: () => ({ height }) };
  class ResizeObserver {
    constructor(callback) { observerCallback = callback; }
    observe(element) { assert.equal(element, header); }
  }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../frontend/static/layout.js'), 'utf8'), {
    document: { querySelector: selector => selector === '[data-site-header]' ? header : null, documentElement: { style: { setProperty: (key, value) => writes.push([key, value]) } } },
    window: { ResizeObserver, addEventListener() {} }, ResizeObserver,
  });
  assert.deepEqual(writes, [['--site-header-height', '142px']]);
  observerCallback();
  assert.equal(writes.length, 1);
  height = 214.2;
  observerCallback();
  assert.deepEqual(writes[1], ['--site-header-height', '215px']);
});

test('customer navigation follows the current section and browser hash changes', () => {
  const handlers = {}, location = { hash: '#model-rambut' };
  const links = ['#ringkasan', '#buat-booking', '#model-rambut'].map(hash => ({
    hash, attrs: {}, active: false,
    classList: { toggle(name, value) { links.find(link => link.hash === hash).active = value; } },
    setAttribute(name, value) { this.attrs[name] = value; },
    removeAttribute(name) { delete this.attrs[name]; },
  }));
  const navigation = { querySelectorAll: () => links };
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../frontend/static/layout.js'), 'utf8'), {
    document: { querySelector: selector => selector === '[data-customer-nav]' ? navigation : null },
    window: { addEventListener(name, callback) { handlers[name] = callback; } }, location,
  });
  assert.equal(links[2].active, true);
  assert.equal(links[2].attrs['aria-current'], 'location');
  location.hash = '#buat-booking'; handlers.hashchange();
  assert.equal(links[1].active, true);
  assert.equal(links[2].attrs['aria-current'], undefined);
  location.hash = ''; handlers.pageshow();
  assert.equal(links[0].active, true);
});
