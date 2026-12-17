const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
function fixture(mobile = false) {
  const element = () => ({ events: {}, attrs: {}, addEventListener(name, callback) { this.events[name] = callback; }, setAttribute(name, value) { this.attrs[name] = value; }, focus() { this.focused = true; } });
  const status = {}, previous = element(), next = element(), close = element(), book = element();
  const image = {}, heading = {}, description = {};
  const dialog = {...element(), open: false, showModal() { this.open = true; }, close() { this.open = false; }, querySelector: key => ({'[data-sq-image]': image, '#sq-dialog-title': heading, '[data-sq-description]': description, '[data-sq-close]': close, '[data-sq-book]': book})[key]};
  const slides = Array.from({length: 4}, (_, i) => {
    const trigger = element(), detail = element(), content = {hidden: i !== 0}, photo = {src: `style-${i}.jpg`, alt: `Style ${i}`};
    return {dataset: {title: `Style ${i}`, description: `Description ${i}`}, selected: i === 0, classList: {toggle(name, value) { slides[i].selected = value; }}, querySelector: key => ({'[data-sq-select]': trigger, '[data-sq-detail]': detail, '.sq-content': content, img: photo})[key], scrollIntoView() { this.scrolled = true; }};
  });
  const gallery = {querySelectorAll: () => slides, querySelector: key => ({'[data-sq-status]': status, '[data-sq-dialog]': dialog, '[data-sq-prev]': previous, '[data-sq-next]': next})[key]};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../frontend/static/customer-gallery.js'), 'utf8'), {document: {querySelectorAll: () => [gallery]}, window: {matchMedia: query => ({matches: query.includes('hover') ? !mobile : query.includes('max-width') ? mobile : false})}});
  return {slides, status, previous, next, dialog, book, image, heading};
}
test('controls cycle references and update accessible expanded state', () => {
  const f = fixture();
  f.next.events.click();
  assert.equal(f.slides[1].selected, true);
  assert.equal(f.slides[0].querySelector('.sq-content').hidden, true);
  assert.equal(f.slides[1].querySelector('[data-sq-select]').attrs['aria-expanded'], 'true');
  f.previous.events.click(); f.previous.events.click();
  assert.equal(f.slides[3].selected, true);
  assert.equal(f.status.textContent, '04 / 04 · Style 3');
});
test('keyboard selects panels; touch does not trigger desktop hover', () => {
  const f = fixture(true);
  f.slides[2].querySelector('[data-sq-select]').events.pointerenter({pointerType: 'touch'});
  assert.equal(f.slides[0].selected, true);
  let prevented = false;
  f.slides[0].querySelector('[data-sq-select]').events.keydown({key: 'End', preventDefault() { prevented = true; }});
  assert.equal(prevented, true);
  assert.equal(f.slides[3].selected, true);
  assert.equal(f.slides[3].scrolled, true);
});
test('reference opens locally and closes when continuing to booking', () => {
  const f = fixture();
  f.slides[2].querySelector('[data-sq-detail]').events.click();
  assert.equal(f.dialog.open, true);
  assert.equal(f.image.src, 'style-2.jpg');
  assert.equal(f.heading.textContent, 'Style 2');
  f.book.events.click();
  assert.equal(f.dialog.open, false);
});
