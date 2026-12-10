'use strict';

document.querySelectorAll('[data-flash-message]').forEach(message => {
    const duration = message.classList.contains('error') ? 8000 : 5000;
    window.setTimeout(() => {
        message.classList.add('is-dismissing');
        window.setTimeout(() => message.remove(), 250);
    }, duration);
});

document.querySelectorAll('.slot-form').forEach(form => {
    const list = form.querySelector('.slot-list'),
        start = form.querySelector('[name=start]'),
        submit = form.querySelector('.booking-submit'),
        date = form.querySelector('[name=date]');
    let revision = 0;
    const toDateString = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
    if (date) {
        const max = new Date(date.min + 'T00:00:00');
        max.setDate(max.getDate() + 60);
        date.max = toDateString(max);
    }
    async function load() {
        const current = ++revision;
        start.value = '';
        submit.disabled = true;
        list.replaceChildren();
        const msg = document.createElement('p');
        msg.className = 'muted';
        msg.textContent = 'Memeriksa jadwal…';
        list.append(msg);
        const query = new URLSearchParams({
            date: date.value
        });
        if (form.dataset.token) query.set('token', form.dataset.token);
        else {
            const service = form.querySelector('[name=service_id]:checked'),
                barber = form.querySelector('[name=barber_id]');
            if (!service || !barber?.value) {
                msg.textContent = 'Layanan atau kapster belum tersedia.';
                return;
            }
            query.set('service', service.value);
            query.set('barber', barber.value);
        }
        try {
            const response = await fetch('/api/slots?' + query.toString(), {
                cache: 'no-store',
                signal: AbortSignal.timeout(25000),
                headers: {
                    Accept: 'application/json'
                }
            });
            if (!response.headers.get('content-type')?.includes('application/json')) {
                throw new Error('Jadwal gagal dimuat dari server. Muat ulang halaman atau coba lagi sebentar.');
            }
            const data = await response.json();
            if (current !== revision) return;
            list.replaceChildren();
            if (!response.ok) throw new Error(data.error || 'Jadwal belum dapat dimuat.');
            if (!data.slots.length) {
                msg.textContent = date.value === date.min
                    ? 'Tidak ada jam tersedia hari ini. Jika jam operasional sudah lewat atau penuh, pilih tanggal besok atau kapster lain.'
                    : 'Tidak ada jam tersedia pada tanggal ini. Coba tanggal atau kapster lain, atau hubungi admin untuk mengecek jam kerja.';
                list.append(msg);
                return;
            }
            for (const slot of data.slots) {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'slot';
                button.textContent = slot.label;
                button.title = `${slot.label}–${slot.end} WIB`;
                button.setAttribute('aria-pressed', 'false');
                button.addEventListener('click', () => {
                    list.querySelectorAll('.slot').forEach(b => {
                        b.classList.remove('selected');
                        b.setAttribute('aria-pressed', 'false');
                    });
                    button.classList.add('selected');
                    button.setAttribute('aria-pressed', 'true');
                    start.value = slot.value;
                    start.dispatchEvent(new Event('change', {bubbles: true}));
                    submit.disabled = false;
                });
                list.append(button);
            }
        } catch (error) {
            if (current !== revision) return;
            list.replaceChildren();
            msg.textContent = error.name === 'TimeoutError'
                ? 'Memuat jadwal terlalu lama. Coba lagi atau pilih tanggal lain.'
                : (error.message || 'Koneksi gagal. Ubah tanggal untuk mencoba lagi.');
            const retry = document.createElement('button');
            retry.type = 'button';
            retry.className = 'btn outline small';
            retry.textContent = 'Coba lagi';
            retry.addEventListener('click', load);
            list.append(retry);
            list.append(msg);
        }
    }
    form.querySelectorAll('[name=service_id],[name=barber_id],[name=date]').forEach(el => el.addEventListener('change', load));
    form.addEventListener('submit', event => {
        if (!start.value) {
            event.preventDefault();
            return;
        }
    });
    load();
});
document.querySelectorAll('form[data-confirm]').forEach(form => form.addEventListener('submit', event => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
}));
document.querySelectorAll('[data-copy-link]').forEach(button => button.addEventListener('click', async () => {
    const result = document.querySelector('.copy-result');
    try {
        await navigator.clipboard.writeText(location.origin + location.pathname);
        result.textContent = 'Tautan berhasil disalin.';
    } catch {
        result.textContent = 'Salin alamat halaman ini dari kolom alamat browser.';
    }
}));

// Admin inbox polls only while visible; messages are rendered as text, never HTML.
(() => {
    const bell = document.querySelector('[data-admin-notifications]');
    if (!bell) return;
    const badge = bell.querySelector('[data-notification-count]');
    const list = document.querySelector('[data-notifications-list]');
    const read = document.querySelector('[data-notifications-read]');
    const status = document.querySelector('[data-notifications-status]');
    const pushStatus = document.querySelector('[data-push-status]');
    const announce = document.querySelector('[data-notification-announcement]');
    let latest = Number(list?.dataset.latestId || 0), previous = null, pending = false;
    async function post(url, data = {}) {
        const response = await fetch(url, {method:'POST',headers:{Accept:'application/json'},body:new URLSearchParams({csrf:bell.dataset.csrf,...data})});
        if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('Sesi admin berakhir. Masuk kembali untuk melanjutkan.');
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'Permintaan belum berhasil. Muat ulang halaman dan coba lagi.');
        return result;
    }
    async function refresh() {
        if (document.hidden || pending) return;
        pending = true;
        try {
            const response = await fetch('/admin/notifications',{cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(20000)});
            if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw new Error();
            const data = await response.json();
            latest = data.latest_id;
            badge.textContent = data.unread > 99 ? '99+' : String(data.unread);
            badge.hidden = !data.unread;
            bell.setAttribute('aria-label',`${data.unread} notifikasi admin belum dibaca`);
            if (read) read.disabled = !data.unread;
            if (previous !== null && latest > previous && announce) announce.textContent = 'Ada pembaruan booking baru. Periksa daftar notifikasi.';
            previous = latest;
            if (list) {
                list.replaceChildren();
                for (const item of data.items) {
                    const link = document.createElement('a');
                    link.className = 'notification-item' + (item.read_at ? '' : ' is-unread');
                    link.href = '/booking/' + encodeURIComponent(item.token);
                    for (const [tag,text] of [['strong',item.title],['span',item.body],['small',item.created.replace('T',' ')+' WIB']]) {
                        const node = document.createElement(tag);node.textContent = text;link.append(node);
                    }
                    list.append(link);
                }
                if (!data.items.length) {const empty=document.createElement('p');empty.className='muted';empty.textContent='Belum ada notifikasi pelanggan.';list.append(empty);}
            }
            if (status) status.textContent = 'Terhubung. Pembaruan otomatis setiap 30 detik saat halaman aktif.';
        } catch {
            if (status) status.textContent = 'Pembaruan belum berhasil. Jika sesi berakhir, masuk kembali. Akan dicoba lagi otomatis.';
        } finally { pending = false; }
    }
    read?.addEventListener('click', async () => {
        read.disabled = true;
        try {await post('/admin/notifications/read',{through_id:latest});await refresh();}
        catch(error){if(status)status.textContent=error.message;read.disabled=false;}
    });
    const supported = window.isSecureContext && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
    document.querySelector('[data-push-enable]')?.addEventListener('click', async event => {
        const button=event.currentTarget;button.disabled=true;
        try {
            if (!supported) throw new Error('Browser belum mendukung push. Di iPhone/iPad, tambahkan ke Layar Utama dan buka aplikasi dari sana.');
            if (await Notification.requestPermission() !== 'granted') throw new Error('Izin belum diberikan. Atur izin notifikasi website pada browser jika ingin mengaktifkannya.');
            await navigator.serviceWorker.register('/sw.js');
            const registration=await navigator.serviceWorker.ready;
            const key=await post('/admin/notifications/push-key');
            const bytes=Uint8Array.from(atob(key.public_key.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-key.public_key.length%4)%4)),character=>character.charCodeAt(0));
            let subscription=await registration.pushManager.getSubscription();
            if(!subscription) subscription=await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:bytes});
            await post('/admin/notifications/subscribe',{subscription:JSON.stringify(subscription.toJSON())});
            pushStatus.textContent='Notifikasi perangkat aktif. Booking pelanggan berikutnya akan mengirim pemberitahuan ke perangkat ini.';
        } catch(error) {pushStatus.textContent=error.message;}
        finally {button.disabled=false;}
    });
    document.querySelector('[data-push-disable]')?.addEventListener('click',async event=>{
        const button=event.currentTarget;button.disabled=true;
        try {
            if(!supported)throw new Error('Push tidak tersedia pada browser ini.');
            const registration=await navigator.serviceWorker.getRegistration('/');
            const subscription=registration && await registration.pushManager.getSubscription();
            if(subscription){await post('/admin/notifications/unsubscribe',{endpoint:subscription.endpoint});await subscription.unsubscribe();}
            pushStatus.textContent='Notifikasi perangkat ini dinonaktifkan.';
        }catch(error){pushStatus.textContent=error.message;}
        finally{button.disabled=false;}
    });
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
    setInterval(refresh,30000);
    refresh();
})();

(() => {
    const panel=document.querySelector('[data-customer-notifications]');
    if(!panel)return;
    let loading=false;
    async function refreshCustomerNotifications(){
        if(document.hidden||loading)return;loading=true;
        try{
            const response=await fetch('/dasbor/notifications',{cache:'no-store',headers:{Accept:'application/json'},signal:AbortSignal.timeout(20000)});
            if(!response.ok||!response.headers.get('content-type')?.includes('application/json'))throw new Error();
            const data=await response.json(),list=panel.querySelector('[data-customer-notifications-list]');
            list.replaceChildren();
            for(const item of data.items){
                const link=document.createElement('a');link.className='notification-item is-unread';link.href='/booking/'+encodeURIComponent(item.token);
                for(const [tag,text] of [['strong',item.title],['span',item.body],['small',item.code+' · '+item.created.replace('T',' ')+' WIB']]){const node=document.createElement(tag);node.textContent=text;link.append(node);}
                list.append(link);
            }
            if(!data.items.length){const empty=document.createElement('p');empty.className='muted';empty.textContent='Belum ada perubahan dari admin.';list.append(empty);}
            panel.querySelector('[data-customer-notifications-status]').textContent=panel.dataset.demoMode==='1' ? 'Diperbarui otomatis. Email dan push tidak dikirim selama demo.' : 'Diperbarui otomatis saat halaman aktif.';
        }catch{panel.querySelector('[data-customer-notifications-status]').textContent='Pembaruan otomatis belum berhasil. Muat ulang halaman untuk melihat perubahan terbaru.';}
        finally{loading=false;}
    }
    setInterval(refreshCustomerNotifications,30000);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshCustomerNotifications();});
})();

// Reveal homepage sections once as they enter the viewport. Content stays
// visible when JavaScript, IntersectionObserver, or motion is unavailable.
(() => {
    const items = document.querySelectorAll('.home-services [data-reveal]');
    if (!items.length || !('IntersectionObserver' in window) ||
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const observer = new IntersectionObserver(entries => {
        for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            entry.target.classList.add('is-revealed');
            observer.unobserve(entry.target);
        }
    }, {threshold: 0.12});
    items.forEach((item, index) => {
        item.style.setProperty('--reveal-delay', `${(index % 3) * 65}ms`);
        observer.observe(item);
    });
})();

// Haircut references: filtering and a keyboard-accessible native dialog.
(() => {
    const gallery = document.querySelector('[data-hair-gallery]');
    if (!gallery) return;
    const cards = [...gallery.querySelectorAll('[data-hair-category]')];
    const filters = [...gallery.querySelectorAll('[data-hair-filter]')];
    const status = gallery.querySelector('[data-hair-status]');
    gallery.querySelector('.hair-filters').hidden = false;
    filters.forEach(button => button.addEventListener('click', () => {
        const category = button.dataset.hairFilter;
        filters.forEach(filter => filter.setAttribute('aria-pressed', String(filter === button)));
        cards.forEach(card => { card.hidden = category !== 'all' && card.dataset.hairCategory !== category; });
        status.textContent = `${cards.filter(card => !card.hidden).length} referensi model rambut ditampilkan.`;
    }));
    const dialog = gallery.querySelector('[data-hair-dialog]');
    if (typeof dialog.showModal !== 'function') return;
    gallery.querySelectorAll('[data-hair-view]').forEach(button => {
        button.hidden = false;
        button.addEventListener('click', () => {
            const card = button.closest('.hair-card'), image = card.querySelector('img');
            const detailImage = dialog.querySelector('[data-hair-detail-image]');
            detailImage.src = image.src; detailImage.alt = image.alt;
            dialog.querySelector('#hair-detail-title').textContent = card.querySelector('h3').textContent;
            dialog.querySelector('[data-hair-detail-description]').textContent = card.querySelector('.hair-description').textContent;
            dialog.showModal();
        });
    });
    dialog.querySelector('[data-hair-close]').addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', event => {
        const bounds = dialog.getBoundingClientRect();
        if (event.target === dialog && (event.clientX < bounds.left || event.clientX > bounds.right ||
            event.clientY < bounds.top || event.clientY > bounds.bottom)) dialog.close();
    });
})();

// Password visibility is local to each field; credentials stay in the form.
document.querySelectorAll('[data-password-toggle]').forEach(button => {
    button.addEventListener('click', () => {
        const input = document.getElementById(button.getAttribute('aria-controls'));
        if (!input) return;
        const show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        button.setAttribute('aria-pressed', String(show));
        button.setAttribute('aria-label', show ? 'Sembunyikan password' : 'Tampilkan password');
        button.querySelector('[data-password-label]').textContent = show ? 'Sembunyikan' : 'Tampilkan';
    });
});

// Keep the customer's confirmation summary in sync with the booking form.
document.querySelectorAll('[data-booking-preview]').forEach(form => {
    const serviceText = form.querySelector('[data-preview-service]');
    const priceText = form.querySelector('[data-preview-price]');
    const durationText = form.querySelector('[data-preview-duration]');
    const scheduleText = form.querySelector('[data-preview-schedule]');
    const currency = new Intl.NumberFormat('id-ID', {style:'currency',currency:'IDR',maximumFractionDigits:0});
    function updatePreview() {
        const service = form.querySelector('[name=service_id]:checked');
        const start = form.querySelector('[name=start]').value;
        const barber = form.querySelector('[name=barber_id]');
        serviceText.textContent = service?.dataset.serviceName || 'Pilih layanan';
        priceText.textContent = service ? currency.format(Number(service.dataset.servicePrice)) : '—';
        durationText.textContent = service ? service.dataset.serviceDuration + ' menit' : 'Durasi layanan';
        if (start && barber?.selectedOptions.length) {
            const date = new Date(start);
            const label = new Intl.DateTimeFormat('id-ID',{day:'numeric',month:'short',year:'numeric'}).format(date);
            scheduleText.textContent = barber.selectedOptions[0].textContent + ' · ' + label + ' · ' + start.slice(11,16) + ' WIB';
        } else {
            scheduleText.textContent = 'Pilih jam tersedia untuk melanjutkan.';
        }
    }
    form.addEventListener('change', updatePreview);
    updatePreview();
});

// Show a processing screen only for real submissions/navigation, never slot fetches.
(() => {
    const overlay = document.querySelector('[data-process-overlay]');
    if (!overlay) return;
    const message = overlay.querySelector('[data-process-message]');
    const host = overlay.querySelector('[data-process-loader]');
    const moduleUrl = document.querySelector('script[data-loader-module]')?.dataset.loaderModule;
    let preparing;
    let pending = false;
    function prepareLoader() {
        if (!moduleUrl || preparing) return;
        // Server-rendered matching markup provides immediate animation even if
        // navigation starts before the React chunk has finished downloading.
        preparing = import(moduleUrl).then(module => module.mountLoader(host)).catch(() => { preparing = undefined; });
    }
    function showProcessing(text) {
        if (pending) return false;
        pending = true;
        message.textContent = text;
        overlay.hidden = false;
        document.body.setAttribute('aria-busy', 'true');
        prepareLoader();
        return true;
    }
    document.addEventListener('focusin', event => {
        if (event.target.closest('form[method="post"], a[href*="/auth/google"], a[href="/masuk"], a[href="/daftar"], a[href="/login"], a[href="/book"], a[href="/dasbor"]')) prepareLoader();
    });
    document.addEventListener('pointerover', event => {
        if (event.target.closest('form[method="post"], a[href*="/auth/google"], a[href="/masuk"], a[href="/daftar"], a[href="/login"], a[href="/book"], a[href="/dasbor"]')) prepareLoader();
    }, {passive:true});
    document.addEventListener('submit', event => {
        const form = event.target;
        if (event.defaultPrevented || form.method.toLowerCase() !== 'post' ||
            (form.target && form.target !== '_self')) return;
        const action = new URL(form.action, location.href);
        if (action.origin !== location.origin) return;
        const text = ['/masuk','/login','/demo/masuk'].includes(action.pathname) ? 'Sedang masuk…'
            : ['/keluar','/logout'].includes(action.pathname) ? 'Sedang keluar…'
            : action.pathname === '/daftar' ? 'Memproses pendaftaran…'
            : action.pathname === '/verifikasi' ? 'Memverifikasi akun…'
            : 'Menyimpan perubahan…';
        if (!showProcessing(text)) event.preventDefault();
    });
    document.addEventListener('click', event => {
        const link = event.target.closest('a');
        if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
            event.shiftKey || event.altKey || link.hasAttribute('download') ||
            (link.target && link.target !== '_self')) return;
        const target = new URL(link.href, location.href);
        if (target.origin !== location.origin ||
            (target.pathname === location.pathname && target.search === location.search)) return;
        const labels = {
            '/masuk': 'Membuka halaman masuk…',
            '/daftar': 'Membuka pendaftaran akun…',
            '/login': 'Membuka login admin…',
            '/book': 'Menyiapkan halaman booking…',
            '/dasbor': 'Membuka dasbor…',
            '/verifikasi': 'Membuka verifikasi akun…',
            '/auth/google': 'Menghubungkan ke Google…',
        };
        if (!labels[target.pathname]) return;
        event.preventDefault();
        if (!showProcessing(labels[target.pathname])) return;
        // Let the browser paint the loading screen before navigating, including
        // when the destination is cached. No artificial waiting timer is added.
        window.requestAnimationFrame(() => {
            window.requestAnimationFrame(() => location.assign(target.href));
        });
    });
    window.addEventListener('pageshow', () => {
        pending = false;
        overlay.hidden = true;
        document.body.removeAttribute('aria-busy');
    });
})();
