'use strict';

// Language toggle for the standalone terms page.
(() => {
  let current = 'sw';
  try {
    current = localStorage.getItem('tia-language') === 'en' ? 'en' : 'sw';
  } catch (_) {}
  const button = document.getElementById('publicLang');
  function show() {
    document.documentElement.lang = current;
    document.querySelectorAll('[data-terms]').forEach(x => (x.hidden = x.dataset.terms !== current));
    button.textContent = current === 'sw' ? 'EN' : 'SW';
  }
  button.onclick = () => {
    current = current === 'sw' ? 'en' : 'sw';
    show();
  };
  show();
})();
