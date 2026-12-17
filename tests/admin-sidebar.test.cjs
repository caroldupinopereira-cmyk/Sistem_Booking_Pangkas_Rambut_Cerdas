const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
function setup(isMobile = false, preference = '0') {
  const documentEvents = {}, windowEvents = {}, storage = new Map([['admin-sidebar-collapsed', preference]]);
  let document;
  const element = () => ({ attrs: {}, events: {}, hidden: false, inert: false, addEventListener(name, callback) {this.events[name] = callback;}, setAttribute(name, value) {this.attrs[name] = value;}, removeAttribute(name) {delete this.attrs[name];}, focus() {document.activeElement = this;} });
  const toggle = element(), close = element(), link = element(), backdrop = element(), main = element(), footer = element(), sidebar = element();
  sidebar.querySelector = selector => selector === 'a' ? link : selector === '[data-sidebar-close]' ? close : null;
  sidebar.querySelectorAll = () => [close, link];
  const classes = new Set();
  const media = {matches: isMobile, addEventListener(name, callback) {this.changed = callback;}};
  document = {activeElement: null, body: {classList: {add: name => classes.add(name), toggle(name, value) {value ? classes.add(name) : classes.delete(name);}}}, getElementById: () => sidebar, addEventListener(name, callback) {documentEvents[name] = callback;}, querySelector: selector => ({'[data-sidebar-toggle]': toggle, '[data-sidebar-backdrop]': backdrop, main, footer})[selector] || null};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../frontend/static/layout.js'), 'utf8'), {document, window: {matchMedia: () => media, addEventListener(name, callback) {windowEvents[name] = callback;}}, localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value)}});
  return {document, documentEvents, windowEvents, toggle, close, link, backdrop, sidebar, main, footer, classes, storage, media};
}
test('desktop sidebar collapses and remembers preference without locking content', () => {
  const f = setup();
  assert.equal(f.toggle.attrs['aria-expanded'], 'true');
  f.toggle.events.click();
  assert.equal(f.classes.has('admin-sidebar-collapsed'), true);
  assert.equal(f.toggle.attrs['aria-expanded'], 'false');
  assert.equal(f.storage.get('admin-sidebar-collapsed'), '1');
  assert.equal(f.main.inert, false);
  assert.equal(setup(false, '1').toggle.attrs['aria-expanded'], 'false');
});
test('mobile drawer opens and Escape restores focus and content access', () => {
  const f = setup(true);
  assert.equal(f.sidebar.inert, true);
  f.toggle.events.click();
  assert.equal(f.backdrop.hidden, false);
  assert.equal(f.main.inert, true);
  assert.equal(f.sidebar.attrs['aria-modal'], 'true');
  assert.equal(f.document.activeElement, f.link);
  f.documentEvents.keydown({key: 'Escape', preventDefault() {}});
  assert.equal(f.backdrop.hidden, true);
  assert.equal(f.main.inert, false);
  assert.equal(f.document.activeElement, f.toggle);
});
test('drawer traps focus and supports close button, backdrop and resizing', () => {
  const f = setup(true);
  f.toggle.events.click();
  let prevented = false;
  f.documentEvents.keydown({key: 'Tab', shiftKey: false, preventDefault() {prevented = true;}});
  assert.equal(prevented, true);
  assert.equal(f.document.activeElement, f.close);
  f.close.events.click();
  assert.equal(f.toggle.attrs['aria-expanded'], 'false');
  f.toggle.events.click(); f.backdrop.events.click();
  assert.equal(f.main.inert, false);
  f.toggle.events.click(); f.media.matches = false; f.media.changed();
  assert.equal(f.backdrop.hidden, true);
  assert.equal(f.sidebar.inert, false);
  assert.equal(f.main.inert, false);
  assert.equal(f.sidebar.attrs['aria-modal'], undefined);
});
