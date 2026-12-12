/*
 * MediReply Guard — 설정 저장/정규화
 * API 키는 chrome.storage.local(이 브라우저 안)에만 저장하며 동기화(sync)하지 않습니다.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else { root.MRG = root.MRG || {}; Object.assign(root.MRG, factory()); }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var STORAGE_KEY = 'mrg_settings_v1';
  var DEFAULTS = {
    provider: 'template',      // 'template' | 'openai' | 'anthropic'
    openaiKey: '',
    anthropicKey: '',
    openaiModel: 'gpt-4o-mini',
    anthropicModel: 'claude-haiku-5-5',
    clinicType: 'skin',
    clinicName: '',
    openingTemplate: '안녕하세요, {병원명}입니다.\n{리뷰어_닉네임}님, 소중한 후기 남겨주셔서 진심으로 감사합니다.',
    closingTemplate: '앞으로도 만족스러운 진료와 세심한 케어로 보답하겠습니다. 감사합니다.',
    defaultTone: 'formal'
  };
  var PROVIDERS = ['template', 'openai', 'anthropic'];
  var TONES = ['formal', 'friendly', 'complaint'];
  var TYPES = ['skin', 'plastic', 'dental', 'oriental', 'clinic', 'other'];

  function normalize(raw) {
    var s = Object.assign({}, DEFAULTS, raw || {});
    if (PROVIDERS.indexOf(s.provider) < 0) s.provider = 'template';
    if (TONES.indexOf(s.defaultTone) < 0) s.defaultTone = 'formal';
    if (TYPES.indexOf(s.clinicType) < 0) s.clinicType = 'skin';
    ['openaiKey', 'anthropicKey', 'openaiModel', 'anthropicModel', 'clinicName', 'openingTemplate', 'closingTemplate'].forEach(function (k) {
      s[k] = String(s[k] == null ? '' : s[k]).trim();
    });
    // 오프닝/클로징은 비워 두는 것도 허용(빈 값 = 사용 안 함). 값이 아예 없을 때만 기본값.
    if (!raw || raw.openingTemplate == null) s.openingTemplate = DEFAULTS.openingTemplate;
    if (!raw || raw.closingTemplate == null) s.closingTemplate = DEFAULTS.closingTemplate;
    if (!s.openaiModel) s.openaiModel = DEFAULTS.openaiModel;
    if (!s.anthropicModel) s.anthropicModel = DEFAULTS.anthropicModel;
    // 키가 없는데 AI 제공자가 선택돼 있으면 템플릿으로 안전하게 되돌린다.
    if (s.provider === 'openai' && !s.openaiKey) s.provider = 'template';
    if (s.provider === 'anthropic' && !s.anthropicKey) s.provider = 'template';
    return s;
  }

  function load() {
    return new Promise(function (resolve) {
      if (typeof chrome === 'undefined' || !chrome.storage) return resolve(normalize());
      chrome.storage.local.get(STORAGE_KEY, function (r) { resolve(normalize(r && r[STORAGE_KEY])); });
    });
  }

  function save(settings) {
    return new Promise(function (resolve, reject) {
      if (typeof chrome === 'undefined' || !chrome.storage) return reject(new Error('storage unavailable'));
      var o = {};
      o[STORAGE_KEY] = normalize(settings);
      chrome.storage.local.set(o, function () {
        if (chrome.runtime && chrome.runtime.lastError) reject(new Error(chrome.runtime.lastError.message));
        else resolve(o[STORAGE_KEY]);
      });
    });
  }

  function clearKeys() {
    return load().then(function (s) { s.openaiKey = ''; s.anthropicKey = ''; s.provider = 'template'; return save(s); });
  }

  return { STORAGE_KEY: STORAGE_KEY, DEFAULTS: DEFAULTS, normalizeSettings: normalize, loadSettings: load, saveSettings: save, clearKeys: clearKeys };
});
