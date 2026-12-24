'use strict';

let publicLang = localStorage.getItem('tia-language') || 'en';
if (!['en', 'sw'].includes(publicLang)) publicLang = 'en';
let releaseData = null;
const p$ = id => document.getElementById(id);
const pl = (en, sw) => (publicLang === 'sw' ? sw : en);
function renderReleases() {
  const ok = releaseData?.status === 'ok';
  for (const platform of ['android', 'ios']) {
    const item = ok ? releaseData[platform] : null;
    const valid = item && typeof item.version === 'string' && /^\d+\.\d+\.\d+$/.test(item.version);
    const link = p$(platform + 'Download'),
      version = p$(platform + 'Version');
    if (valid) {
      link.href = '/download/' + platform;
      link.removeAttribute('aria-disabled');
      link.classList.remove('unavailable');
      link.textContent = platform === 'android' ? pl('Download APK', 'Pakua APK') : pl('Get app', 'Pakua app');
      version.textContent = platform === 'android' ? 'APK' : 'App Store / TestFlight';
    } else {
      link.removeAttribute('href');
      link.setAttribute('aria-disabled', 'true');
      link.classList.add('unavailable');
      link.textContent = pl('Not published', 'Bado');
      version.textContent = platform === 'android' ? 'APK' : 'App Store / TestFlight';
    }
  }
  p$('releaseStatus').textContent = !releaseData
    ? pl('Checking…', 'Inakagua…')
    : !ok
      ? pl('Unable to check availability.', 'Imeshindwa kukagua upatikanaji.')
      : '';
}
function translatePublic() {
  document.documentElement.lang = publicLang;
  document.querySelectorAll('[data-en][data-sw]').forEach(el => (el.textContent = el.dataset[publicLang]));
  p$('publicLang').textContent = publicLang === 'en' ? 'SW' : 'EN';
  p$('publicLang').setAttribute('aria-label', pl('Switch to Kiswahili', 'Badili kuwa English'));
  renderReleases();
}
p$('publicLang').onclick = () => {
  publicLang = publicLang === 'en' ? 'sw' : 'en';
  localStorage.setItem('tia-language', publicLang);
  translatePublic();
};
async function checkReleases() {
  try {
    const r = await fetch('/api/mobile/releases', {
      cache: 'no-store'
    });
    if (!r.ok) throw Error();
    releaseData = await r.json();
  } catch (_) {
    releaseData = {
      status: 'unavailable'
    };
  }
  renderReleases();
}
translatePublic();
checkReleases();
// A page left open can discover newly published releases without a reload.
if (typeof window !== 'undefined' && typeof window.setInterval === 'function') {
  window.setInterval(() => {
    if (!document.hidden) checkReleases();
  }, 60000);
  window.addEventListener('focus', checkReleases);
}
if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
  function openSection() {
    const id = window.location.hash.slice(1);
    if (id === 'features' || id === 'plans') {
      const detail = p$(id);
      if (detail) detail.open = true;
    }
  }
  window.addEventListener('hashchange', openSection);
  openSection();
}
