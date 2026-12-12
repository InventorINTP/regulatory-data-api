/*
 * MediReply Guard — 스마트플레이스 콘텐츠 스크립트
 * - 리뷰 카드마다 인라인 "🛡 AI 답글" 버튼 주입 → 클릭하면 그 리뷰만 골라 패널에 채움
 * - 우하단 "답글 도우미" 버튼 → 페이지 안에 패널(iframe) 열기 (기존 방식 유지)
 * - 리뷰 텍스트 인식(드래그 선택 우선 → 클릭한 리뷰 카드 → 답글 입력창 주변 추정)
 * - 사용자가 누를 때만 답글 입력창에 텍스트를 채움 (자동 등록/전송 없음)
 */
(function () {
  'use strict';
  if (window.top !== window || window.__MRG_LOADED__) return;
  window.__MRG_LOADED__ = true;

  var X = window.MRG;
  var PANEL_URL = chrome.runtime.getURL('popup.html?embed=1');
  var PANEL_ORIGIN = new URL(PANEL_URL).origin;

  var BTN_ATTR = 'data-mrg-ai-btn';
  var BTN_LABEL = '🛡 AI 답글';

  var lastEditable = null;
  var lastCard = null;          // 사용자가 "🛡 AI 답글"을 누른 리뷰 카드
  var pendingPreset = null;     // 패널(iframe)이 준비되기 전에 보관해 둔 카드 데이터
  var host = null, shadow = null, frame = null, fab = null, panelWrap = null;
  var frameReady = false;
  var injectTimer = null;

  /* ───────── 입력창 추적 ───────── */
  document.addEventListener('focusin', function (e) {
    var t = e.target;
    if (host && host.contains(t)) return;
    // 검색·주소 입력창 등은 답글 입력창 후보에서 뺀다(답글이 엉뚱한 곳에 붙여넣어지는 사고 방지)
    if (X.isReplyBoxCandidate(t)) {
      lastEditable = t;
      // 포커스한 입력창이 속한 리뷰 카드도 함께 기억 (툴바 팝업의 "가져오기"가 정확해진다)
      var c = X.findReviewCard(t);
      if (c && t.tagName === 'TEXTAREA') lastCard = c;
    }
  }, true);

  /* 사용자가 마지막으로 만진 답글성 입력창, 없으면 페이지에서 추정 */
  function pickReplyBox() {
    if (lastEditable && document.contains(lastEditable) && X.isReplyBoxCandidate(lastEditable)) return lastEditable;
    return X.findReplyBox(document);
  }

  /*
   * 답글을 채울 입력창.
   * - 인라인 버튼으로 리뷰 카드를 골라 두었으면 **그 카드 안에서만** 찾는다.
   *   (다른 카드의 입력창에 답글이 들어가는 사고 방지 — 없으면 실패로 알린다)
   */
  function targetReplyBox() {
    if (lastCard && document.contains(lastCard)) {
      var b = X.findReplyBoxIn(lastCard);
      if (b) return b;
      if (lastEditable && lastCard.contains(lastEditable) && X.isReplyBoxCandidate(lastEditable)) return lastEditable;
      return null;
    }
    return pickReplyBox();
  }

  /* ───────── 리뷰 인식 ───────── */
  function captureReview() {
    var sel = String(window.getSelection ? window.getSelection().toString() : '').trim();
    if (sel.length >= 5) {
      var cleaned = X.cleanReviewText(sel);
      var nk = '';
      try { // 선택 영역이 속한 리뷰 덩어리에서 닉네임 시도
        var an = window.getSelection().anchorNode; var el = an && (an.nodeType === 1 ? an : an.parentElement);
        for (var d = 0; el && d < 8; d++, el = el.parentElement) { var n = X.findNickname(el, cleaned, el.innerText.split('\n')); if (n) { nk = n; break; } }
      } catch (e) {}
      return { review: cleaned, rating: X.parseRating(sel), nickname: nk, how: 'selection' };
    }
    // 인라인 버튼으로 고른 카드가 있으면 그 카드를 우선 (여러 리뷰가 섞이는 문제 방지)
    if (lastCard && document.contains(lastCard)) {
      var c = X.extractFromCard(lastCard, X.findReplyBoxIn(lastCard));
      if (c && c.review) return { review: c.review, rating: c.rating, nickname: c.nickname || '', how: 'card' };
    }
    var box = pickReplyBox();
    var r = box ? X.extractFromReplyBox(box) : null;
    if (r) return { review: r.review, rating: r.rating, nickname: r.nickname || '', how: 'auto' };
    return { review: '', rating: null, nickname: '', how: 'none' };
  }

  /* ───────── 입력창에 채우기 ───────── */
  function setNativeValue(el, value) {
    var proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    var desc = Object.getOwnPropertyDescriptor(proto, 'value');
    if (desc && desc.set) desc.set.call(el, value); else el.value = value;
  }

  function insertText(text) {
    var target = targetReplyBox();
    if (!target) return { ok: false, reason: '이 리뷰의 답글 입력창을 찾지 못했습니다. 카드의 “답글”을 눌러 입력창을 열거나 “복사”로 붙여넣어 주세요.' };
    try {
      target.focus();
      if (target.tagName === 'TEXTAREA' || target.tagName === 'INPUT') {
        setNativeValue(target, text);
        target.dispatchEvent(new Event('input', { bubbles: true }));
        target.dispatchEvent(new Event('change', { bubbles: true }));
      } else {
        var sel = window.getSelection();
        var range = document.createRange();
        range.selectNodeContents(target);
        sel.removeAllRanges(); sel.addRange(range);
        if (!document.execCommand('insertText', false, text)) {
          target.textContent = text;
          target.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
        }
      }
      lastEditable = target;
      return { ok: true };
    } catch (e) {
      return { ok: false, reason: '입력창에 채우지 못했습니다. “복사” 후 직접 붙여넣어 주세요.' };
    }
  }

  /* ───────── 툴바 팝업과의 통신 ───────── */
  chrome.runtime.onMessage.addListener(function (msg, _sender, sendResponse) {
    if (!msg || msg.source !== 'MRG') return;
    if (msg.type === 'CAPTURE') sendResponse(captureReview());
    else if (msg.type === 'INSERT') sendResponse(insertText(String(msg.payload && msg.payload.text || '')));
  });

  /* ───────── 리뷰 카드별 인라인 "🛡 AI 답글" 버튼 ───────── */
  var REPLY_ACTION_TEXT = /^(답글|답글\s*쓰기|답글\s*달기|답글\s*작성|리뷰\s*답글|사장님\s*답글|답변|답변\s*작성|수정|삭제)$/;

  function hasInlineButton(card) {
    return !!(card && card.querySelector && card.querySelector('[' + BTN_ATTR + ']'));
  }

  /* 리뷰 카드처럼 생겼는지 — 검색창·채팅 입력칸 같은 곳에 버튼이 붙는 것을 막는다. */
  function looksLikeReviewCard(card) {
    if (!card || !card.querySelector) return false;
    var t = card.textContent || (card.innerText || '');
    if (/방문일|작성일|영수증|리뷰\s*\d+/.test(t)) return true;
    if (card.querySelector('[class*="review" i]')) return true;
    if (card.querySelector('[class*="star" i], [class*="rating" i], [class*="score" i], [aria-label*="별점"]')) return true;
    var box = card.querySelector('textarea, [contenteditable="true"]');
    return !!(box && X.looksLikeReplyBox(box));
  }

  function makeInlineButton() {
    var b = document.createElement('button');
    b.type = 'button';
    b.setAttribute(BTN_ATTR, '1');
    b.textContent = BTN_LABEL;
    b.title = '이 리뷰로 AI 답글 쓰기 — 패널 1번 칸에 이 리뷰를 채웁니다';
    b.setAttribute('aria-label', '이 리뷰로 AI 답글 쓰기');
    b.style.cssText = [
      'all:unset',
      'display:inline-flex',
      'align-items:center',
      'gap:4px',
      'box-sizing:border-box',
      'margin:4px 0 4px 6px',
      'padding:4px 9px',
      'border:1px solid #0e7c86',
      'border-radius:999px',
      'background:#e8f6f7',
      'color:#0a5f67',
      'font:600 12px/1.35 "Pretendard","Malgun Gothic",system-ui,sans-serif',
      'cursor:pointer',
      'vertical-align:middle',
      'white-space:nowrap'
    ].join(';');
    b.addEventListener('mouseenter', function () { b.style.background = '#d2eef0'; });
    b.addEventListener('mouseleave', function () { b.style.background = '#e8f6f7'; });
    b.addEventListener('click', onInlineClick, true);
    return b;
  }

  /* 입력창 주변의 '등록/취소' 버튼 줄을 찾는다(없으면 입력창 다음에 붙인다). */
  function buttonRowOf(box, card) {
    var node = box.parentElement;
    for (var d = 0; node && node !== card && d < 6; d++, node = node.parentElement) {
      if (node.querySelector && node.querySelector('button')) return node;
    }
    return null;
  }

  function placeButton(card, anchor, box) {
    var btn = makeInlineButton();
    if (card && card.setAttribute) card.setAttribute('data-mrg-card', '1');   // 다음 훑기에서 빠르게 건너뛰기 위한 표식
    if (box) {
      var row = buttonRowOf(box, card);
      if (row && row.parentElement) { row.parentElement.insertBefore(btn, row.nextSibling); return btn; }
      if (box.parentElement) { box.insertAdjacentElement('afterend', btn); return btn; }
    }
    if (anchor && anchor.parentElement) { anchor.insertAdjacentElement('afterend', btn); return btn; }
    card.appendChild(btn);
    return btn;
  }

  function injectInlineButtons() {
    if (!document.body) return;
    var i;

    // 1) 열려 있는 답글 입력창이 있는 카드 → 입력창 옆(또는 등록/취소 줄)에 버튼
    var boxes = document.querySelectorAll('textarea, [contenteditable="true"]');
    for (i = 0; i < boxes.length; i++) {
      var b = boxes[i];
      if (b.closest && b.closest('[' + BTN_ATTR + ']')) continue;
      if (b.closest && b.closest('[data-mrg-card]') && hasInlineButton(b.closest('[data-mrg-card]'))) continue;
      if (!X.isReplyBoxCandidate(b)) continue;
      var card1 = X.findReviewCard(b);
      if (!card1 || !looksLikeReviewCard(card1) || hasInlineButton(card1)) continue;
      if (!X.extractFromCard(card1, b)) continue;   // 리뷰가 아니면(검색창 등) 붙이지 않는다
      placeButton(card1, null, b);
    }

    // 2) 답글/수정/삭제 버튼이 있는 카드 → 그 버튼 바로 옆에
    var acts = document.querySelectorAll('button, a, [role="button"]');
    for (i = 0; i < acts.length; i++) {
      var a = acts[i];
      if (a.hasAttribute(BTN_ATTR) || (a.closest && a.closest('[' + BTN_ATTR + ']'))) continue;
      var label = (a.textContent || '').replace(/\s+/g, ' ').trim();
      if (label.length > 12 || !REPLY_ACTION_TEXT.test(label)) continue;
      var marked = a.closest && a.closest('[data-mrg-card]');
      if (marked && hasInlineButton(marked)) continue;
      var card2 = X.findReviewCard(a);
      if (!card2 || !looksLikeReviewCard(card2) || hasInlineButton(card2)) continue;
      var data = X.extractFromCard(card2, X.findReplyBoxIn(card2));
      if (!data || !data.review || data.review.length < 10) continue;
      placeButton(card2, a, null);
    }
  }

  function scheduleInject(delay) {
    if (injectTimer) return;
    injectTimer = setTimeout(function () {
      injectTimer = null;
      try { injectInlineButtons(); } catch (e) {}
    }, delay || 200);
  }

  function watchPage() {
    if (typeof MutationObserver === 'undefined' || !document.body) return;
    var mo = new MutationObserver(function (muts) {
      for (var i = 0; i < muts.length; i++) {
        var m = muts[i];
        if (!m.addedNodes || !m.addedNodes.length) continue;
        var t = m.target;
        if (host && (t === host || host.contains(t))) continue;
        if (t.closest && t.closest('[' + BTN_ATTR + ']')) continue;   // 우리가 붙인 버튼 때문에 다시 도는 것 방지
        scheduleInject(250);
        return;
      }
    });
    mo.observe(document.body, { childList: true, subtree: true });
  }

  /* 답글이 닫혀 있으면 카드 안의 "답글" 버튼을 눌러 연다(등록은 하지 않는다). */
  function openReplyArea(card) {
    var btns = card.querySelectorAll('button, a, [role="button"]');
    for (var i = 0; i < btns.length; i++) {
      var b = btns[i];
      if (b.hasAttribute(BTN_ATTR) || (b.closest && b.closest('[' + BTN_ATTR + ']'))) continue;
      var label = (b.textContent || '').replace(/\s+/g, ' ').trim();
      if (!/^(답글|답글\s*쓰기|답글\s*달기|답글\s*작성|리뷰\s*답글|사장님\s*답글|답변\s*작성)$/.test(label)) continue;
      try { b.click(); return true; } catch (e) {}
    }
    return false;
  }

  function showPreset(data) {
    pendingPreset = data;      // 패널이 아직 준비 전이면 sendInit(READY) 이 이 값을 쓴다
    openPanel();
    if (frameReady && pendingPreset) {
      postToFrame({ type: 'FILL_REVIEW', payload: pendingPreset });
      pendingPreset = null;
    }
  }

  function onInlineClick(ev) {
    ev.preventDefault();
    ev.stopPropagation();
    var btn = ev.currentTarget;
    var card = X.findReviewCard(btn);
    if (!card) return;
    lastCard = card;

    var box = X.findReplyBoxIn(card);
    if (box) lastEditable = box;

    // 카드에서 리뷰 본문·별점·닉네임을 뽑아 패널에 바로 채운다 (답글이 닫혀 있어도 동작)
    var data = X.extractFromCard(card, box) || { review: '', rating: null, nickname: '' };
    showPreset(data);

    // 답글이 닫혀 있으면 열어서 삽입 대상(입력창)을 확보한다
    if (!box && openReplyArea(card)) {
      [250, 700, 1600].forEach(function (ms) {
        setTimeout(function () {
          var b2 = X.findReplyBoxIn(card);
          if (b2) lastEditable = b2;
        }, ms);
      });
    }
  }

  /* ───────── 페이지 내 패널 (Shadow DOM + iframe) ───────── */
  function buildUI() {
    host = document.createElement('div');
    host.id = 'mrg-host';
    host.style.cssText = 'all:initial;position:fixed;z-index:2147483646;right:0;bottom:0;';
    shadow = host.attachShadow({ mode: 'closed' });
    shadow.innerHTML = [
      '<style>',
      '.fab{position:fixed;right:18px;bottom:18px;display:flex;align-items:center;gap:6px;border:0;border-radius:999px;',
      'padding:10px 14px;background:#0e7c86;color:#fff;font:600 13px/1 "Pretendard","Malgun Gothic",system-ui,sans-serif;',
      'box-shadow:0 4px 14px rgba(0,0,0,.25);cursor:pointer}',
      '.fab:hover{background:#0a5f67}.fab:focus-visible{outline:3px solid #9ad8de;outline-offset:2px}',
      '.wrap{position:fixed;right:18px;bottom:68px;width:420px;max-width:calc(100vw - 24px);height:min(720px,calc(100vh - 90px));',
      'background:#fff;border-radius:12px;box-shadow:0 8px 30px rgba(0,0,0,.3);overflow:hidden;display:none;flex-direction:column}',
      '.wrap.open{display:flex}',
      '.bar{display:flex;align-items:center;justify-content:space-between;padding:6px 10px;background:#0e7c86;color:#fff;',
      'font:600 12px/1 "Pretendard","Malgun Gothic",system-ui,sans-serif}',
      '.bar button{background:transparent;border:0;color:#fff;font-size:16px;cursor:pointer;line-height:1}',
      'iframe{flex:1;border:0;width:100%;background:#f5f8fa}',
      '.fallback{display:none;padding:14px;font:13px/1.5 system-ui,sans-serif;color:#1b2a33}',
      '</style>',
      '<button class="fab" type="button" aria-label="메디리플라이 가드 열기">🛡 답글 도우미</button>',
      '<div class="wrap" role="dialog" aria-label="메디리플라이 가드 패널">',
      '<div class="bar"><span>메디리플라이 가드</span><button type="button" class="close" aria-label="패널 닫기">✕</button></div>',
      '<div class="fallback">이 페이지에서는 패널이 차단되었습니다. 브라우저 툴바의 <b>메디리플라이 가드 아이콘</b>을 눌러 팝업으로 사용해 주세요.</div>',
      '</div>'
    ].join('');
    fab = shadow.querySelector('.fab');
    panelWrap = shadow.querySelector('.wrap');
    fab.addEventListener('click', togglePanel);
    shadow.querySelector('.close').addEventListener('click', closePanel);
    document.documentElement.appendChild(host);
  }

  function ensureFrame() {
    if (frame) return;
    frame = document.createElement('iframe');
    frame.title = '메디리플라이 가드';
    frame.src = PANEL_URL;
    panelWrap.appendChild(frame);
    // 일정 시간 안에 READY 신호가 없으면 페이지 CSP 등으로 차단된 것으로 보고 안내
    setTimeout(function () {
      if (!frameReady) {
        frame.style.display = 'none';
        shadow.querySelector('.fallback').style.display = 'block';
      }
    }, 4000);
  }

  function openPanel() {
    ensureFrame();
    panelWrap.classList.add('open');
    if (frameReady) sendInit();
  }
  function closePanel() { panelWrap.classList.remove('open'); }
  function togglePanel() { panelWrap.classList.contains('open') ? closePanel() : openPanel(); }

  function postToFrame(msg) {
    if (frame && frame.contentWindow) frame.contentWindow.postMessage(Object.assign({ source: 'MRG' }, msg), PANEL_ORIGIN);
  }
  function sendInit() {
    // 인라인 버튼으로 고른 카드가 있으면 그 데이터로 채운다(일반 인식보다 정확).
    if (pendingPreset) {
      postToFrame({ type: 'FILL_REVIEW', payload: pendingPreset });
      pendingPreset = null;
      return;
    }
    postToFrame({ type: 'INIT', payload: captureReview() });
  }

  window.addEventListener('message', function (ev) {
    if (!frame || ev.source !== frame.contentWindow || ev.origin !== PANEL_ORIGIN) return;
    var d = ev.data;
    if (!d || d.source !== 'MRG') return;
    if (d.type === 'READY') {
      frameReady = true;
      // 4초 안에 신호가 없어 대체 안내를 띄웠더라도, 늦게라도 준비되면 패널을 되살린다.
      var fb = shadow && shadow.querySelector('.fallback');
      if (fb) fb.style.display = 'none';
      if (frame) frame.style.display = '';
      if (panelWrap.classList.contains('open')) sendInit();
    }
    else if (d.type === 'CAPTURE') postToFrame({ type: 'REPLY', id: d.id, payload: captureReview() });
    else if (d.type === 'INSERT') postToFrame({ type: 'REPLY', id: d.id, payload: insertText(String(d.payload && d.payload.text || '')) });
  });

  buildUI();
  watchPage();
  injectInlineButtons();
  [400, 1200, 2500, 5000].forEach(function (ms) { setTimeout(function () { scheduleInject(0); }, ms); });

  var lastScroll = 0;
  window.addEventListener('scroll', function () {
    var now = Date.now();
    if (now - lastScroll < 800) return;
    lastScroll = now;
    scheduleInject(300);
  }, { passive: true });
})();
