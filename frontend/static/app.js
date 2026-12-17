'use strict';

function buttonBusy(button, busy) {
    button.classList.toggle('operation-busy', busy);
    if (busy) {
        button.setAttribute('aria-busy', 'true');
        if (!button.querySelector('[data-button-loader]')) {
            const loader = document.createElement('span');
            loader.className = 'loader-grid';
            loader.setAttribute('aria-hidden', 'true');
            loader.setAttribute('data-button-loader', '');
            loader.innerHTML = '<span class="beforeEl"></span><span class="afterEl"></span>';
            button.prepend(loader);
        }
    } else {
        button.removeAttribute('aria-busy');
        button.querySelector('[data-button-loader]')?.remove();
    }
}

document.querySelectorAll('[data-report-download]').forEach(form => {
    form.addEventListener('submit', async event => {
        event.preventDefault();
        const button = form.querySelector('button[type=submit]');
        if (button.disabled) return;
        const status = form.querySelector('[data-report-status]');
        const start = form.elements.start.value, end = form.elements.end.value;
        if (start > end || (Date.parse(end) - Date.parse(start)) / 86400000 > 365) {
            status.textContent = 'Pilih rentang tanggal yang valid, maksimal 366 hari.';
            return;
        }
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 45000);
        button.disabled = true;
        buttonBusy(button, true);
        status.textContent = 'Menyiapkan laporan Excel…';
        try {
            const target = new URL(form.action, location.href);
            target.search = new URLSearchParams({ start, end });
            const response = await fetch(target, { signal: controller.signal, cache: 'no-store' });
            if (!response.ok || !response.headers.get('content-type')?.includes('spreadsheetml')) {
                throw new Error('Laporan belum dapat diunduh. Periksa rentang tanggal dan pastikan sesi admin masih aktif.');
            }
            const blob = await response.blob();
            const href = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = href;
            link.download = `laporan-ruang-pangkas-${start}-${end}.xlsx`;
            document.body.append(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(href), 1000);
            status.textContent = 'Laporan siap. Periksa unduhan di perangkatmu.';
        } catch (error) {
            status.textContent = error.name === 'AbortError' ? 'Unduhan terlalu lama. Coba rentang tanggal yang lebih pendek.' : error.message;
        } finally {
            clearTimeout(timer);
            button.disabled = false;
            buttonBusy(button, false);
        }
    });
});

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
    let slotController;
    const toDateString = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
    if (date) {
        const max = new Date(date.min + 'T00:00:00');
        max.setDate(max.getDate() + 60);
        date.max = toDateString(max);
    }
    async function load() {
        const current = ++revision;
        slotController?.abort();
        list.removeAttribute('aria-busy');
        start.value = '';
        submit.disabled = true;
        list.replaceChildren();
        const msg = document.createElement('p');
        msg.className = 'muted';
        msg.setAttribute('role', 'status');
        msg.textContent = 'Memeriksa jadwal…';
        list.append(msg);
        const query = new URLSearchParams({
            date: date.value
        });
        if (form.dataset.token) query.set('token', form.dataset.token);
        else {
            const service = form.querySelector('[name=service_id]:checked'),
                barber = form.querySelector('[name=barber_id]');
            if (!service) {
                msg.textContent = 'Layanan belum tersedia.';
                return;
            }
            query.set('service', service.value);
            if (barber?.value) query.set('barber', barber.value);
        }
        try {
            slotController = new AbortController();
            const controller = slotController;
            const timeout = setTimeout(() => controller.abort(), 25000);
            list.setAttribute('aria-busy', 'true');
            msg.classList.add('slot-loading');
            const loader = document.createElement('span');
            loader.className = 'loader-grid';
            loader.setAttribute('aria-hidden', 'true');
            loader.innerHTML = '<span class="beforeEl"></span><span class="afterEl"></span>';
            msg.prepend(loader);
            let response;
            try {
                response = await fetch('/api/slots?' + query.toString(), {
                    cache: 'no-store', signal: controller.signal, headers: { Accept: 'application/json' }
                });
            } finally { clearTimeout(timeout); }
            if (!response.headers.get('content-type')?.includes('application/json')) {
                throw new Error('Jadwal gagal dimuat dari server. Muat ulang halaman atau coba lagi sebentar.');
            }
            const data = await response.json();
            if (current !== revision) return;
            list.replaceChildren();
            if (!response.ok) throw new Error(data.error || 'Jadwal belum dapat dimuat.');
            if (!data.slots.length) {
                msg.textContent = date.value === date.min
                    ? 'Tidak ada jam tersedia hari ini. Jika jam operasional sudah lewat atau penuh, pilih tanggal besok.'
                    : 'Tidak ada jam tersedia pada tanggal ini. Coba tanggal lain, atau hubungi admin untuk mengecek jam kerja.';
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
            msg.textContent = error.name === 'TimeoutError' || error.name === 'AbortError'
                ? 'Memuat jadwal terlalu lama. Coba lagi atau pilih tanggal lain.'
                : (error.message || 'Koneksi gagal. Ubah tanggal untuk mencoba lagi.');
            const retry = document.createElement('button');
            retry.type = 'button';
            retry.className = 'btn outline small';
            retry.textContent = 'Coba lagi';
            retry.addEventListener('click', load);
            list.append(retry);
            list.append(msg);
        } finally {
            if (current === revision) {
                list.removeAttribute('aria-busy');
                msg.classList.remove('slot-loading');
            }
        }
    }
    form.querySelectorAll('[name=service_id],[name=barber_id],[name=date]').forEach(el => el.addEventListener('change', load));
    form.addEventListener('submit', event => {
        if (!start.value) {
            event.preventDefault();
            return;
        }
    });
    const disclosure = form.closest('details');
    if (disclosure && !disclosure.open) {
        const loadOnOpen = () => {
            if (!disclosure.open) return;
            disclosure.removeEventListener('toggle', loadOnOpen);
            load();
        };
        disclosure.addEventListener('toggle', loadOnOpen);
    } else {
        load();
    }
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
        buttonBusy(read, true);
        try {await post('/admin/notifications/read',{through_id:latest});await refresh();}
        catch(error){if(status)status.textContent=error.message;read.disabled=false;}
        finally {buttonBusy(read, false);}
    });
    const supported = window.isSecureContext && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
    document.querySelector('[data-push-enable]')?.addEventListener('click', async event => {
        const button=event.currentTarget;button.disabled=true;
        buttonBusy(button, true);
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
        finally {button.disabled=false;buttonBusy(button, false);}
    });
    document.querySelector('[data-push-disable]')?.addEventListener('click',async event=>{
        const button=event.currentTarget;button.disabled=true;
        buttonBusy(button, true);
        try {
            if(!supported)throw new Error('Push tidak tersedia pada browser ini.');
            const registration=await navigator.serviceWorker.getRegistration('/');
            const subscription=registration && await registration.pushManager.getSubscription();
            if(subscription){await post('/admin/notifications/unsubscribe',{endpoint:subscription.endpoint});await subscription.unsubscribe();}
            pushStatus.textContent='Notifikasi perangkat ini dinonaktifkan.';
        }catch(error){pushStatus.textContent=error.message;}
        finally{button.disabled=false;buttonBusy(button, false);}
    });
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
    setInterval(refresh,30000);
    // Dashboard already contains a current inbox. Avoid competing with its
    // initial assets and slot requests, particularly on mobile connections.
    if (list) {
        const unread = Number(list.dataset.unread || 0);
        badge.hidden = !unread;
        badge.textContent = unread > 99 ? '99+' : String(unread);
        bell.setAttribute('aria-label', `${unread} notifikasi admin belum dibaca`);
    } else setTimeout(refresh, 4000);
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
        if (start) {
            const date = new Date(start);
            const label = new Intl.DateTimeFormat('id-ID',{day:'numeric',month:'short',year:'numeric'}).format(date);
            scheduleText.textContent = label + ' · ' + start.slice(11,16) + ' WIB';
        } else {
            scheduleText.textContent = 'Pilih jam tersedia untuk melanjutkan.';
        }
    }
    form.addEventListener('change', updatePreview);
    updatePreview();
});
