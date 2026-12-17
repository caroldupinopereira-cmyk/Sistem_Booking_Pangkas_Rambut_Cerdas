'use strict';

// The header height changes with demo text, zoom, logo loading, and rotation.
// Measure its actual size instead of guessing separate offsets for each page.
(() => {
    const header = document.querySelector('[data-site-header]');
    if (!header) return;
    let lastHeight = 0;
    function measure() {
        const height = Math.ceil(header.getBoundingClientRect().height);
        if (height === lastHeight) return;
        lastHeight = height;
        document.documentElement.style.setProperty('--site-header-height', `${height}px`);
    }
    measure();
    if ('ResizeObserver' in window) new ResizeObserver(measure).observe(header);
    else window.addEventListener('resize', measure);
    window.addEventListener('pageshow', measure);
})();

(() => {
    const navigation = document.querySelector('[data-customer-nav]');
    if (!navigation) return;
    const links = [...navigation.querySelectorAll('a[href^="#"]')];
    function highlight() {
        const current = links.find(link => link.hash === location.hash) || links[0];
        links.forEach(link => {
            link.classList.toggle('cd-nav-current', link === current);
            if (link === current) link.setAttribute('aria-current', 'location');
            else link.removeAttribute('aria-current');
        });
    }
    highlight();
    window.addEventListener('hashchange', highlight);
    window.addEventListener('pageshow', highlight);
})();
