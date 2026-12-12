/*
 * MediReply Guard — 스마트플레이스 페이지에서 리뷰 텍스트/별점/닉네임 추정
 *
 * ⚠ 네이버 스마트플레이스의 실제 DOM 구조는 비공개이며 수시로 바뀔 수 있어,
 *   고정 클래스명에 의존하지 않고 "클릭한 리뷰 카드에서 가장 가까운 리뷰 덩어리"를 휴리스틱으로 찾습니다.
 *   인식에 실패하면 사용자가 직접 붙여넣는 방식(fallback)으로 동작합니다.
 *
 * 실제 화면(2026-12) 특징 — 닉네임·방문 정보가 인라인 <span>으로 붙어 innerText가 한 줄로 이어집니다.
 *   예) "fer****리뷰 8사진 41번째 방문방문일예약작성일젠틀맥스프로가 있는 곳으로 …"
 *   → splitCardHeader() 가 앞머리의 메타(닉네임·리뷰 수·방문일…)를 떼어내고 닉네임을 뽑습니다.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else { root.MRG = root.MRG || {}; Object.assign(root.MRG, factory()); }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /* UI 잡음(카드 안의 버튼·라벨·카운터 등) — 줄 단위로 제거 */
  var UI_NOISE = /^(더보기|접기|펼치기|신고|삭제|수정|답글(?:\s?(?:쓰기|달기|등록|작성))?|등록|취소|공유|복사|좋아요|사진\s?더보기|사진\s?\d*|방문\s?\d+번째|영수증|예약자?|네이버(?:페이)?\s?(?:결제|예약)?|\d+\s?(?:번째)?\s?방문|\d{2,4}[.\-]\d{1,2}[.\-]\d{1,2}.*|\d+\s*\/\s*\d+(?:\s*\([^)]*\))?|(?:방문일|작성일|예약자|결제\s*정보).*|리뷰\s*답글\s*뭐라고\s*달면\s*좋을까\??|.{0,4}답글\s*작성\s*유의사항.*|사장님\s*답글|리뷰\s*\d+(?:\s*[·•]\s*사진\s*\d+.*)?)$/;
  var REPLY_HINT = /(답글|답변|댓글|사장님|사업자|리뷰\s?에\s?답)/;

  /* 카드 앞머리에 줄바꿈 없이 붙는 메타 토큰들 */
  var META_TOKEN = /^(?:(?:리뷰|사진)\s*\d+|사진\s*더보기|포토\s*리뷰|\d+\s*번째\s*방문|번째\s*방문|방문일|작성일|예약자?|영수증|결제\s*정보(?:\s*상세\s*보기)?|더보기|접기|펼치기|옵션|비슷한\s*리뷰|별점\s*\d(?:\.0)?|★{1,5}|☆{1,5}|\d{4}\s*[.\-\/]\s*\d{1,2}\s*[.\-\/]\s*\d{1,2}\.?|\d{2,4}\s*년\s*\d{1,2}\s*월\s*\d{1,2}\s*일|\([월화수목금토일]\)|(?:오전|오후)\s*\d{1,2}\s*:\s*\d{2}|\d{1,2}\s*:\s*\d{2}|\d{1,3}\s*\/\s*\d{1,3})/;
  var META_SEP = /^[\s·•|,ㆍ:>~\-–—]+/;
  /* 가린 닉네임: fer**** / kor**** / abc12*** */
  var MASKED_NICK = /^([A-Za-z0-9가-힣_]{1,14}\*{1,6})/;
  /* 닉네임 바로 뒤에 메타가 이어지는 경우 */
  var NICK_THEN_META = /^([A-Za-z0-9가-힣_.\-]{2,20})(?=\s*(?:리뷰\s*\d|사진\s*\d|\d+\s*번째\s*방문|방문일|작성일|예약|영수증|결제\s*정보|별점\s*\d|★))/;
  /* 사장님 답글 시작 인사 — 카드에 이미 답글이 있으면 그 앞까지만 리뷰로 본다 */
  var REPLY_GREETING = /(?:^|[\s.!,:)\]}0-9])((?:안녕하세요|안녕하십니까)\s*[!,.]|반갑습니다\s*[!,.]|소중한\s*후기\s*남겨\s*주셔서)/;
  var CLINIC_WORD = /(의원|병원|치과|한의원|클리닉|피부과|성형외과|원장|대표원장|실장)/;

  function parseRating(text) {
    var s = String(text || '');
    var m = s.match(/5\s?점\s?만점(?:에|중)?\s?([1-5])(?:\.0)?\s?점/);
    if (m) return parseInt(m[1], 10);
    m = s.match(/별점\s*[:：]?\s*([1-5])(?:\.0)?/);
    if (m) return parseInt(m[1], 10);
    var stars = s.match(/★+/);
    if (stars && stars[0].length >= 1 && stars[0].length <= 5) return stars[0].length;
    m = s.match(/(?:^|\s)([1-5])(?:\.0)?\s?점(?!\s?만점)/);
    if (m) return parseInt(m[1], 10);
    return null;
  }

  /**
   * 카드 텍스트 앞머리의 메타를 떼어낸다.
   * @returns {{nickname:string, body:string, stripped:number}}
   *   stripped = 떼어낸 메타 토큰 수(0이면 메타 없음)
   */
  function splitCardHeader(text) {
    var original = String(text == null ? '' : text).replace(/\r/g, '').trim();
    if (!original) return { nickname: '', body: '', stripped: 0 };

    var s = original;
    var nick = '';
    var m = s.match(MASKED_NICK);
    if (m) { nick = m[1]; s = s.slice(m[1].length); }
    else {
      m = s.match(NICK_THEN_META);
      if (m) { nick = m[1]; s = s.slice(m[1].length); }
    }

    var stripped = 0;
    for (var i = 0; i < 40; i++) {
      var before = s;
      s = s.replace(META_SEP, '');
      var t = s.match(META_TOKEN);
      if (t && t[0].length) { s = s.slice(t[0].length); stripped++; continue; }
      if (s === before) break;
    }

    var body = s.trim();
    // 메타를 하나도 못 떼었으면 본문은 (닉네임만 뗀) 나머지
    if (stripped === 0) return { nickname: nick, body: nick ? body : original, stripped: 0 };
    // 닉네임도 없이 토큰 하나만 우연히 걸린 경우(리뷰가 "예약…"으로 시작 등)는 원문 유지
    if (!nick && stripped < 2) return { nickname: '', body: original, stripped: 0 };
    // 너무 많이 깎여 본문이 사라진 경우도 원문 유지
    if (body.replace(/\s/g, '').length < 5 && original.replace(/\s/g, '').length >= 15) {
      return { nickname: '', body: original, stripped: 0 };
    }
    return { nickname: nick, body: body, stripped: stripped };
  }

  function cleanReviewText(text) {
    var lines = String(text || '')
      .replace(/\r/g, '')
      .split(/\n+/)
      .map(function (l) { return l.replace(/[\t\u00a0]+/g, ' ').replace(/ {2,}/g, ' ').trim(); })
      .filter(function (l) { return l && !UI_NOISE.test(l); });
    if (lines.length) {
      var head = splitCardHeader(lines[0]);
      if (head.stripped || head.nickname) {
        if (head.body) lines[0] = head.body;
        else lines.shift();
      }
    }
    var t = lines.join('\n');
    return t.replace(/\s*(더보기|접기)\s*$/g, '').trim();
  }

  function isEditable(el) {
    if (!el || el.nodeType !== 1) return false;
    var tag = el.tagName;
    if (tag === 'TEXTAREA') return true;
    if (tag === 'INPUT') {
      var t = (el.getAttribute('type') || 'text').toLowerCase();
      return t === 'text' || t === 'search';
    }
    return el.isContentEditable === true || el.getAttribute('contenteditable') === 'true';
  }

  function looksLikeReplyBox(el) {
    if (!el || !el.getAttribute) return false;
    var hint = [el.getAttribute('placeholder'), el.getAttribute('aria-label'), el.getAttribute('title'), el.name, el.id].join(' ');
    return REPLY_HINT.test(hint);
  }

  /**
   * 답글 입력창으로 써도 되는 요소인지.
   * - textarea·contenteditable 은 그대로 허용(스마트플레이스 답글창이 힌트를 안 달 수도 있음)
   * - input[type=text] 는 리뷰 검색·주소 입력 등과 구분이 안 되므로, 답글 힌트가 있을 때만 인정
   *   (검색창에 답글이 붙여넣히는 사고 방지)
   */
  function isReplyBoxCandidate(el) {
    if (!isEditable(el)) return false;
    if (el.tagName === 'INPUT') return looksLikeReplyBox(el);
    return true;
  }

  /** 문서에서 답글 입력창 후보를 찾는다. 포커스 → 힌트 일치 → 첫 textarea 순. */
  function findReplyBox(doc) {
    var active = doc.activeElement;
    if (isReplyBoxCandidate(active)) return active;
    var list = Array.prototype.slice.call(doc.querySelectorAll('textarea, [contenteditable="true"], input[type="text"]'));
    for (var i = 0; i < list.length; i++) if (looksLikeReplyBox(list[i])) return list[i];
    return list.filter(function (e) { return e.tagName === 'TEXTAREA'; })[0] || null;
  }

  var NICK_SELECTOR = '[data-nickname], [class*="nick" i], [class*="author" i], [class*="reviewer" i], [class*="user_name" i], [class*="username" i], [class*="userName"]';
  var NICK_BAD = /^(\d+|더보기|신고|삭제|수정|답글|영수증|예약|방문|사진|별점|팔로우|팔로잉|리뷰\s?답글|리뷰\s?\d*|사진\s?\d*)/;
  var NICK_CLINIC = /(?:의원|병원|클리닉|피부과|성형외과|한의원|치과|센터|지점|본점)$/;
  /* 사장님 답글 영역(리뷰 본문에서 제외) 후보 */
  var REPLY_REGION_SELECTOR = [
    '[class*="reply" i]', '[class*="comment" i]', '[class*="owner" i]', '[class*="answer" i]',
    '[class*="사장님"]', '[data-testid*="reply" i]', '[aria-label*="사장님"]'
  ].join(',');

  var BLOCK_TAG = /^(P|DIV|LI|UL|OL|SECTION|ARTICLE|HEADER|FOOTER|H[1-6]|TR|TD|TH|TABLE|THEAD|TBODY|BLOCKQUOTE|PRE|FORM|FIGURE|FIGCAPTION|DL|DT|DD|ADDRESS|MAIN|NAV|ASIDE)$/;

  /**
   * 블록 경계를 줄바꿈으로 살려 텍스트를 모은다.
   * (스마트플레이스는 인라인 span 이 많아 innerText/textContent 가 한 줄로 붙는데,
   *  블록 요소 경계만큼은 문단으로 나눠 두면 메타 헤더·본문 구분이 훨씬 쉬워진다.)
   */
  function blockText(node) {
    var out = '';
    for (var c = node.firstChild; c; c = c.nextSibling) {
      if (c.nodeType === 3) { out += String(c.nodeValue || '').replace(/[\t\u00a0]+/g, ' '); continue; }
      if (c.nodeType !== 1) continue;
      var tag = String(c.tagName || '').toUpperCase();
      if (tag === 'BR') { out += '\n'; continue; }
      var inner = blockText(c);
      if (BLOCK_TAG.test(tag)) out += (out && !/\n$/.test(out) ? '\n' : '') + inner + '\n';
      else out += inner;
    }
    return out;
  }

  function tidyLines(text) {
    return String(text || '')
      .replace(/\r/g, '')
      .split('\n')
      .map(function (l) { return l.replace(/ {2,}/g, ' ').trim(); })
      .filter(Boolean)
      .join('\n');
  }

  /**
   * 카드(또는 리뷰 덩어리)의 텍스트를 뽑는다.
   * - 입력창·버튼·아이콘 등 UI 요소 제거
   * - 사장님 답글 영역이 있으면 제외(리뷰 본문 오염 방지). 단 카드 대부분을 차지하면 카드 래퍼로 보고 건드리지 않는다.
   */
  function cardText(el, sketch) {
    void sketch;
    if (!el) return '';
    var clone = el.cloneNode(true);
    var kill = clone.querySelectorAll('textarea, input, button, select, script, style, svg, noscript, [aria-hidden="true"], [data-mrg-ai-btn]');
    for (var i = 0; i < kill.length; i++) kill[i].remove();

    var total = (clone.textContent || '').length;
    var regions = clone.querySelectorAll(REPLY_REGION_SELECTOR);
    for (var j = 0; j < regions.length; j++) {
      var r = regions[j];
      if (r.querySelector && r.querySelector('textarea, [contenteditable="true"]')) continue;
      var len = (r.textContent || '').length;
      if (total && len > total * 0.55) continue;
      r.remove();
    }
    return tidyLines(blockText(clone));
  }

  /* 예전 이름 호환 */
  function textWithout(el, skipText) {
    void skipText;
    return cardText(el, null);
  }

  /** 리뷰 덩어리에서 리뷰어 닉네임(아이디) 추정. 실패하면 ''. */
  function pickNickname(text) {
    var t = String(text || '').replace(/\s+/g, ' ').trim();
    if (!t) return '';
    var m = t.match(MASKED_NICK);
    if (m) return m[1];
    m = t.match(NICK_THEN_META);
    if (m && !NICK_BAD.test(m[1])) return m[1];
    return '';
  }

  function isClinicNick(s) {
    var t = String(s || '').replace(/\s+/g, ' ').trim();
    if (!t || /\*{2,}/.test(t)) return false;
    return NICK_CLINIC.test(t) || /(?:^|\s)(?:의원|병원|클리닉|피부과|성형외과|한의원|치과)(?:\s|$)/.test(t);
  }

  function findNickname(node, reviewText, lines) {
    var cands = (node && node.querySelectorAll) ? node.querySelectorAll(NICK_SELECTOR) : [];
    for (var i = 0; i < cands.length && i < 20; i++) {
      if (cands[i].closest && cands[i].closest(REPLY_REGION_SELECTOR)) continue;
      var raw = cands[i].getAttribute('data-nickname') || cands[i].textContent || '';
      var picked = pickNickname(raw);
      if (picked && !isClinicNick(picked)) return picked;
      var t = raw.replace(/\s+/g, ' ').trim();
      if (t.length >= 2 && t.length <= 20 && !NICK_BAD.test(t) && !isClinicNick(t) && t !== reviewText) return t;
    }
    // 휴리스틱: 리뷰 본문보다 앞쪽에 있는 짧은 첫 줄
    var list = lines || [];
    for (var j = 0; j < list.length; j++) {
      var line = String(list[j] || '').trim();
      if (line === reviewText) break;
      var picked2 = pickNickname(line);
      if (picked2 && !isClinicNick(picked2)) return picked2;
      // 별점 표시(★★☆, "별점 2", "2점")가 같은 줄에 붙어 있어도 닉네임만 남긴다
      var l = line.replace(/[★☆]+|별점\s*[:：]?\s*\d(?:\.0)?|\d(?:\.0)?\s?점/g, '').replace(/\s+/g, ' ').trim();
      if (l.length >= 2 && l.length <= 20 && !NICK_BAD.test(l) && !isClinicNick(l) && !/\d{2,4}[.\-]\d{1,2}/.test(l) && !/[.!?]$/.test(l) && !/^\d+\s*\/\s*\d+/.test(l)) return l;
    }
    return '';
  }

  function looksLikeNickname(s) {
    var t = String(s || '').trim();
    if (!t || t.length < 2 || t.length > 20) return false;
    if (/[.!?]$/.test(t)) return false;
    if (NICK_BAD.test(t)) return false;
    if (isClinicNick(t)) return false;
    if (/\s/.test(t)) return false;
    if (/^\d+$/.test(t)) return false;
    return true;
  }

  /** 카드 안에 남아 있는 사장님 답글 인사말 이후를 잘라낸다(클래스로 못 걸러낸 경우의 보완). */
  function stripAppendedReply(text) {
    var s = String(text || '');
    if (!s) return s;
    var m = s.match(REPLY_GREETING);
    if (!m || m.index == null) return s;
    // m.index 는 구분자(공백·괄호·숫자) 위치이므로, 인사말이 실제로 시작하는 곳을 계산한다.
    var greetAt = m.index + (m[0].length - (m[1] ? m[1].length : 0));
    var before = s.slice(0, greetAt).trim();
    var after = s.slice(greetAt).trim();
    if (before.replace(/\s/g, '').length < 15) return s;
    // 답글이라는 확신이 있을 때만 자른다(리뷰 본문에 우연히 들어간 인사말을 건드리지 않도록)
    if (!CLINIC_WORD.test(after) && !/(?:후기|리뷰)\s*남겨|감사합니다|방문해\s*주셔서/.test(after)) return s;

    // (1) 답글 머리에 붙은 날짜·시간·요일·영수증/예약 같은 꼬리표를 띄어낸다
    var hadDate = false;
    for (var i = 0; i < 6; i++) {
      var prev = before;
      before = before
        .replace(/\s*(?:오전|오후)\s*\d{1,2}\s*:\s*\d{2}\s*$/, '')
        .replace(/\s*\d{4}\s*[.\-\/]\s*\d{1,2}\s*[.\-\/]\s*\d{1,2}\.?\s*$/, '')
        .replace(/\s*\(?\s*[월화수목금토일]\s*\)?\s*$/, '')
        .replace(/\s*(?:영수증|예약|방문일|작성일)\s*$/, '')
        .trim();
      if (before !== prev) hadDate = true;
      else break;
    }

    // (2) 날짜를 떼고 나면 답글 작성자(병원명)가 리뷰 끝에 붙어 있으니 마지막 문장부호에서 자른다
    if (hadDate) {
      var mm = before.match(/(?:^|[.!?。])\s*[^.!?。]{0,30}(?:의원|병원|치과|한의원|클리닉|피부과|성형외과)[^.!?。]{0,20}\s*$/);
      if (mm && mm.index != null) {
        var cut = before.slice(0, mm.index + 1).trim();
        if (cut.replace(/\s/g, '').length >= 15) before = cut;
      }
    }

    if (before.replace(/\s/g, '').length < 15) return s;
    return before;
  }

  function longestLine(text) {
    var lines = String(text || '').split('\n');
    var best = '';
    for (var i = 0; i < lines.length; i++) if (lines[i].length > best.length) best = lines[i];
    return best;
  }

  /** 리뷰 카드 안에서 리뷰 입력창(textarea/contenteditable)을 찾는다. */
  function findReplyBoxIn(card) {
    if (!card || !card.querySelector) return null;
    var list = card.querySelectorAll('textarea, [contenteditable="true"]');
    for (var i = 0; i < list.length; i++) if (isReplyBoxCandidate(list[i])) return list[i];
    return null;
  }

  function countReplyBoxes(node) {
    if (!node || !node.querySelectorAll) return 0;
    return node.querySelectorAll('textarea, [contenteditable="true"]').length;
  }

  function countMetaHeaders(node) {
    if (!node) return 0;
    var t = node.textContent || '';
    var visit = (t.match(/방문일/g) || []).length;
    var written = (t.match(/작성일/g) || []).length;
    var n = Math.max(visit, written);
    return n;
  }

  /**
   * 클릭한 버튼/입력창에서 "리뷰 카드 하나"를 감싸는 가장 큰 조상 요소를 찾는다.
   * - 답글 입력창이 2개 이상인 조상은 여러 리뷰를 담는 그릇 → 중단
   * - 방문일/작성일 같은 카드 표지가 2개 이상인 조상도 중단
   */
  function findReviewCard(el) {
    if (!el || el.nodeType !== 1) return null;
    var node = el;
    var best = null;
    for (var d = 0; node && node.nodeType === 1 && d < 14; d++, node = node.parentElement) {
      if (node === node.ownerDocument.body || node === node.ownerDocument.documentElement) break;
      if (countReplyBoxes(node) > 1) break;
      if (countMetaHeaders(node) > 1) break;
      var t = node.textContent || '';
      if (t.length > 4000) break;
      var body = splitCardHeader(cleanReviewText(t)).body;
      if (body && body.length >= 15) best = node;
    }
    return best || (el.parentElement || null);
  }

  /** 카드에서 리뷰 본문·별점·닉네임을 뽑는다. */
  function extractFromCard(card, box) {
    if (!card) return null;
    var raw = cardText(card, box);
    var cleaned = cleanReviewText(raw);
    if (!cleaned) return null;

    var head = splitCardHeader(cleaned);
    var body = stripAppendedReply(head.body);
    if (!body) return null;

    var lines = body.split('\n').filter(Boolean);
    var nick = head.nickname || findNickname(card, body, lines);
    if (lines.length > 1 && lines[1].length >= 15 && looksLikeNickname(lines[0]) && (!nick || lines[0] === nick)) {
      if (!nick) nick = lines[0];
      lines.shift();
    }

    var review = lines.join('\n').trim();
    if (review.length < 15 && body.length >= 15) review = body.trim();
    if (review.length > 1500) review = longestLine(review).trim() || review;
    if (!review) return null;

    var ratingSrc = [body, cleaned];
    var labeled = card.querySelectorAll ? card.querySelectorAll('[aria-label], [title]') : [];
    for (var i = 0; i < labeled.length && i < 80; i++) {
      ratingSrc.push(labeled[i].getAttribute('aria-label') || '');
      ratingSrc.push(labeled[i].getAttribute('title') || '');
    }
    return {
      review: review,
      fullText: body,
      rating: parseRating(ratingSrc.join('\n')),
      nickname: nick,
      how: 'card'
    };
  }

  /** 답글 입력창 주변에서 리뷰 본문·별점·닉네임을 추정한다. */
  function extractFromReplyBox(box) {
    if (!box) return null;
    var node = box.parentElement;
    var best = null;
    for (var depth = 0; node && depth < 9; depth++, node = node.parentElement) {
      var raw = cardText(node, box);
      var cleaned = cleanReviewText(raw);
      if (cleaned.length >= 15) {
        // 입력창에서 가장 가까운(가장 작은) 덩어리 = 리뷰 1건.
        best = { node: node, text: cleaned, depth: depth };
        break;
      }
    }
    if (!best) return null;

    var head = splitCardHeader(best.text);
    var body = stripAppendedReply(head.body);
    if (!body) return null;
    var lines = body.split('\n').filter(Boolean);
    var nick = head.nickname || findNickname(best.node, body, lines);
    if (lines.length > 1 && lines[1].length >= 15 && looksLikeNickname(lines[0]) && (!nick || lines[0] === nick)) {
      if (!nick) nick = lines[0];
      lines.shift();
    }

    var review = lines.join('\n').trim();
    if (review.length < 15 && body.length >= 15) review = body.trim();
    if (review.length > 1500) review = longestLine(review).trim() || review;
    if (!review) return null;

    var ratingSource = [body, best.text];
    var labeled = best.node.querySelectorAll('[aria-label], [title]');
    for (var i = 0; i < labeled.length && i < 60; i++) {
      ratingSource.push(labeled[i].getAttribute('aria-label') || '');
      ratingSource.push(labeled[i].getAttribute('title') || '');
    }
    return { review: review, fullText: best.text, rating: parseRating(ratingSource.join('\n')), nickname: nick, how: 'auto' };
  }

  return {
    parseRating: parseRating,
    cleanReviewText: cleanReviewText,
    splitCardHeader: splitCardHeader,
    stripAppendedReply: stripAppendedReply,
    isEditable: isEditable,
    looksLikeReplyBox: looksLikeReplyBox,
    isReplyBoxCandidate: isReplyBoxCandidate,
    findReplyBox: findReplyBox,
    findNickname: findNickname,
    findReplyBoxIn: findReplyBoxIn,
    findReviewCard: findReviewCard,
    cardText: cardText,
    textWithout: textWithout,
    extractFromCard: extractFromCard,
    extractFromReplyBox: extractFromReplyBox
  };
});
