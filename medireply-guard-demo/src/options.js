/* MediReply Guard — 설정 화면 */
(function () {
  'use strict';
  var G = window.MRG;
  var $ = function (id) { return document.getElementById(id); };
  var FIELDS = ['openaiKey', 'openaiModel', 'anthropicKey', 'anthropicModel', 'clinicType', 'defaultTone', 'clinicName', 'openingTemplate', 'closingTemplate'];

  function status(el, msg, kind) { el.textContent = msg || ''; el.className = 'status' + (kind ? ' ' + kind : ''); }

  function readForm() {
    var s = {};
    FIELDS.forEach(function (k) { s[k] = $(k).value; });
    var p = document.querySelector('input[name="provider"]:checked');
    s.provider = p ? p.value : 'template';
    return s;
  }

  function fillForm(s) {
    FIELDS.forEach(function (k) { $(k).value = s[k] || ''; });
    var r = document.querySelector('input[name="provider"][value="' + s.provider + '"]');
    if (r) r.checked = true;
  }

  document.querySelectorAll('.eye').forEach(function (b) {
    b.addEventListener('click', function () {
      var i = $(b.getAttribute('data-for'));
      i.type = i.type === 'password' ? 'text' : 'password';
    });
  });

  $('btn-save').addEventListener('click', function () {
    var raw = readForm();
    var wanted = raw.provider;
    G.saveSettings(raw).then(function (saved) {
      fillForm(saved);
      if (wanted !== 'template' && saved.provider === 'template') status($('save-status'), '선택한 제공자의 API 키가 비어 있어 “스마트 템플릿”으로 저장했습니다.', 'err');
      else status($('save-status'), '저장했습니다.', 'ok');
    }).catch(function () { status($('save-status'), '저장하지 못했습니다.', 'err'); });
  });

  $('btn-clear').addEventListener('click', function () {
    G.clearKeys().then(function (s) {
      fillForm(s);
      status($('test-status'), 'API 키를 모두 삭제했습니다.', 'ok');
    });
  });

  $('btn-test').addEventListener('click', function () {
    var raw = G.normalizeSettings(readForm());
    if (raw.provider === 'template') { status($('test-status'), '스마트 템플릿은 연결 테스트가 필요하지 않습니다.', 'ok'); return; }
    status($('test-status'), '연결 중…');
    G.callLLM(raw, { review: '친절하게 설명해 주셔서 감사합니다.', rating: 5, tone: 'formal', placeLabel: '병원', signature: '' })
      .then(function () { status($('test-status'), '연결에 성공했습니다.', 'ok'); })
      .catch(function (e) { status($('test-status'), e && e.message ? e.message : '연결에 실패했습니다.', 'err'); });
  });

  function renderPreview() {
    var v = { clinicName: $('clinicName').value, nickname: '토끼맘', clinicType: $('clinicType').value };
    var op = G.renderFrame($('openingTemplate').value, v);
    var cl = G.renderFrame($('closingTemplate').value, v);
    $('frame-preview').textContent = [op, '(… 리뷰에 맞춰 생성되는 중간 본문 2~3문장 …)', cl].filter(Boolean).join('\n\n');
    var rep = G.analyze(op + '\n' + cl, { nicknames: ['토끼맘'], allowNicknames: true });
    $('frame-warn').className = 'status' + (rep.clean ? ' ok' : ' err');
    $('frame-warn').textContent = rep.clean ? '✔ 오프닝/클로징에서 금지 표현이 발견되지 않았습니다.'
      : '⚠ ' + rep.findings.map(function (f) { return '“' + f.match.trim() + '”(' + f.label + ')'; }).join(', ') + ' — 의료법·개인정보 점검에 걸립니다. 문구를 고쳐 주세요.';
    $('name-warn').textContent = $('clinicName').value.trim() ? '' : '병원명이 비어 있으면 답글에 “저희 ' + (G.CLINIC_TYPES[$('clinicType').value] || G.CLINIC_TYPES.clinic).place + '”처럼 표시됩니다. 병원명을 입력해 주세요.';
  }
  ['clinicName', 'openingTemplate', 'closingTemplate', 'clinicType'].forEach(function (k) {
    $(k).addEventListener('input', renderPreview); $(k).addEventListener('change', renderPreview);
  });
  $('btn-reset-frame').addEventListener('click', function () {
    $('openingTemplate').value = G.DEFAULTS.openingTemplate;
    $('closingTemplate').value = G.DEFAULTS.closingTemplate;
    renderPreview();
  });

  G.loadSettings().then(function (s) { fillForm(s); renderPreview(); });
})();
