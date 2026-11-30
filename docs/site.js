// Esquematizador site: pick the right download, show the latest version, light/dark, gentle entrance.
(function () {
  'use strict';

  var BASE = 'https://github.com/lkotlarenko/esquematizador/releases/latest/download/';
  var SYSTEMS = {
    windows: { file: 'Esquematizador-Instalador-Windows.exe', label: 'Baixar para Windows', note: 'Windows 10 ou 11' },
    mac: { file: 'Esquematizador-Instalador-macOS.dmg', label: 'Baixar para Mac', note: 'Macs com chip Apple (M1 ou mais novo)' },
    linux: { file: 'Esquematizador-Linux.AppImage', label: 'Baixar para Linux', note: 'Arquivo AppImage' }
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
  var main = document.getElementById('download-main');
  var label = document.getElementById('download-label');
  var note = document.getElementById('download-note');
  var version = '';

  function showNote(text) {
    note.textContent = (version ? 'Versão ' + version + ' · ' : 'Versão mais recente · ') + text;
  }

  if (system === 'phone') {
    main.href = BASE + SYSTEMS.windows.file;
    label.textContent = SYSTEMS.windows.label;
    showNote('o programa é para computador: abra esta página no computador para instalar');
    var others = document.querySelector('.others');
    if (others) others.open = true;
  } else {
    main.href = BASE + SYSTEMS[system].file;
    label.textContent = SYSTEMS[system].label;
    showNote(SYSTEMS[system].note);
  }

  // The latest version number is a nice extra: the links above work without it.
  if (window.fetch) {
    fetch('https://api.github.com/repos/lkotlarenko/esquematizador/releases/latest', { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        var tag = data && typeof data.tag_name === 'string' ? data.tag_name.replace(/^v/, '') : '';
        if (/^\d+\.\d+\.\d+$/.test(tag)) {
          version = tag;
          showNote(system === 'phone' ? 'o programa é para computador: abra esta página no computador para instalar' : SYSTEMS[system].note);
        }
      })
      .catch(function () {});
  }

  // Light / dark: follows the computer, and the button remembers a choice.
  var toggle = document.querySelector('.theme-toggle');
  function currentDark() {
    var forced = document.documentElement.dataset.theme;
    if (forced) return forced === 'dark';
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  }
  if (toggle) {
    toggle.addEventListener('click', function () {
      var next = currentDark() ? 'light' : 'dark';
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem('tema', next); } catch (e) {}
    });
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
