// Skyglow translations. window.LANG and window.I18N come from /ui/lang.js, which the bridge builds from
// strings.json (Italian text -> [en, es, fr, de, pt]). T('Italian text', a, b) gives the text in the chosen
// language with {0} {1} filled in; anything missing from the dictionary stays as it is.
(function () {
  const ORDER = ['en', 'es', 'fr', 'de', 'pt'];
  const LOCALES = {it: 'it-IT', en: 'en-GB', es: 'es-ES', fr: 'fr-FR', de: 'de-DE', pt: 'pt-BR'};
  window.LANGS = [['it', 'Italiano'], ['en', 'English'], ['es', 'Español'], ['fr', 'Français'], ['de', 'Deutsch'], ['pt', 'Português']];
  window.LANG = LOCALES[window.LANG] ? window.LANG : 'it';
  window.LOCALE = () => LOCALES[window.LANG] || 'it-IT';
  window.T = function (s, ...a) {
    let r = s;
    if (window.LANG !== 'it') {
      const e = (window.I18N || {})[s], i = ORDER.indexOf(window.LANG);
      if (e && i >= 0 && e[i]) r = e[i];
    }
    return String(r).replace(/\{(\d)\}/g, (_, n) => a[n] ?? '');
  };
  // static text of a page: every text node / placeholder / aria-label / title that is a dictionary key
  window.translateDom = function (root) {
    document.documentElement.lang = window.LANG;
    if (window.LANG === 'it') return;
    const D = window.I18N || {};
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: n => (n.parentNode && /^(SCRIPT|STYLE)$/.test(n.parentNode.nodeName)) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT});
    const nodes = [];
    while (w.nextNode()) nodes.push(w.currentNode);
    nodes.forEach(n => { const t = n.nodeValue.trim(); if (t && D[t]) n.nodeValue = n.nodeValue.replace(t, window.T(t)); });
    root.querySelectorAll('[placeholder],[aria-label],[title]').forEach(el => ['placeholder', 'aria-label', 'title'].forEach(a => {
      const v = el.getAttribute(a); if (v && D[v]) el.setAttribute(a, window.T(v)); }));
  };
})();
