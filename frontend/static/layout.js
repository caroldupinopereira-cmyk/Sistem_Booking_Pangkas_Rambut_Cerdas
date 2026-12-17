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
