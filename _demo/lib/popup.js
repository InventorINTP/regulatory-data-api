(function () {
  'use strict';
  var K = globalThis.KBIS;
  var $ = function (id) { return document.getElementById(id); };

  var tabId = null;
  var pageActive = false;
  var prefilled = '';

  var style = document.createElement('style');
  style.textContent = K.REPORT_CSS;
  document.head.appendChild(style);

  function setStatus(text, isError) {
    var s = $('status');
    s.textContent = text || '';
    s.className = isError ? 'error' : '';
  }

  function openSettings(e) {
    if (e) e.preventDefault();
    chrome.runtime.openOptionsPage();
  }
  $('open-settings').addEventListener('click', openSettings);
  $('notice-settings').addEventListener('click', openSettings);

  async function init() {
    var stored = await chrome.storage.local.get('apiKey');
    $('notice-nokey').hidden = !!(stored.apiKey && stored.apiKey.trim());

    try {
      var tabs = await chrome.tabs.query({ active: true, currentWindow: true });
      var tab = tabs[0];
      if (!tab || !/^https?:/i.test(tab.url || '')) return;
      tabId = tab.id;
      // Opening the popup grants activeTab for this tab, so we can attach the scanner.
      await chrome.scripting.executeScript({
        target: { tabId: tabId },
        files: ['lib/shared.js', 'lib/report.js', 'content.js']
      });
      pageActive = true;
      var res = await chrome.tabs.sendMessage(tabId, { type: 'KBIS_GET_SELECTION' });
      if (res && res.text && res.text.trim()) {
        $('ingredients').value = res.text.trim();
        prefilled = $('ingredients').value;
        setStatus('Loaded your selection from this page.');
      } else {
        setStatus('Tip: select an ingredient list on this page and click the "Check ingredients" button that appears.');
      }
    } catch (e) {
      pageActive = false; // restricted page (chrome://, Web Store, PDF viewer ...) — paste mode still works
    }
  }

  async function runCheck() {
    var text = $('ingredients').value;
    var result = $('result');
    result.textContent = '';
    if (!text.trim()) {
      setStatus('Paste or select an ingredient list first.', true);
      return;
    }
    $('check').disabled = true;
    setStatus('Checking… the first request can take up to a minute while the server wakes up.');
    try {
      var res = await chrome.runtime.sendMessage({ type: 'KBIS_CHECK', text: text });
      if (!res || !res.ok) {
        setStatus(res ? res.message : 'No response from the extension.', true);
        if (res && (res.code === 'NO_KEY' || res.code === 'AUTH')) $('notice-nokey').hidden = false;
        return;
      }
      setStatus('');
      var model = res.model;
      if (model.items.length) result.appendChild(K.renderHighlighted(document, text, model.items));
      result.appendChild(K.renderReport(document, model));

      if (pageActive && prefilled && text === prefilled && model.items.length) {
        try { await chrome.tabs.sendMessage(tabId, { type: 'KBIS_HIGHLIGHT', items: model.items }); } catch (e) { /* tab changed */ }
      }
    } catch (e) {
      setStatus('Something went wrong. Please try again.', true);
    } finally {
      $('check').disabled = false;
    }
  }

  $('check').addEventListener('click', runCheck);
  $('clear').addEventListener('click', function () {
    $('ingredients').value = '';
    $('result').textContent = '';
    prefilled = '';
    setStatus('');
  });

  init();
})();
