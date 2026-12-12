/*
 * MediReply Guard — 키 없이 쓰는 병원용 스마트 템플릿 엔진
 * 리뷰 속 "일반적 측면"(친절·설명·청결·대기 등)만 감지해 답글을 조립합니다.
 * 시술명·질환명·금액은 절대 되풀이하지 않습니다.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else { root.MRG = root.MRG || {}; Object.assign(root.MRG, factory()); }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var TONES = {
    formal: { id: 'formal', label: '정중·차분 (원장/실장)', short: '정중·차분' },
    friendly: { id: 'friendly', label: '밝고 친근', short: '밝고 친근' },
    complaint: { id: 'complaint', label: '불만 대응·오프라인 안내', short: '불만 대응' }
  };

  var CLINIC_TYPES = {
    skin: { id: 'skin', label: '피부과', place: '피부과' },
    plastic: { id: 'plastic', label: '성형외과', place: '성형외과' },
    dental: { id: 'dental', label: '치과', place: '치과' },
    oriental: { id: 'oriental', label: '한의원', place: '한의원' },
    clinic: { id: 'clinic', label: '의원(기타)', place: '의원' },
    other: { id: 'other', label: '기타 병원', place: '병원' }
  };

  /* 감지 키워드 (일반적 측면만) */
  var POSITIVE_ASPECTS = [
    ['kindness', /(친절|상냥|따뜻|배려|웃으|응대)/],
    ['explain', /(설명|상담|꼼꼼|자세히|이해|알기\s?쉽)/],
    ['clean', /(청결|깨끗|위생|쾌적|인테리어|분위기)/],
    ['wait', /(대기|기다|웨이팅|바로\s?진료|빨리)/],
    ['pain', /(안\s?아프|덜\s?아프|편안|편하게|무섭지)/],
    ['doctor', /(원장|선생님|의사|의료진|실력)/],
    ['result', /(만족|좋았|좋아요|추천|마음에|감사)/]
  ];
  var COMPLAINT_ASPECTS = [
    ['wait', /(대기|기다|오래\s?걸|늦|웨이팅|지연)/],
    ['staff', /(직원|실장|간호|코디|데스크|불친절|응대|무시|태도|퉁명)/],
    ['explain', /(설명|상담|불충분|대충|제대로)/],
    ['pain', /(아프|통증|불편|힘들)/],
    ['price', /(가격|비용|비싸|금액|추가\s?요금|환불|결제)/],
    ['clean', /(청결|더럽|지저분|냄새|위생)/]
  ];
  var COMPLAINT_WORDS = /(불친절|불만|별로|실망|최악|환불|항의|화가|짜증|아쉬|불편|엉망|다신|다시는|후회|사과|황당|무시|퉁명|오래\s?기다)/;

  var PHRASES = {
    formal: {
      aspects: {
        kindness: '직원들의 응대를 따뜻하게 느껴 주셨다니 큰 힘이 됩니다.',
        explain: '상담과 설명이 충분히 전달되었다니 다행입니다.',
        clean: '쾌적한 환경으로 기억해 주셔서 감사합니다.',
        wait: '대기하시는 동안에도 편안하게 지내셨다니 다행입니다.',
        pain: '불편함 없이 마무리되었다니 안심이 됩니다.',
        doctor: '저희 의료진을 믿고 맡겨 주셔서 감사드립니다.',
        result: '만족스러운 시간이 되셨다니 저희도 기쁩니다.',
        generic: ['남겨 주신 말씀 하나하나 소중히 읽었습니다.', '말씀해 주신 내용 모두 정성껏 살펴보았습니다.', '귀한 시간 내어 남겨 주신 의견에 마음 깊이 감사드립니다.']
      }
    },
    friendly: {
      aspects: {
        kindness: '직원들의 따뜻한 응대를 좋게 봐 주셔서 힘이 나요!',
        explain: '설명이 잘 전달되었다니 정말 다행이에요.',
        clean: '편안하고 쾌적하게 느껴 주셨다니 기뻐요.',
        wait: '기다리시는 동안 불편하지 않으셨다니 다행이에요.',
        pain: '편안하게 마무리되셨다니 저희도 마음이 놓여요.',
        doctor: '저희 의료진을 믿어 주셔서 정말 감사해요!',
        result: '만족스러운 시간이 되셨다니 저희도 너무 기뻐요!',
        generic: ['남겨 주신 말씀 하나하나 힘이 됩니다!', '따뜻한 말씀 덕분에 오늘도 힘이 나요!', '남겨 주신 이야기, 정성껏 읽었어요!']
      }
    },
    complaint: {
      apology: [
        '이용 중 불편을 드려 진심으로 죄송합니다.',
        '기대에 미치지 못한 부분이 있었다면 진심으로 죄송합니다.'
      ],
      aspects: {
        wait: '대기 시간이 길어 불편하셨던 점 죄송합니다.',
        staff: '응대 과정에서 아쉬움을 느끼셨다면 진심으로 죄송합니다.',
        explain: '설명이 충분히 전달되지 못한 부분이 있었다면 죄송합니다.',
        pain: '불편을 느끼셨던 부분이 있었다면 마음이 무겁습니다.',
        price: '안내와 관련해 혼란을 드렸다면 죄송합니다.',
        clean: '환경 면에서 아쉬우셨던 점도 꼼꼼히 살피겠습니다.',
        generic: '말씀해 주신 부분을 하나하나 확인하겠습니다.'
      },
      offline: [
        '정확한 상황을 확인하고 성실히 안내드리고자 하니, 병원으로 직접 연락해 주시면 담당자가 자세히 말씀을 듣겠습니다.',
        '자세한 경위를 듣고 바로 살펴볼 수 있도록 병원으로 편하게 연락 주시면 담당자가 정성껏 안내드리겠습니다.'
      ],
      privacy: '개인정보 보호를 위해 진료와 관련된 자세한 내용은 이곳에서 말씀드리기 어려운 점 너그러이 양해 부탁드립니다.'
    }
  };

  /* ───────── 유틸 ───────── */
  function hash(s) {
    var h = 5381;
    for (var i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0;
    return Math.abs(h);
  }
  function pick(arr, seed) { return arr[seed % arr.length]; }

  function hasBatchim(word) {
    var c = word.charCodeAt(word.length - 1);
    if (c < 0xac00 || c > 0xd7a3) return false;
    return (c - 0xac00) % 28 !== 0;
  }
  function eulReul(word) { return word + (hasBatchim(word) ? '을' : '를'); }

  function detectAspects(review, table, max) {
    var found = [];
    var text = String(review || '');
    for (var i = 0; i < table.length && found.length < max; i++) {
      if (table[i][1].test(text)) found.push(table[i][0]);
    }
    return found;
  }

  function suggestTone(review, rating, defaultTone) {
    var r = parseInt(rating, 10);
    if (r >= 1 && r <= 3) return 'complaint';
    if (COMPLAINT_WORDS.test(String(review || ''))) return 'complaint';
    return defaultTone && TONES[defaultTone] && defaultTone !== 'complaint' ? defaultTone : 'formal';
  }

  function fillPlace(str, place) {
    return str.replace(/\{place\}을\(를\)/g, eulReul(place)).replace(/\{place\}/g, place);
  }

  /* ───────── 고정 양식 (설정에서 수정 가능) ───────── */
  var DEFAULT_OPENING = '안녕하세요, {병원명}입니다.\n{리뷰어_닉네임}님, 소중한 후기 남겨주셔서 진심으로 감사합니다.';
  var DEFAULT_CLOSING = '앞으로도 만족스러운 진료와 세심한 케어로 보답하겠습니다. 감사합니다.';

  /**
   * 변수 치환: {병원명}, {리뷰어_닉네임}(또는 {닉네임})
   * - 병원명이 비어 있으면 "저희 피부과"처럼 업종명으로 대체(임의의 병원명을 넣지 않음)
   * - 닉네임이 없으면 "고객님"
   */
  function renderFrame(tpl, v) {
    v = v || {};
    var place = (CLINIC_TYPES[v.clinicType] || CLINIC_TYPES.clinic).place;
    var clinic = String(v.clinicName || '').trim() || ('저희 ' + place);
    var nick = String(v.nickname || '').trim();
    return String(tpl == null ? '' : tpl)
      .replace(/\{(?:리뷰어_닉네임|닉네임)\}\s?님/g, nick ? nick + '님' : '고객님')
      .replace(/\{(?:리뷰어_닉네임|닉네임)\}/g, nick || '고객')
      .replace(/\{병원명\}/g, clinic)
      .replace(/[ \t]+\n/g, '\n')
      .trim();
  }

  function assembleReply(parts) {
    return [parts.opening, parts.middle, parts.closing]
      .map(function (s) { return String(s || '').trim(); })
      .filter(Boolean)
      .join('\n\n');
  }

  /* ───────── 중간 본문(2~3문장) 생성 ───────── */
  function generateMiddle(opts) {
    opts = opts || {};
    var review = String(opts.review || '');
    var tone = TONES[opts.tone] ? opts.tone : suggestTone(review, opts.rating, 'formal');
    var variant = parseInt(opts.variant, 10) || 0;
    var seed = hash(review + '|' + tone) + variant;
    var set = PHRASES[tone];
    var s = [];

    if (tone === 'complaint') {
      var c = detectAspects(review, COMPLAINT_ASPECTS, 1)[0];
      s.push(c ? set.aspects[c] : pick(set.apology, seed));
      s.push(pick(set.offline, seed >> 2));
      s.push(set.privacy);
    } else {
      var a = detectAspects(review, POSITIVE_ASPECTS, 2);
      if (a.length === 0) a = ['generic', 'result'];
      else if (a.length === 1) a.push(a[0] === 'generic' ? 'result' : 'generic');
      a.forEach(function (k) {
        var ph = set.aspects[k];
        s.push(Array.isArray(ph) ? pick(ph, seed >> 1) : ph);
      });
    }
    return { text: s.join(' '), tone: tone };
  }

  /* ───────── 전체 답글 (오프닝 + 중간 + 클로징) ───────── */
  function generate(opts) {
    opts = opts || {};
    var m = generateMiddle(opts);
    var opening = opts.opening == null ? DEFAULT_OPENING : opts.opening;
    var closing = opts.closing == null ? DEFAULT_CLOSING : opts.closing;
    var v = { clinicName: opts.clinicName, nickname: opts.nickname, clinicType: opts.clinicType };
    var text = assembleReply({ opening: renderFrame(opening, v), middle: m.text, closing: renderFrame(closing, v) });
    return { text: text, middle: m.text, tone: m.tone, engine: 'template' };
  }

  return {
    TONES: TONES,
    CLINIC_TYPES: CLINIC_TYPES,
    PHRASES: PHRASES,
    suggestTone: suggestTone,
    generateTemplate: generate,
    generateMiddle: generateMiddle,
    renderFrame: renderFrame,
    assembleReply: assembleReply,
    DEFAULT_OPENING: DEFAULT_OPENING,
    DEFAULT_CLOSING: DEFAULT_CLOSING,
    _internal: { hash: hash, eulReul: eulReul, detectAspects: detectAspects }
  };
});
