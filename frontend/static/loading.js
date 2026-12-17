'use strict';

// Registered separately from page features so their failures cannot disable
// navigation feedback. Window handlers run after form validation listeners.
(() => {
    const overlay = document.querySelector('[data-process-overlay]');
    if (!overlay) return;
    const message = overlay.querySelector('[data-process-message]');
    const detail = overlay.querySelector('[data-process-detail]');
    let pending = false;
    let slowTimer;
    function reset() {
        pending = false;
        clearTimeout(slowTimer);
        overlay.hidden = true;
        document.body.removeAttribute('aria-busy');
        document.body.classList.remove('admin-navigating');
        document.querySelectorAll('.sidebar a.is-loading').forEach(link => link.classList.remove('is-loading'));
    }
    function show(text) {
        if (pending) return false;
        pending = true;
        message.textContent = text;
        if (detail) detail.textContent = 'Permintaanmu sedang diproses.';
        overlay.hidden = false;
        document.body.setAttribute('aria-busy', 'true');
        slowTimer = setTimeout(() => {
            if (detail) detail.textContent = 'Server masih merespons. Tunggu sebentar dan jangan kirim ulang formulir.';
        }, 15000);
        return true;
    }
    const labels = {
        '/masuk': 'Membuka halaman masuk…', '/login': 'Membuka login admin…',
        '/daftar': 'Membuka pendaftaran…', '/verifikasi': 'Membuka verifikasi akun…',
        '/book': 'Menyiapkan booking…', '/dasbor': 'Membuka dasbor…',
        '/auth/google': 'Menghubungkan ke Google…', '/admin': 'Membuka dashboard admin…',
        '/admin/settings': 'Membuka pengaturan…', '/admin/messages': 'Membuka pesan email…',
        '/admin/analytics': 'Membuka analisis…', '/admin/walkin': 'Menyiapkan kunjungan…',
    };
    window.addEventListener('click', event => {
        const link = event.target.closest?.('a');
        if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
            event.shiftKey || event.altKey || link.hasAttribute('download') ||
            link.hasAttribute('data-no-loading') || (link.target && link.target !== '_self')) return;
        const target = new URL(link.href, location.href);
        if (!['http:', 'https:'].includes(target.protocol) || target.origin !== location.origin ||
            (target.pathname === location.pathname && target.search === location.search &&
                (target.hash || link.getAttribute?.('href')?.startsWith('#')))) return;
        if (!show(labels[target.pathname] || 'Membuka halaman…')) event.preventDefault();
    });
    window.addEventListener('submit', event => {
        const form = event.target;
        if (event.defaultPrevented || form.method.toLowerCase() === 'dialog' ||
            form.hasAttribute('data-no-loading')) return;
        const submitter = event.submitter;
        const formTarget = submitter?.getAttribute('formtarget') || form.target;
        if (formTarget && formTarget !== '_self') return;
        const target = new URL(submitter?.formAction && submitter.hasAttribute('formaction') ? submitter.formAction : form.action, location.href);
        if (target.origin !== location.origin) return;
        const method = (submitter?.getAttribute('formmethod') || form.method).toLowerCase();
        const text = method === 'get' ? 'Memuat hasil…'
            : ['/masuk', '/login', '/demo/masuk'].includes(target.pathname) ? 'Sedang masuk…'
            : ['/keluar', '/logout'].includes(target.pathname) ? 'Sedang keluar…'
            : target.pathname === '/daftar' ? 'Memproses pendaftaran…'
            : target.pathname === '/verifikasi' ? 'Memverifikasi akun…' : 'Menyimpan perubahan…';
        if (!show(text)) event.preventDefault();
    });
    window.addEventListener('pageshow', reset);
})();
