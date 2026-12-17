'use strict';

document.querySelectorAll('[data-squeeze-gallery]').forEach(gallery => {
    const slides = [...gallery.querySelectorAll('[data-sq-slide]')];
    const status = gallery.querySelector('[data-sq-status]');
    const dialog = gallery.querySelector('[data-sq-dialog]');
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
    const hover = window.matchMedia('(hover: hover) and (pointer: fine)');
    let active = 0;
    function activate(index, focus = false) {
        active = (index + slides.length) % slides.length;
        slides.forEach((slide, i) => {
            const selected = i === active;
            slide.classList.toggle('is-active', selected);
            slide.querySelector('[data-sq-select]').setAttribute('aria-expanded', String(selected));
            slide.querySelector('.sq-content').hidden = !selected;
        });
        status.textContent = `${String(active + 1).padStart(2, '0')} / ${String(slides.length).padStart(2, '0')} · ${slides[active].dataset.title}`;
        if (focus) slides[active].querySelector('[data-sq-select]').focus({ preventScroll: true });
        if (window.matchMedia('(max-width: 640px)').matches && focus) {
            slides[active].scrollIntoView({ block: 'nearest', inline: 'center', behavior: reduced.matches ? 'instant' : 'smooth' });
        }
    }
    slides.forEach((slide, index) => {
        const trigger = slide.querySelector('[data-sq-select]');
        trigger.addEventListener('click', () => activate(index));
        trigger.addEventListener('pointerenter', event => {
            if (hover.matches && event.pointerType === 'mouse') activate(index);
        });
        trigger.addEventListener('keydown', event => {
            const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: slides.length - 1 }[event.key];
            if (next === undefined) return;
            event.preventDefault();
            activate(next, true);
        });
        slide.querySelector('[data-sq-detail]').addEventListener('click', () => {
            if (typeof dialog.showModal !== 'function') return;
            const source = slide.querySelector('img');
            const image = dialog.querySelector('[data-sq-image]');
            image.src = source.src;
            image.alt = source.alt;
            dialog.querySelector('#sq-dialog-title').textContent = slide.dataset.title;
            dialog.querySelector('[data-sq-description]').textContent = slide.dataset.description;
            dialog.showModal();
        });
    });
    gallery.querySelector('[data-sq-prev]').addEventListener('click', () => activate(active - 1, true));
    gallery.querySelector('[data-sq-next]').addEventListener('click', () => activate(active + 1, true));
    if ('IntersectionObserver' in window) {
        const observer = new IntersectionObserver(entries => {
            if (!window.matchMedia('(max-width: 640px)').matches) return;
            const visible = entries.find(entry => entry.isIntersecting && entry.intersectionRatio >= 0.65);
            if (visible) activate(slides.indexOf(visible.target));
        }, { root: gallery.querySelector('.sq-track'), threshold: 0.65 });
        slides.forEach(slide => observer.observe(slide));
    }
    dialog.querySelector('[data-sq-close]').addEventListener('click', () => dialog.close());
    dialog.querySelector('[data-sq-book]').addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', event => {
        const bounds = dialog.getBoundingClientRect();
        if (event.target === dialog && (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom)) dialog.close();
    });
});
