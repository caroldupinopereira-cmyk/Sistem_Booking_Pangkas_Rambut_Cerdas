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

(() => {
    const toggle = document.querySelector('[data-sidebar-toggle]');
    if (!toggle) return;
    const sidebar = document.getElementById('admin-sidebar');
    const backdrop = document.querySelector('[data-sidebar-backdrop]');
    if (!toggle || !sidebar || !backdrop) return;
    const mobile = window.matchMedia('(max-width: 760px)');
    const main = document.querySelector('main');
    const footer = document.querySelector('footer');
    let collapsed = false;
    let mobileOpen = false;
    try { collapsed = localStorage.getItem('admin-sidebar-collapsed') === '1'; } catch {}
    toggle.hidden = false;
    document.body.classList.add('admin-sidebar-ready');
    function render() {
        const expanded = mobile.matches ? mobileOpen : !collapsed;
        document.body.classList.toggle('admin-sidebar-collapsed', collapsed);
        document.body.classList.toggle('admin-sidebar-mobile-open', mobile.matches && mobileOpen);
        toggle.setAttribute('aria-expanded', String(expanded));
        toggle.setAttribute('aria-label', expanded ? 'Tutup menu admin' : 'Buka menu admin');
        backdrop.hidden = !(mobile.matches && mobileOpen);
        sidebar.inert = mobile.matches && !mobileOpen;
        if (main) main.inert = mobile.matches && mobileOpen;
        if (footer) footer.inert = mobile.matches && mobileOpen;
        if (mobile.matches && mobileOpen) {
            sidebar.setAttribute('role', 'dialog');
            sidebar.setAttribute('aria-modal', 'true');
        } else {
            sidebar.removeAttribute('role');
            sidebar.removeAttribute('aria-modal');
        }
    }
    function closeMobile(restoreFocus = true) {
        mobileOpen = false;
        render();
        if (restoreFocus) toggle.focus();
    }
    toggle.addEventListener('click', () => {
        if (mobile.matches) {
            mobileOpen = !mobileOpen;
            render();
            if (mobileOpen) sidebar.querySelector('a')?.focus();
            else toggle.focus();
        } else {
            collapsed = !collapsed;
            try { localStorage.setItem('admin-sidebar-collapsed', collapsed ? '1' : '0'); } catch {}
            render();
        }
    });
    backdrop.addEventListener('click', () => closeMobile());
    sidebar.querySelector('[data-sidebar-close]')?.addEventListener('click', () => closeMobile());
    sidebar.addEventListener('click', event => {
        const link = event.target.closest('a');
        if (mobile.matches && link && !event.defaultPrevented && event.button === 0 &&
            !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) closeMobile(false);
    });
    document.addEventListener('keydown', event => {
        if (!mobile.matches || !mobileOpen) return;
        if (event.key === 'Escape') { event.preventDefault(); closeMobile(); return; }
        if (event.key !== 'Tab') return;
        const targets = [...sidebar.querySelectorAll('a[href],button:not([disabled])')];
        const index = targets.indexOf(document.activeElement);
        if (index < 0 || (event.shiftKey && index === 0) || (!event.shiftKey && index === targets.length - 1)) {
            event.preventDefault();
            targets[event.shiftKey ? targets.length - 1 : 0].focus();
        }
    });
    function resize() { mobileOpen = false; render(); }
    if (mobile.addEventListener) mobile.addEventListener('change', resize);
    else mobile.addListener(resize);
    window.addEventListener('pageshow', () => closeMobile(false));
    render();
})();
