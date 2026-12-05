// Esquematizador site: the right download for this computer, the latest version number,
// light/dark, and a gentle entrance. No trackers, no outside libraries.
(function () {
  'use strict';

  var BASE = 'https://github.com/lkotlarenko/esquematizador/releases/latest/download/';
  var PHONE_NOTE = 'o programa é para computador: abra esta página no computador para instalar';
  var SYSTEMS = {
    windows: { file: 'Esquematizador-Instalador-Windows.exe', label: 'Baixar para Windows', note: 'Windows 10 ou 11' },
    mac: { file: 'Esquematizador-Instalador-macOS.dmg', label: 'Baixar para Mac', note: 'Macs com chip Apple (M1 ou mais novo)' },
    linux: { file: 'Esquematizador-Linux.AppImage', label: 'Baixar para Linux', note: 'um arquivo só, que já abre' }
  };

  function detect() {
    var nav = window.navigator || {};
    var platform = ((nav.userAgentData && nav.userAgentData.platform) || nav.platform || '').toLowerCase();
    var agent = (nav.userAgent || '').toLowerCase();
    if (/android|iphone|ipad|ipod/.test(agent) || (platform === 'macintel' && nav.maxTouchPoints > 1)) return 'phone';
    if (platform.indexOf('win') === 0 || agent.indexOf('windows') !== -1) return 'windows';
    if (platform.indexOf('mac') === 0 || agent.indexOf('mac os') !== -1) return 'mac';
    if (platform.indexOf('linux') !== -1 || agent.indexOf('linux') !== -1) return 'linux';
    return 'windows';
  }

  var system = detect();
  var chosen = SYSTEMS[system] || SYSTEMS.windows;
  var main = document.getElementById('download-main');
  var label = document.getElementById('download-label');
  var note = document.getElementById('download-note');
  var version = '';

  function showNote() {
    if (!note) return;
    var text = system === 'phone' ? PHONE_NOTE : chosen.note;
    note.textContent = (version ? 'Versão ' + version + ' · ' : 'Versão mais recente · ') + text;
  }

  if (main && label) {
    main.href = BASE + chosen.file;
    label.textContent = chosen.label;
  }
  showNote();

  // The visitor's own system: its card stands out, and the hero's "Também para" skips it.
  if (system !== 'phone') {
    document.querySelectorAll('[data-system="' + system + '"]').forEach(function (el) {
      el.classList.add('current');
    });
    // Its card gets the filled button; the others keep the soft one.
    document.querySelectorAll('.download-card').forEach(function (card) {
      var button = card.querySelector('.btn');
      if (!button) return;
      var mine = card.classList.contains('current');
      button.classList.toggle('btn-primary', mine);
      button.classList.toggle('btn-soft', !mine);
    });
  }

  // The latest version number is a nice extra: every link above works without it.
  if (window.fetch) {
    fetch('https://api.github.com/repos/lkotlarenko/esquematizador/releases/latest', {
      headers: { Accept: 'application/vnd.github+json' },
      credentials: 'omit',
      referrerPolicy: 'no-referrer'
    })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        var tag = data && typeof data.tag_name === 'string' ? data.tag_name.replace(/^v/, '') : '';
        if (/^\d+\.\d+\.\d+$/.test(tag)) {
          version = tag;
          showNote();
        }
      })
      .catch(function () {});
  }

  // Light / dark: follows the computer, and the button remembers a choice.
  var toggle = document.querySelector('.theme-toggle');
  function isDark() {
    var forced = document.documentElement.dataset.theme;
    if (forced) return forced === 'dark';
    return !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  }
  function syncToggle() {
    if (toggle) toggle.setAttribute('aria-pressed', isDark() ? 'true' : 'false');
  }
  if (toggle) {
    syncToggle();
    toggle.addEventListener('click', function () {
      var next = isDark() ? 'light' : 'dark';
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem('tema', next); } catch (e) {}
      syncToggle();
    });
  }

  // A thin line under the top bar once the page has scrolled.
  var top = document.querySelector('.top');
  if (top) {
    var onScroll = function () { top.classList.toggle('scrolled', window.scrollY > 8); };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  // Gentle entrance as sections scroll in (skipped when the computer asks for less motion).
  var items = document.querySelectorAll('.reveal');
  var calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (calm || !('IntersectionObserver' in window)) {
    items.forEach(function (el) { el.classList.add('visible'); });
    return;
  }
  var seen = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add('visible');
        seen.unobserve(entry.target);
      }
    });
  }, { rootMargin: '0px 0px -8% 0px' });
  items.forEach(function (el) { seen.observe(el); });
})();
