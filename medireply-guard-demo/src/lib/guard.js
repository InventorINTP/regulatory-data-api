/*
 * MediReply Guard — 가드레일 엔진 (의료법 제56조 / 개인정보 보호)
 * 순수 함수 모듈: 브라우저(window.MRG)와 Node(require) 양쪽에서 동작합니다.
 *
 * 주의: 이 규칙은 "자주 문제되는 표현"을 정규식으로 잡는 보조 장치입니다.
 * 법률 자문이 아니며, 모든 위반을 탐지한다고 보장하지 않습니다.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else { root.MRG = root.MRG || {}; Object.assign(root.MRG, factory()); }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var GENERIC_THANKS = '방문해 주신 소중한 의견 감사합니다.';
  var GENERIC_RESULT = '진행 과정과 경과는 개인에 따라 다를 수 있어, 충분한 상담을 통해 안내드리겠습니다.';
  var GENERIC_NAME = '고객님';

  /* ───────── 문장 분리 ───────── */
  // 영문·숫자 사이의 '.'(전화번호 010.1234.5678, 소수점, 이메일/도메인)은 문장 끝으로 보지 않는다.
  function splitSentences(text) {
    var s = String(text == null ? '' : text);
    var out = [];
    var start = 0;
    var i = 0;
    var n = s.length;
    while (i < n) {
      var ch = s[i];
      var isEnd = false;
      if (ch === '\n') {
        isEnd = true;
      } else if (ch === '.' || ch === '!' || ch === '?' || ch === '。' || ch === '…') {
        if (ch === '.' && /[A-Za-z0-9]/.test(s[i - 1] || '') && /[A-Za-z0-9]/.test(s[i + 1] || '')) isEnd = false;
        else isEnd = true;
      }
      if (isEnd) {
        var j = i + 1;
        while (j < n && /[.!?。…~]/.test(s[j])) j++;
        while (j < n && /[ \t\r]/.test(s[j])) j++;
        // 개행이 연속이면 함께 묶는다
        while (j < n && s[j] === '\n') j++;
        out.push({ text: s.slice(start, j), start: start });
        start = j;
        i = j;
        continue;
      }
      i++;
    }
    if (start < n) out.push({ text: s.slice(start), start: start });
    return out;
  }

  /* ───────── 이름 / 시술명 보조 사전 ───────── */
  var SURNAMES = '김이박최정강조윤장임한오서신권황안송류전홍고문양손배백허유남심노하곽성차주우구나민진지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용예경봉사부';
  var NOT_NAMES = ['고객', '선생', '원장', '부원장', '실장', '팀장', '대표', '사장', '주인', '회원', '손님', '환자', '방문', '문의', '상담', '진료', '간호', '의사', '직원', '이모', '고모', '삼촌', '어머', '아버', '부모', '엄마', '아빠', '할머', '할아', '아주', '아저', '언니', '오빠', '선배', '후배', '친구', '가족', '남편', '아내', '사모', '주신', '오신', '하신', '다른', '모든', '소중', '여러', '우리', '저희', '이용', '작성', '담당', '관리', '운영', '원무', '코디', '데스크', '어르', '노인', '아이', '자녀', '어린'];
  var NAME_RE = new RegExp('(?<![가-힣])([' + SURNAMES + '])([가-힣]{1,2})(님|고객님|환자분|회원님)', 'g');
  var MASKED_NAME_RE = /(?<![가-힣])[가-힣][OＯ○◯*●Xx]{1,2}\s?님/g;
  var LATIN_NAME_RE = /(?<![A-Za-z])[A-Za-z]{2,12}\s?님/g;

  function isNotName(core) {
    for (var i = 0; i < NOT_NAMES.length; i++) {
      if (core.indexOf(NOT_NAMES[i]) === 0) return true;
    }
    return false;
  }

  var MED_TERMS = [
    '보톡스', '보툴리눔', '필러', '리프팅', '실리프팅', '울쎄라', '써마지', '인모드', '슈링크', '레이저', '제모', '토닝', '피코', '스킨부스터', '리쥬란', '물광', '캐뉼라',
    '여드름', '흉터', '기미', '잡티', '색소', '주근깨', '점\\s?빼기', '탈모', '모발\\s?이식', '쌍꺼풀', '눈\\s?성형', '코\\s?성형', '융비술', '지방\\s?흡입', '안면\\s?윤곽', '가슴\\s?(?:성형|수술|확대|축소)',
    '임플란트', '치아\\s?교정', '투명\\s?교정', '교정\\s?(?:장치|치료|중)', '라미네이트', '신경\\s?치료', '스케일링', '충치', '사랑니', '잇몸\\s?(?:치료|염)', '틀니',
    '침\\s?(?:치료|시술|맞)', '뜸', '추나', '부항', '한약', '약침',
    '디스크', '협착증', '관절염', '오십견', '족저근막염', '비염', '아토피', '건선', '습진', '사마귀', '무좀', '티눈', '대상포진', '당뇨', '고혈압', '갑상선', '우울증', '공황', '불면증', '비만', '다이어트', '위염', '역류성', '질염', '난임', '피임', '성병', '임신',
    '[가-힣]{0,3}암\\s?(?:진단|치료|수술|환자|검진)',
    '(?<![A-Za-z])(?:IPL|PRP|HIFU|HPV|ADHD|CO2)(?![A-Za-z])'
  ];
  var MED_TERM_RE = new RegExp('(' + MED_TERMS.join('|') + ')', 'gi');
  var CONFIRM_RE = /(맞으신|맞으셨|받으신|받으셨|받으시|하신|하셨|진단\s?받|치료\s?받|시술\s?받|수술\s?받|처방\s?받|복용\s?중|복용하|앓|겪으신|고민하셨|고민이셨|이셨던|이신|님)/;
  var DOSE_RE = /\d+\s?(?:유닛|unit|U(?![A-Za-z])|cc|ml|샷|회|차|번|부위|개월|주차|mg|mm)/i;

  /* ───────── 규칙 정의 ───────── */
  var LAW = '의료법';
  var PRIV = '개인정보';

  var RULES = [
    {
      id: 'M_SUPER', cat: LAW, sev: 'block', fixable: true,
      label: '최상급·유일성 표현',
      re: /(최고급|최고의|최고|최상급|최상의|최상|최초|국내\s?1위|업계\s?1위|(?<![0-9])1위|넘버\s?원|유일(?:한|무이)?|독보적(?:인)?|대한민국\s?대표|세계\s?최|최대(?!한)|명의|권위자|스타\s?의사)/i,
      message: '"최고·유일·1위" 같은 객관적 근거 없는 최상급·유일성 표현은 거짓·과장 의료광고(의료법 제56조제2항)로 문제될 소지가 있습니다.',
      suggestion: '수식어를 빼고 "정성을 다해 진료하겠습니다"처럼 노력·태도를 말하는 표현으로 바꾸세요.',
      fixes: [[/(최고급|최고의|최상급|최상의|유일한|독보적인?)\s*/g, '']],
      dropWith: ''
    },
    {
      id: 'M_GUARANTEE', cat: LAW, sev: 'block', fixable: true,
      label: '효과 보장·단정 표현',
      re: /(100\s?%|100\s?프로|백\s?퍼센트|백퍼|일백\s?퍼센트|무조건|틀림없이|장담|보장(?:해|합|드|됩|되|받)|확실한\s?(?:효과|결과|변화)|확실히\s?(?:효과|좋아|낫|나아)|(?:효과|결과|만족)\s?(?:를\s?|은\s?|이\s?)?(?:보장|확실))/,
      message: '"100%·무조건·확실한 효과" 같은 단정·보장 표현은 치료 효과를 오인하게 할 우려가 있는 광고(의료법 제56조제2항)에 해당할 소지가 있습니다.',
      suggestion: '"개인에 따라 경과가 다를 수 있어 충분히 상담드리겠습니다"처럼 개인차를 전제로 쓰세요.',
      dropWith: GENERIC_RESULT
    },
    {
      id: 'M_CURE', cat: LAW, sev: 'block', fixable: true,
      label: '완치·영구 효과 표현',
      re: /(완치|완전\s?치료|완전히\s?(?:낫|나아|치료|없어|사라|제거)|영구(?:적)?(?:으로)?\s?(?:제거|유지|효과)|평생\s?(?:유지|효과|가)|재발\s?(?:없|걱정\s?없)|기적)/,
      message: '"완치·영구·재발 없음" 표현은 객관적으로 인정되지 않는 효과를 말하는 광고로 볼 소지가 있습니다.',
      suggestion: '효과 지속 기간을 단정하지 말고 "경과 관찰과 상담을 이어가겠습니다" 정도로 쓰세요.',
      dropWith: GENERIC_RESULT
    },
    {
      id: 'M_SIDEFX', cat: LAW, sev: 'block', fixable: true,
      label: '부작용 없음 표현',
      re: /(부작용\s*(?:이|은|도|가)?\s*(?:전혀\s*|하나도\s*|거의\s*)?(?:없|제로)|부작용\s*걱정\s*(?:이\s*)?(?:없|마)|무\s?부작용|절대\s?안전|100\s?%\s?안전)/,
      message: '"부작용 없음"처럼 위험이 없다고 단정하는 표현은 소비자를 오인하게 할 우려가 있습니다.',
      suggestion: '"시술 전 충분한 설명과 상담을 드리고 있습니다"처럼 절차 중심으로 바꾸세요.',
      dropWith: GENERIC_RESULT
    },
    {
      id: 'M_PAINLESS', cat: LAW, sev: 'warn', fixable: true,
      label: '무통증 단정 표현',
      re: /(무\s?통증|통증\s*(?:이|은|도)?\s*(?:전혀\s*|하나도\s*)?없)/,
      message: '통증이 없다는 단정은 개인차를 무시한 과장 표현으로 보일 수 있습니다.',
      suggestion: '"불편감을 줄이기 위해 세심하게 살피겠습니다"처럼 노력 표현으로 바꾸세요.',
      dropWith: GENERIC_RESULT
    },
    {
      id: 'M_COMPARE', cat: LAW, sev: 'block', fixable: true,
      label: '타 병원 비교 표현',
      re: /(타\s?병원|타\s?의원|타\s?치과|타\s?한의원|다른\s?(?:병원|의원|클리닉|치과|한의원|의사|원장)|여느\s?(?:병원|의원)|옆\s?(?:병원|의원)|경쟁\s?(?:병원|의원)|(?:보다|에\s?비해)\s?(?:훨씬\s?|더\s?)?(?:낫|우수|뛰어|저렴|싸)|비교\s?(?:불가|우위|해\s?보|하면))/,
      message: '다른 의료기관·의료인과 비교하는 표현은 금지되는 비교 광고(의료법 제56조제2항, 시행령 제23조)에 해당할 소지가 있습니다.',
      suggestion: '다른 곳과 비교하지 말고, 저희 병원이 하는 일(상담·설명·관리)만 서술하세요.',
      dropWith: ''
    },
    {
      id: 'M_PROMO', cat: LAW, sev: 'block', fixable: true,
      label: '할인·이벤트 유도 문구',
      re: /(할인|이벤트|프로모션|특가|쿠폰|무료|공짜|사은품|증정|1\s?\+\s?1|페이백|캐시백|적립금?|혜택|저렴|합리적인\s?가격|가격\s?(?:인하|파격)|파격)/,
      message: '할인·무료·이벤트로 방문을 유도하는 문구는 환자 유인·비급여 할인 광고 규정(의료법 제27조제3항, 제56조제2항제13호 등)과 충돌할 소지가 있습니다.',
      suggestion: '금전적 이익을 언급하지 말고 "궁금하신 점은 병원으로 문의해 주세요"로 안내하세요.',
      dropWith: ''
    },
    {
      id: 'M_REVIEW_INDUCE', cat: LAW, sev: 'block', fixable: true,
      label: '후기 작성 유도·전후 비교',
      re: /((?:후기|리뷰|별점)[^.!?\n]{0,12}(?:남겨|작성해|써)\s?주시면|(?:후기|리뷰)\s?(?:이벤트|작성\s?시)|별점\s?5점?\s?(?:부탁|주시)|(?:전|비포)\s?[\/·&]?\s?(?:후|애프터)|before\s?[&\/]?\s?after|전후\s?(?:사진|비교))/i,
      message: '후기 작성을 조건으로 한 안내나 전후 비교는 치료경험담·효과 오인 광고(의료법 제56조제2항제2호)와 맞닿을 수 있습니다.',
      suggestion: '후기 작성을 요청하지 말고 방문에 대한 감사 인사만 남기세요.',
      dropWith: ''
    },
    {
      id: 'M_PRICE', cat: LAW, sev: 'warn', fixable: false,
      label: '가격·비용 언급',
      re: /(가격|비용|금액|수가|\d[\d,]*\s?(?:원|만원|천원))/,
      message: '가격·비용 언급은 비급여 진료비용 할인·표시 관련 규정(의료법 제56조제2항제13호, 시행령 제23조)과 맞닿을 수 있어 확인이 필요합니다.',
      suggestion: '구체적 금액은 답글에 적지 말고 "병원으로 문의해 주세요"로 안내하는 편이 안전합니다.'
    },
    {
      id: 'M_EFFECT', cat: LAW, sev: 'warn', fixable: false,
      label: '효과·결과 언급',
      re: /(효과|결과|호전|개선|좋아지|나아지)/,
      message: '치료 효과·결과를 언급하면 효과를 오인하게 할 우려(의료법 제56조제2항제2호·제8호)가 있어 표현을 점검하세요.',
      suggestion: '"만족스러운 시간이 되셨다니 다행입니다"처럼 경험 중심으로 쓰면 안전합니다.'
    },

    /* ── 개인정보 ── */
    {
      id: 'P_PHONE', cat: PRIV, sev: 'block', fixable: true,
      label: '전화번호',
      re: /(?<![0-9])(?:0\d{1,2}[-.\s]?[\d*●Xx]{3,4}[-.\s]?[\d*●Xx]{4}|1[5-9]\d{2}[-.\s]?\d{4})(?![0-9])/,
      message: '전화번호는 개인정보입니다. 답글에 리뷰어·제3자의 번호를 적지 마세요.',
      suggestion: '"병원으로 직접 연락 주세요"처럼 번호 없이 안내하세요.',
      dropWith: ''
    },
    {
      id: 'P_EMAIL', cat: PRIV, sev: 'block', fixable: true,
      label: '이메일 주소',
      re: /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/,
      message: '이메일 주소는 개인정보입니다.',
      suggestion: '주소를 지우고 병원 공식 채널로 안내하세요.',
      dropWith: ''
    },
    {
      id: 'P_DOB', cat: PRIV, sev: 'block', fixable: true,
      label: '생년월일·주민번호',
      re: /((?:19|20)\d{2}\s?[.\-\/년]\s?\d{1,2}\s?[.\-\/월]\s?\d{1,2}\s?일?|\d{2}\s?년\s?생|(?<![0-9])\d{6}\s?-\s?[1-4]\d{6}(?![0-9])|(?:생일|생년월일)\s?(?:은|이|가)?\s?\d)/,
      message: '생년월일·주민등록번호는 개인정보(고유식별정보 포함)입니다.',
      suggestion: '해당 문장을 지우세요.',
      dropWith: GENERIC_THANKS
    },
    {
      id: 'P_DATE', cat: PRIV, sev: 'warn', fixable: true,
      label: '방문일 확인 표현',
      re: /(\d{1,2}\s?월\s?\d{1,2}\s?일|(?:지난|저번|그)\s?(?:주|달|번|날)\s?(?:에\s?)?(?:방문|내원|오셨|다녀)|\d{1,2}\/\d{1,2}\s?(?:에|일)?\s?(?:방문|내원))/,
      message: '특정 방문일을 다시 언급하면 진료 사실을 공개적으로 확인해 주는 셈이 될 수 있습니다.',
      suggestion: '"방문해 주셔서 감사합니다"처럼 일반 표현으로 바꾸세요.',
      dropWith: GENERIC_THANKS
    },
    {
      id: 'P_NAME', cat: PRIV, sev: 'block', fixable: true,
      label: '리뷰어 실명·닉네임',
      message: '리뷰어의 실명·닉네임을 호명하면 진료 사실이 특정인과 연결될 수 있습니다.',
      suggestion: '"고객님"으로 바꾸세요.',
      find: function (sentence, ctx) {
        var res = [];
        var m;
        NAME_RE.lastIndex = 0;
        while ((m = NAME_RE.exec(sentence))) {
          if (!isNotName(m[1] + m[2])) res.push({ index: m.index, match: m[0] });
        }
        MASKED_NAME_RE.lastIndex = 0;
        while ((m = MASKED_NAME_RE.exec(sentence))) res.push({ index: m.index, match: m[0] });
        LATIN_NAME_RE.lastIndex = 0;
        while ((m = LATIN_NAME_RE.exec(sentence))) res.push({ index: m.index, match: m[0] });
        var nre = nicknameRe(ctx);
        if (nre) {
          while ((m = nre.exec(sentence))) res.push({ index: m.index, match: m[0] });
        }
        return res;
      },
      fixToken: function (sentence, ctx) {
        var s = sentence.replace(NAME_RE, function (all, a, b) { return isNotName(a + b) ? all : GENERIC_NAME; });
        s = s.replace(MASKED_NAME_RE, GENERIC_NAME).replace(LATIN_NAME_RE, GENERIC_NAME);
        var nre = nicknameRe(ctx);
        if (nre) s = s.replace(nre, GENERIC_NAME);
        return s;
      },
      dropWith: ''
    },
    {
      id: 'P_MEDICAL', cat: PRIV, sev: 'block', fixable: true,
      label: '시술명·질환명 재확인',
      message: '리뷰어가 받은 시술명·질환명을 답글에서 다시 확인해 주면 진료 사실과 건강 관련 정보가 공개될 소지가 있습니다(개인정보 보호법 제23조 민감정보 취지).',
      suggestion: '"방문해 주신 소중한 의견 감사합니다"처럼 일반 표현으로 바꾸세요.',
      find: function (sentence) {
        var res = [];
        var m;
        MED_TERM_RE.lastIndex = 0;
        var terms = [];
        while ((m = MED_TERM_RE.exec(sentence))) terms.push({ index: m.index, match: m[0] });
        if (!terms.length) return res;
        var strong = CONFIRM_RE.test(sentence) || DOSE_RE.test(sentence);
        terms.forEach(function (t) {
          res.push({
            index: t.index,
            match: t.match,
            sev: strong ? 'block' : 'warn',
            message: strong
              ? '시술명·질환명과 "~하신/맞으신/~님/수치" 표현이 함께 있어 진료 사실을 재확인하는 문장으로 보입니다(개인정보 보호법 제23조 민감정보 취지).'
              : '구체적인 시술명·질환명을 답글에 쓰면 진료 내용이 공개될 소지가 있어 일반 표현이 더 안전합니다.'
          });
        });
        return res;
      },
      dropWith: GENERIC_THANKS
    }
  ];

  var RULE_BY_ID = {};
  RULES.forEach(function (r) { RULE_BY_ID[r.id] = r; });

  function escapeRe(s) { return String(s).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function nicknameRe(ctx) {
    if (ctx && ctx.allowNicknames) return null;
    var list = (ctx && ctx.nicknames) || [];
    var parts = list.map(function (n) { return String(n || '').trim(); }).filter(function (n) { return n.length >= 2; });
    if (!parts.length) return null;
    return new RegExp('(?:' + parts.map(escapeRe).join('|') + ')(?:\\s?님)?', 'g');
  }

  function matchAll(re, s) {
    var flags = re.flags.indexOf('g') >= 0 ? re.flags : re.flags + 'g';
    var r = new RegExp(re.source, flags);
    var out = [];
    var m;
    while ((m = r.exec(s))) {
      out.push({ index: m.index, match: m[0] });
      if (m[0].length === 0) r.lastIndex++;
    }
    return out;
  }

  function allowedNicks(ctx) {
    if (!ctx || !ctx.allowNicknames) return [];
    return (ctx.nicknames || []).map(function (n) { return String(n || '').trim(); }).filter(function (n) { return n.length >= 2; });
  }
  // 평가용: 허용 닉네임을 같은 길이의 비한글 문자로 가려 다른 규칙이 오탐하지 않게 한다(위치 보존).
  function maskAllowed(s, ctx) {
    allowedNicks(ctx).forEach(function (n) { s = s.split(n).join(new Array(n.length + 1).join('\uE000')); });
    return s;
  }
  // 수정용: 복원 가능한 자리표시자로 바꿨다가 되돌린다.
  function holdAllowed(s, ctx) {
    var list = allowedNicks(ctx);
    list.forEach(function (n, i) { s = s.split(n).join('\uE001' + i + '\uE002'); });
    return { text: s, restore: function (t) { list.forEach(function (n, i) { t = t.split('\uE001' + i + '\uE002').join(n); }); return t; } };
  }
  function looksLikeRealName(nick) {
    var n = String(nick || '').trim();
    return new RegExp('^[' + SURNAMES + '][가-힣]{1,2}$').test(n) && !isNotName(n);
  }

  function evalSentence(sentence, ctx) {
    sentence = maskAllowed(sentence, ctx);
    var found = [];
    RULES.forEach(function (rule) {
      var ms = rule.find ? rule.find(sentence, ctx) : matchAll(rule.re, sentence);
      ms.forEach(function (m) {
        found.push({
          ruleId: rule.id,
          category: rule.cat,
          severity: m.sev || rule.sev,
          label: rule.label,
          match: m.match,
          index: m.index,
          message: m.message || rule.message,
          suggestion: rule.suggestion,
          fixable: !!rule.fixable
        });
      });
    });
    return found;
  }

  /* ───────── 분석 ───────── */
  function analyze(text, opts) {
    var ctx = opts || {};
    var findings = [];
    splitSentences(text).forEach(function (s, si) {
      evalSentence(s.text, ctx).forEach(function (f) {
        f.start = s.start + f.index;
        f.end = f.start + f.match.length;
        f.sentenceIndex = si;
        delete f.index;
        findings.push(f);
      });
    });
    findings.sort(function (a, b) { return a.start - b.start; });
    var block = findings.filter(function (f) { return f.severity === 'block'; }).length;
    var warn = findings.length - block;
    return { findings: findings, blockCount: block, warnCount: warn, ok: block === 0, clean: findings.length === 0 };
  }

  /* ───────── 자동 수정 ───────── */
  function tidy(text) {
    var t = String(text)
      .replace(/[ \t]{2,}/g, ' ')
      .replace(/ +([,.!?])/g, '$1')
      .replace(/ *\n */g, '\n')
      .replace(/\n{3,}/g, '\n\n')
      .replace(/^\s+|\s+$/g, '');
    // 연속으로 같은 문장(일반화 문구 등) 제거
    var kept = [];
    var prev = null;
    splitSentences(t).forEach(function (s) {
      var key = s.text.trim();
      if (key && key === prev) return;
      kept.push(s.text);
      if (key) prev = key;
    });
    return kept.join('').replace(/^\s+|\s+$/g, '');
  }

  function fixOnce(text, ctx, changes) {
    var out = [];
    splitSentences(text).forEach(function (s) {
      var held = holdAllowed(s.text, ctx);
      var cur = held.text;
      var trailing = (cur.match(/\s*$/) || [''])[0];
      // 1) 토큰 단위 치환
      RULES.forEach(function (rule) {
        var next = cur;
        if (rule.fixToken) next = rule.fixToken(cur, ctx);
        else if (rule.fixes) rule.fixes.forEach(function (p) { next = next.replace(p[0], p[1]); });
        if (next !== cur) {
          changes.push({ ruleId: rule.id, kind: 'token', before: cur.trim(), after: next.trim() });
          cur = next;
        }
      });
      // 2) 남은 수정 가능 항목은 문장 단위로 교체
      var fs = evalSentence(cur, ctx).filter(function (f) { return f.fixable; });
      if (fs.length) {
        var rep = '';
        for (var i = 0; i < fs.length; i++) {
          var dw = RULE_BY_ID[fs[i].ruleId].dropWith;
          if (dw) { rep = dw; break; }
        }
        changes.push({ ruleId: fs[0].ruleId, kind: 'replace', before: cur.trim(), after: rep });
        cur = rep ? rep + (trailing.trim() === '' && trailing ? trailing : ' ') : (trailing.indexOf('\n') >= 0 ? trailing : '');
      }
      out.push(held.restore(cur));
    });
    return out.join('');
  }

  function fix(text, opts) {
    var ctx = opts || {};
    var changes = [];
    var cur = String(text == null ? '' : text);
    for (var i = 0; i < 4; i++) {
      var next = tidy(fixOnce(cur, ctx, changes));
      if (next === cur) break;
      cur = next;
      if (!analyze(cur, ctx).findings.some(function (f) { return f.fixable; })) break;
    }
    if (!cur.trim()) cur = GENERIC_THANKS;
    return { text: cur, changes: changes, report: analyze(cur, ctx) };
  }

  /* ───────── LLM 전송 전 마스킹 ───────── */
  function sanitizeForLLM(text, opts) {
    var ctx = opts || {};
    var s = String(text == null ? '' : text);
    s = s.replace(new RegExp(RULE_BY_ID.P_EMAIL.re.source, 'g'), '(이메일 삭제)');
    s = s.replace(new RegExp(RULE_BY_ID.P_PHONE.re.source, 'g'), '(전화번호 삭제)');
    s = s.replace(new RegExp(RULE_BY_ID.P_DOB.re.source, 'g'), '(날짜 삭제)');
    s = RULE_BY_ID.P_NAME.fixToken(s, ctx);
    return s;
  }

  /* ───────── 최종 게이트 (복사/삽입 직전) ───────── */
  function gate(text, opts) {
    var report = analyze(text, opts);
    var override = !!(opts && opts.override);
    return {
      report: report,
      allowed: !!String(text || '').trim() && (report.ok || override)
    };
  }

  return {
    GENERIC_THANKS: GENERIC_THANKS,
    GENERIC_RESULT: GENERIC_RESULT,
    GENERIC_NAME: GENERIC_NAME,
    RULES: RULES,
    splitSentences: splitSentences,
    analyze: analyze,
    fix: fix,
    gate: gate,
    sanitizeForLLM: sanitizeForLLM,
    looksLikeRealName: looksLikeRealName
  };
});
