/* MediReply Guard — 패널 UI (툴바 팝업 + 스마트플레이스 페이지 내 iframe 공용) */
(function () {
  'use strict';
  var G = window.MRG;
  var $ = function (id) { return document.getElementById(id); };

  var EMBED = /[?&]embed=1/.test(location.search);
  if (EMBED) document.body.classList.add('embed');

  var els = {
    review: $('review'), rating: $('rating'), nick: $('nick'),
    reply: $('reply'), guardSummary: $('guard-summary'), findings: $('findings'), changes: $('changes'),
    btnFix: $('btn-fix'), btnCopy: $('btn-copy'), btnInsert: $('btn-insert'),
    btnGen: $('btn-generate'), btnRegen: $('btn-regenerate'), btnCapture: $('btn-capture'), btnSettings: $('btn-settings'),
    overrideWrap: $('override-wrap'), override: $('override'),
    captureHint: $('capture-hint'), genStatus: $('gen-status'), actionStatus: $('action-status'),
    nickHint: $('nick-hint'), toneSuggest: $('tone-suggest'), engine: $('engine-badge'), charCount: $('char-count')
  };

  var state = { settings: G.normalizeSettings(), variant: 0, toneTouched: false, lastBlockSig: '', busy: false };

  /* ───────── 공통 유틸 ───────── */
  function setHint(el, msg, kind) {
    el.textContent = msg || '';
    el.className = 'hint' + (el.id === 'tone-suggest' ? ' inline' : '') + (kind ? ' ' + kind : '');
  }
  function nicknames() {
    var v = els.nick.value.trim();
    return v ? [v] : [];
  }
  function currentTone() {
    var r = document.querySelector('input[name="tone"]:checked');
    return r ? r.value : 'formal';
  }
  function setTone(t) {
    var r = document.querySelector('input[name="tone"][value="' + t + '"]');
    if (r) r.checked = true;
  }
  // 오프닝에 넣는 닉네임(아이디)은 사용자가 지정한 것이므로 허용 (실명·전화번호 등은 계속 차단)
  function guardCtx() { return { nicknames: nicknames(), allowNicknames: true }; }
  function guardOpts() { return { nicknames: nicknames(), allowNicknames: true, override: els.override.checked }; }
  function refreshNickHint() {
    var n = els.nick.value.trim();
    if (n && G.looksLikeRealName(n)) setHint(els.nickHint, '실명처럼 보입니다. 실명은 개인정보이므로 아이디(닉네임)인지 확인해 주세요. 확실하지 않으면 비워 두면 “고객님”으로 표시됩니다.', 'error');
    else setHint(els.nickHint, n ? '' : '비워 두면 오프닝에 “고객님”으로 표시됩니다.');
  }

  /* ───────── 엔진 배지 ───────── */
  function renderEngine() {
    var s = state.settings;
    var txt = '스마트 템플릿';
    if (s.provider === 'openai') txt = 'OpenAI · ' + s.openaiModel;
    if (s.provider === 'anthropic') txt = 'Claude · ' + s.anthropicModel;
    els.engine.textContent = txt;
  }

  /* ───────── 톤 추천 ───────── */
  function refreshToneSuggestion() {
    var suggested = G.suggestTone(els.review.value, els.rating.value, state.settings.defaultTone);
    document.querySelectorAll('.tone').forEach(function (l) {
      var v = l.querySelector('input').value;
      l.classList.toggle('suggested', v === suggested && (els.review.value.trim() || els.rating.value));
    });
    if (!els.review.value.trim() && !els.rating.value) { setHint(els.toneSuggest, ''); return; }
    var name = G.TONES[suggested].short;
    setHint(els.toneSuggest, suggested === 'complaint' ? '불만 신호 감지 → “' + name + '” 추천' : '“' + name + '” 추천');
    if (!state.toneTouched) setTone(suggested);
  }

  /* ───────── 가드레일 렌더 ───────── */
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function renderGuard() {
    var text = els.reply.value;
    els.charCount.textContent = text.length + '자';
    els.findings.textContent = '';

    if (!text.trim()) {
      els.guardSummary.className = 'guard-summary idle';
      els.guardSummary.textContent = '답글을 입력하면 점검 결과가 표시됩니다.';
      els.overrideWrap.hidden = true;
      els.override.checked = false;
      els.btnFix.disabled = true; els.btnCopy.disabled = true; els.btnInsert.disabled = true;
      return;
    }

    var report = G.analyze(text, guardCtx());
    var sigNow = report.findings.filter(function (f) { return f.severity === 'block'; })
      .map(function (f) { return f.ruleId + ':' + f.match; }).join('|');
    if (sigNow !== state.lastBlockSig) { els.override.checked = false; state.lastBlockSig = sigNow; }

    if (report.clean) {
      els.guardSummary.className = 'guard-summary ok';
      els.guardSummary.textContent = '✔ 점검 통과 — 의료법·개인정보 금지 표현이 발견되지 않았습니다.';
    } else if (report.blockCount > 0) {
      els.guardSummary.className = 'guard-summary block';
      els.guardSummary.textContent = '⛔ 차단 ' + report.blockCount + '건' + (report.warnCount ? ' · 주의 ' + report.warnCount + '건' : '') + ' — 수정 전에는 복사/삽입이 막혀 있습니다.';
    } else {
      els.guardSummary.className = 'guard-summary warn';
      els.guardSummary.textContent = '⚠ 주의 ' + report.warnCount + '건 — 표현을 한 번 더 확인해 주세요.';
    }

    report.findings.forEach(function (f) {
      var li = el('li', 'finding ' + f.severity);
      var head = el('div');
      head.appendChild(el('span', 'tag', f.severity === 'block' ? '차단' : '주의'));
      head.appendChild(el('code', null, f.match.trim()));
      head.appendChild(el('span', 'cat', f.category + ' · ' + f.label));
      li.appendChild(head);
      li.appendChild(el('p', 'msg', f.message));
      if (f.suggestion) li.appendChild(el('p', 'sug', '→ ' + f.suggestion));
      li.addEventListener('click', function () {
        els.reply.focus();
        els.reply.setSelectionRange(f.start, f.end);
      });
      els.findings.appendChild(li);
    });

    var fixable = report.findings.some(function (f) { return f.fixable; });
    els.btnFix.disabled = !fixable;
    els.overrideWrap.hidden = report.blockCount === 0;
    var allowed = report.ok || els.override.checked;
    els.btnCopy.disabled = !allowed;
    els.btnInsert.disabled = !allowed;
  }

  function showChanges(changes, title) {
    els.changes.textContent = '';
    if (!changes || !changes.length) { els.changes.hidden = true; return; }
    els.changes.hidden = false;
    els.changes.appendChild(el('b', null, title || ('자동 수정 ' + changes.length + '건')));
    changes.slice(0, 8).forEach(function (c) {
      var d = el('div');
      d.appendChild(el('s', null, c.before.length > 60 ? c.before.slice(0, 60) + '…' : c.before));
      d.appendChild(document.createTextNode('  →  ' + (c.after ? (c.after.length > 60 ? c.after.slice(0, 60) + '…' : c.after) : '(삭제)')));
      els.changes.appendChild(d);
    });
  }

  /* ───────── 생성 ───────── */
  function applyReply(text, changes, title) {
    els.reply.value = text;
    state.lastBlockSig = '';
    showChanges(changes, title);
    renderGuard();
  }

  function generate(isRegen) {
    if (state.busy) return;
    var review = els.review.value.trim();
    if (!review) { setHint(els.genStatus, '리뷰 내용을 먼저 입력해 주세요.', 'error'); els.review.focus(); return; }
    if (isRegen) state.variant++; else state.variant = 0;
    setHint(els.actionStatus, '');

    var s = state.settings;
    var tone = currentTone();
    var rating = els.rating.value;
    var useAI = (s.provider === 'openai' || s.provider === 'anthropic') && G.hasKey(s);

    function finish(middle, note, okKind, changesTitle) {
      // 중간 본문만 필터(닉네임이 섞여 있으면 "고객님"으로) → 고정 오프닝/클로징과 합침
      var fm = G.fix(middle, { nicknames: nicknames() });
      var v = { clinicName: s.clinicName, nickname: els.nick.value.trim(), clinicType: s.clinicType };
      var reply = G.assembleReply({
        opening: G.renderFrame(s.openingTemplate, v),
        middle: fm.text,
        closing: G.renderFrame(s.closingTemplate, v)
      });
      applyReply(reply, fm.changes, changesTitle(fm.changes.length));
      var msg = note;
      var kind = okKind;
      if (!s.clinicName) { msg += ' ⚠ 병원명이 비어 있어 “저희 ' + (G.CLINIC_TYPES[s.clinicType] || G.CLINIC_TYPES.clinic).place + '”로 표시했습니다. 설정에서 병원명을 입력하세요.'; kind = 'error'; }
      setHint(els.genStatus, msg, kind);
      els.btnRegen.disabled = false;
    }

    function fromTemplate(note) {
      var m = G.generateMiddle({ review: review, rating: rating, tone: tone, variant: state.variant });
      finish(m.text, note || '스마트 템플릿으로 작성했습니다. (인터넷·API 키 불필요)', 'good', function (n) { return '중간 본문 자동 정리 ' + n + '건'; });
    }

    if (!useAI) { fromTemplate(); return; }

    state.busy = true;
    els.btnGen.disabled = true; els.btnRegen.disabled = true;
    setHint(els.genStatus, 'AI가 중간 본문을 쓰는 중… (리뷰의 개인정보는 마스킹되어 전송됩니다)');
    var masked = G.sanitizeForLLM(review, { nicknames: nicknames() });
    G.callLLM(s, {
      review: masked, rating: rating, tone: tone,
      placeLabel: (G.CLINIC_TYPES[s.clinicType] || G.CLINIC_TYPES.clinic).place
    }).then(function (text) {
      finish(text, 'AI가 중간 본문을 쓰고 가드레일을 통과시켰습니다.', 'good', function (n) { return 'AI 본문에서 금지 표현 ' + n + '건을 자동 수정했습니다'; });
    }).catch(function (e) {
      fromTemplate('AI 호출 실패(' + (e && e.message ? e.message : '알 수 없는 오류') + ') → 스마트 템플릿으로 대체했습니다.');
      els.genStatus.className = 'hint error';
    }).then(function () {
      state.busy = false; els.btnGen.disabled = false;
    });
  }

  /* ───────── 페이지 브리지 (embed: postMessage / popup: tabs.sendMessage) ───────── */
  var pending = {};
  var reqId = 0;
  var parentOrigin = (location.ancestorOrigins && location.ancestorOrigins[0]) || '*';

  function askParent(type, payload, timeout) {
    return new Promise(function (resolve) {
      var id = ++reqId;
      pending[id] = resolve;
      window.parent.postMessage({ source: 'MRG', type: type, id: id, payload: payload }, parentOrigin);
      setTimeout(function () { if (pending[id]) { delete pending[id]; resolve(null); } }, timeout || 2500);
    });
  }
  function askTab(type, payload) {
    return new Promise(function (resolve) {
      if (!chrome.tabs) return resolve(null);
      chrome.tabs.query({ active: true, currentWindow: true }, function (tabs) {
        var tab = tabs && tabs[0];
        if (!tab || tab.id == null) return resolve(null);
        try {
          chrome.tabs.sendMessage(tab.id, { source: 'MRG', type: type, payload: payload }, function (res) {
            if (chrome.runtime.lastError) return resolve(null);
            resolve(res || null);
          });
        } catch (e) { resolve(null); }
      });
    });
  }
  function bridge(type, payload) { return EMBED ? askParent(type, payload) : askTab(type, payload); }

  window.addEventListener('message', function (ev) {
    if (!EMBED || ev.source !== window.parent) return;
    var d = ev.data;
    if (!d || d.source !== 'MRG') return;
    if (d.type === 'REPLY' && pending[d.id]) { pending[d.id](d.payload); delete pending[d.id]; }
    if (d.type === 'INIT') applyCapture(d.payload, true);
    if (d.type === 'FILL_REVIEW') applyCard(d.payload);
  });

  /**
   * 페이지에서 리뷰 카드의 "🛡 AI 답글"을 눌렀을 때 — 그 카드의 리뷰·별점·닉네임을 1번 칸에 채운다.
   * 이미 채워져 있던 값도 새 카드 기준으로 덮어쓴다(다른 리뷰가 섞이는 사고 방지).
   */
  function sanitizeCapturedNick(nick) {
    var n = String(nick || '').replace(/\s+/g, ' ').trim();
    if (!n) return '';
    var cn = String((state.settings && state.settings.clinicName) || '').replace(/\s+/g, ' ').trim();
    if (cn && (n === cn || cn.indexOf(n) !== -1 || n.indexOf(cn) !== -1)) return '';
    if (/(?:의원|병원|클리닉|피부과|성형외과|한의원|치과|지점|본점)$/.test(n) && !/\*{2,}/.test(n)) return '';
    return n;
  }

  function applyCard(res) {
    if (!res) return;
    if (res.review) els.review.value = String(res.review);
    var safeNick = sanitizeCapturedNick(res.nickname);
    els.nick.value = safeNick;
    els.rating.value = res.rating ? String(res.rating) : '';
    refreshNickHint();

    if (res.review) {
      var bits = ['이 리뷰 카드의 내용을 가져왔습니다.' + (res.rating ? ' 별점 ' + res.rating + '점.' : '')];
      bits.push(safeNick ? '닉네임 ' + safeNick + ' — 맞는지 확인해 주세요.' : '닉네임은 자동 인식하지 못했습니다(비워 두면 “고객님”).');
      setHint(els.captureHint, bits.join(' '), 'good');
    } else {
      setHint(els.captureHint, '이 카드에서 리뷰 본문을 읽지 못했습니다. 리뷰 글을 드래그해 선택한 뒤 “페이지에서 가져오기”를 누르거나, 직접 붙여넣어 주세요.', 'error');
    }

    // 새 리뷰이므로 이전 답글·수정 표시는 지운다(다른 리뷰에 대한 답글이 남아 잘못 삽입되는 것을 막는다).
    state.toneTouched = false;
    state.lastBlockSig = '';
    els.reply.value = '';
    els.override.checked = false;
    els.changes.textContent = '';
    els.changes.hidden = true;
    els.btnRegen.disabled = true;
    setHint(els.actionStatus, '');
    refreshToneSuggestion();
    renderGuard();
  }

  function applyCapture(res, silent) {
    if (!res || !res.review) {
      if (!silent) setHint(els.captureHint, '리뷰를 자동으로 인식하지 못했습니다. 리뷰 글을 드래그해 선택한 뒤 다시 누르거나, 직접 붙여넣어 주세요.', 'error');
      else if (!els.review.value) setHint(els.captureHint, '리뷰를 붙여넣거나 페이지에서 글을 선택한 뒤 “페이지에서 가져오기”를 누르세요.');
      return;
    }
    els.review.value = res.review;
    var safeNick = sanitizeCapturedNick(res.nickname);
    if (safeNick) { els.nick.value = safeNick; refreshNickHint(); }
    if (res.rating && !els.rating.value) els.rating.value = String(res.rating);
    var how = res.how === 'selection' ? '선택한 텍스트를 가져왔습니다.'
      : res.how === 'card' ? '이 리뷰 카드에서 본문을 가져왔습니다.'
      : '답글 입력창 근처에서 리뷰를 인식했습니다.';
    setHint(els.captureHint,
      how + (safeNick ? ' 닉네임: ' + safeNick + '.' : ' 닉네임은 자동 인식하지 못했습니다.') + ' 내용이 맞는지 확인해 주세요.',
      'good');
    refreshToneSuggestion();
  }

  function capture(silent) {
    return bridge('CAPTURE').then(function (res) {
      if (res === null && !silent) {
        setHint(els.captureHint, '스마트플레이스 페이지와 연결되지 않았습니다. 리뷰를 직접 붙여넣어 주세요.', 'error');
        return;
      }
      applyCapture(res, silent);
    });
  }

  /* ───────── 복사 / 삽입 ───────── */
  function finalGate() {
    var g = G.gate(els.reply.value, guardOpts());
    if (!g.allowed) {
      setHint(els.actionStatus, g.report.ok ? '내용이 비어 있습니다.' : '차단 항목이 남아 있어 진행할 수 없습니다. “자동 수정”을 누르거나 직접 고쳐 주세요.', 'error');
    }
    return g.allowed;
  }

  function doCopy() {
    if (!finalGate()) return;
    var text = els.reply.value;
    var done = function () { setHint(els.actionStatus, '복사했습니다. 스마트플레이스 답글 입력창에 붙여넣어 주세요.', 'good'); };
    var fallback = function () {
      els.reply.focus(); els.reply.select();
      try { document.execCommand('copy') ? done() : setHint(els.actionStatus, '복사하지 못했습니다. 텍스트를 직접 선택해 복사해 주세요.', 'error'); }
      catch (e) { setHint(els.actionStatus, '복사하지 못했습니다. 텍스트를 직접 선택해 복사해 주세요.', 'error'); }
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback);
    else fallback();
  }

  function doInsert() {
    if (!finalGate()) return;
    bridge('INSERT', { text: els.reply.value }).then(function (res) {
      if (res && res.ok) setHint(els.actionStatus, '답글 입력창에 채웠습니다. 내용을 확인한 뒤 ‘등록’은 직접 눌러 주세요.', 'good');
      else setHint(els.actionStatus, (res && res.reason) || '삽입할 입력창을 찾지 못했습니다. 답글 입력창을 한 번 클릭한 뒤 다시 시도하거나, “복사”를 사용하세요.', 'error');
    });
  }

  function doFix() {
    var fx = G.fix(els.reply.value, guardCtx());
    applyReply(fx.text, fx.changes, '자동 수정 ' + fx.changes.length + '건');
    setHint(els.actionStatus, fx.report.clean ? '자동 수정으로 모든 항목이 해결되었습니다.' : '남은 항목은 직접 확인해 주세요.', fx.report.clean ? 'good' : '');
  }

  /* ───────── 이벤트 연결 ───────── */
  els.btnGen.addEventListener('click', function () { generate(false); });
  els.btnRegen.addEventListener('click', function () { generate(true); });
  els.btnCapture.addEventListener('click', function () { capture(false); });
  els.btnSettings.addEventListener('click', function () { chrome.runtime.openOptionsPage(); });
  els.btnFix.addEventListener('click', doFix);
  els.btnCopy.addEventListener('click', doCopy);
  els.btnInsert.addEventListener('click', doInsert);
  els.override.addEventListener('change', renderGuard);

  var t1 = null;
  els.reply.addEventListener('input', function () { clearTimeout(t1); t1 = setTimeout(function () { els.changes.hidden = true; renderGuard(); }, 120); });
  els.nick.addEventListener('input', function () { refreshNickHint(); renderGuard(); });
  els.review.addEventListener('input', refreshToneSuggestion);
  els.rating.addEventListener('change', refreshToneSuggestion);
  document.querySelectorAll('input[name="tone"]').forEach(function (r) {
    r.addEventListener('change', function () { state.toneTouched = true; });
  });

  /* ───────── 초기화 ───────── */
  G.loadSettings().then(function (s) {
    state.settings = s;
    setTone(s.defaultTone);
    renderEngine();
    renderGuard();
    refreshNickHint();
    if (EMBED) window.parent.postMessage({ source: 'MRG', type: 'READY' }, parentOrigin);
    else capture(true);
  });

  if (chrome.storage && chrome.storage.onChanged) {
    chrome.storage.onChanged.addListener(function (changes, area) {
      if (area === 'local' && changes[G.STORAGE_KEY]) {
        state.settings = G.normalizeSettings(changes[G.STORAGE_KEY].newValue);
        renderEngine();
      }
    });
  }
})();
