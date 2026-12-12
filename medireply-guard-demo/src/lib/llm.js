/*
 * MediReply Guard — BYOK(OpenAI / Anthropic Claude) 클라이언트
 * - 사용자가 직접 입력한 API 키로, 브라우저에서 해당 사업자 API로만 직접 호출합니다.
 * - 리뷰 원문은 전송 전에 개인정보 마스킹(sanitizeForLLM)을 거칩니다.
 * - 모델명은 사용자가 설정 화면에서 바꿀 수 있습니다(기본값은 변경될 수 있음).
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else { root.MRG = root.MRG || {}; Object.assign(root.MRG, factory()); }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var ENDPOINTS = {
    openai: 'https://api.openai.com/v1/chat/completions',
    anthropic: 'https://api.anthropic.com/v1/messages'
  };
  /*
   * 기본 모델 ID (2026-12 확인)
   * - Anthropic: `claude-haiku-5-5` 는 Claude Haiku 5.5 의 정식 API ID 입니다.
   *   (날짜 접미사 없는 고정 ID. 상태 Active, 2026-10-07 출시, 2027-10-07 이전 은퇴 없음)
   *   구형 `claude-3-5-haiku-*` 는 2026-02-19 자로 이미 Retired 라 호출하면 404 가 납니다.
   * - OpenAI: `gpt-4o-mini` 는 2027-01-14 종료 예정(Deprecated)입니다. 그 전에
   *   `gpt-6-luna` 등으로 옮기려면 이 값(또는 설정 화면 모델명)을 바꾸세요.
   */
  var DEFAULT_MODELS = {
    openai: 'gpt-4o-mini',
    anthropic: 'claude-haiku-5-5'
  };
  var ANTHROPIC_VERSION = '2026-10-21';
  var TIMEOUT_MS = 30000;

  var TONE_GUIDE = {
    formal: '정중하고 차분한 원장/실장 말투(합쇼체). 과장 없이 담백하게.',
    friendly: '밝고 친근한 말투(해요체). 이모지는 0~1개만.',
    complaint: '불만 리뷰 대응. 먼저 진심으로 사과·공감하되 사실 관계를 단정하거나 반박하지 말 것. 자세한 확인은 병원으로 직접 연락해 달라고 오프라인 안내(전화번호는 적지 말 것). 개인정보 보호상 진료 내용은 공개 답글에서 말하기 어렵다고 양해를 구할 것.'
  };

  function buildSystemPrompt(o) {
    o = o || {};
    var tone = TONE_GUIDE[o.tone] ? o.tone : 'formal';
    var place = o.placeLabel || '병원';
    return [
      '당신은 한국 ' + place + '의 네이버 스마트플레이스 방문자 리뷰에 대한 사장님(원장/실장) 답글을 대신 초안으로 써 주는 도우미입니다.',
      '',
      '[톤] ' + TONE_GUIDE[tone],
      '',
      '[반드시 지킬 것 — 의료법·개인정보 가드레일]',
      '1. "최고, 최상, 유일, 1위, 100%, 무조건, 완치, 확실한 효과, 부작용 없음, 보장" 같은 단정·최상급·보장 표현을 쓰지 않는다.',
      '2. 다른 병원·의료인과의 비교, 할인·이벤트·무료·혜택·가격 언급, 후기 작성 유도를 하지 않는다.',
      '3. 리뷰어의 실명·닉네임·생년월일·전화번호를 쓰지 않고 항상 "고객님"이라고만 부른다.',
      '4. 리뷰에 나온 구체적 시술명·질환명·진단명·수치(유닛, cc, 회차, 방문 날짜 등)를 답글에서 되풀이하거나 재확인하지 않는다. 필요하면 "방문해 주신 소중한 의견 감사합니다"처럼 일반 표현만 쓴다.',
      '5. 치료 결과나 효과를 약속·암시하지 않는다. 개인차가 있음을 전제로 한다.',
      '',
      '[형식] 병원의 고정 인사말(오프닝)과 맺음말(클로징)은 별도로 붙으므로, 그 사이에 들어갈 "중간 본문"만 쓴다.',
      '인사("안녕하세요")·리뷰어 호칭·서명·맺음 인사 없이, 리뷰 내용에 맞춘 정확히 2~3문장(' + (o.maxChars || 220) + '자 이내)만 출력한다. 따옴표·제목·설명·마크다운 금지.'
    ].join('\n');
  }

  function buildUserPrompt(o) {
    o = o || {};
    var rating = parseInt(o.rating, 10);
    return [
      '별점: ' + (rating >= 1 && rating <= 5 ? rating + '점 / 5점' : '알 수 없음'),
      '리뷰 내용(개인정보 마스킹됨):',
      '"""',
      String(o.review || '').slice(0, 2000),
      '"""',
      '',
      '위 리뷰에 대한 답글 초안을 작성해 주세요.'
    ].join('\n');
  }

  function buildRequest(settings, system, user) {
    var provider = settings.provider;
    var model = (provider === 'openai' ? settings.openaiModel : settings.anthropicModel) || DEFAULT_MODELS[provider];
    if (provider === 'openai') {
      return {
        url: ENDPOINTS.openai,
        init: {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: 'Bearer ' + String(settings.openaiKey || '').trim()
          },
          body: JSON.stringify({
            model: model,
            temperature: 0.7,
            max_tokens: 600,
            messages: [
              { role: 'system', content: system },
              { role: 'user', content: user }
            ]
          })
        }
      };
    }
    if (provider === 'anthropic') {
      return {
        url: ENDPOINTS.anthropic,
        init: {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'x-api-key': String(settings.anthropicKey || '').trim(),
            'anthropic-version': ANTHROPIC_VERSION,
            'anthropic-dangerous-direct-browser-access': 'true'
          },
          body: JSON.stringify({
            model: model,
            // Claude 5 세대는 adaptive thinking 이 기본이라 thinking 블록이 max_tokens 를 함께 씁니다.
            // 짧은 답글이라도 본문이 잘리지 않도록 여유를 둡니다(thinking 블록은 파싱에서 제외).
            max_tokens: 1500,
            // temperature·top_p·top_k 는 보내지 않습니다(2026-10-21 부터 400 오류, 모델도 기본값만 허용).
            system: system,
            messages: [{ role: 'user', content: user }]
          })
        }
      };
    }
    throw new LLMError('config', '지원하지 않는 AI 제공자입니다.');
  }

  function LLMError(code, message, status) {
    this.name = 'LLMError';
    this.code = code;
    this.message = message;
    this.status = status;
  }
  LLMError.prototype = Object.create(Error.prototype);

  function parseResponse(provider, json) {
    var text = '';
    if (provider === 'openai') {
      var c = json && json.choices && json.choices[0];
      text = c && c.message && c.message.content;
    } else if (provider === 'anthropic') {
      var parts = (json && json.content) || [];
      text = parts.filter(function (p) { return p && p.type === 'text'; }).map(function (p) { return p.text; }).join('');
    }
    return cleanOutput(text);
  }

  function cleanOutput(text) {
    var t = String(text || '').trim();
    t = t.replace(/^```[a-z]*\n?/, '').replace(/```$/, '').trim();
    t = t.replace(/^["“”'`]+|["“”'`]+$/g, '').trim();
    t = t.replace(/\*\*(.+?)\*\*/g, '$1').replace(/^#+\s*/gm, '');
    return t;
  }

  function httpErrorMessage(status, provider) {
    var who = provider === 'openai' ? 'OpenAI' : 'Anthropic';
    if (status === 401 || status === 403) return who + ' API 키가 올바르지 않거나 권한이 없습니다. 설정에서 키를 확인해 주세요.';
    if (status === 404) return '모델명을 찾을 수 없습니다. 설정에서 모델명을 확인해 주세요.';
    if (status === 429) return who + ' 사용 한도 또는 요청 속도 제한에 걸렸습니다. 잠시 후 다시 시도해 주세요.';
    if (status >= 500) return who + ' 서버에 일시적인 문제가 있습니다. 잠시 후 다시 시도해 주세요.';
    return who + ' 요청이 실패했습니다 (HTTP ' + status + ').';
  }

  function hasKey(settings) {
    if (settings.provider === 'openai') return !!String(settings.openaiKey || '').trim();
    if (settings.provider === 'anthropic') return !!String(settings.anthropicKey || '').trim();
    return false;
  }

  /**
   * @param {object} settings  { provider, openaiKey, anthropicKey, openaiModel, anthropicModel }
   * @param {object} params    { review(마스킹 완료), rating, tone, placeLabel, signature }
   * @param {function} [fetchImpl]
   */
  function callLLM(settings, params, fetchImpl) {
    var f = fetchImpl || (typeof fetch !== 'undefined' ? fetch.bind(typeof self !== 'undefined' ? self : undefined) : null);
    if (!f) return Promise.reject(new LLMError('env', 'fetch를 사용할 수 없는 환경입니다.'));
    if (!hasKey(settings)) return Promise.reject(new LLMError('nokey', 'API 키가 설정되지 않았습니다.'));

    var req = buildRequest(settings, buildSystemPrompt(params), buildUserPrompt(params));
    var ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, TIMEOUT_MS) : null;
    if (ctrl) req.init.signal = ctrl.signal;

    return f(req.url, req.init).then(function (res) {
      if (!res.ok) throw new LLMError('http', httpErrorMessage(res.status, settings.provider), res.status);
      return res.json();
    }).then(function (json) {
      var text = parseResponse(settings.provider, json);
      if (!text) throw new LLMError('empty', 'AI가 빈 응답을 반환했습니다. 다시 시도해 주세요.');
      return text;
    }).catch(function (e) {
      if (e instanceof LLMError) throw e;
      if (e && e.name === 'AbortError') throw new LLMError('timeout', '응답 시간이 초과되었습니다(30초). 다시 시도해 주세요.');
      throw new LLMError('network', '네트워크 오류로 AI에 연결하지 못했습니다.');
    }).then(function (v) { if (timer) clearTimeout(timer); return v; }, function (e) { if (timer) clearTimeout(timer); throw e; });
  }

  return {
    ENDPOINTS: ENDPOINTS,
    DEFAULT_MODELS: DEFAULT_MODELS,
    LLMError: LLMError,
    buildSystemPrompt: buildSystemPrompt,
    buildUserPrompt: buildUserPrompt,
    buildRequest: buildRequest,
    parseResponse: parseResponse,
    hasKey: hasKey,
    callLLM: callLLM,
    _cleanOutput: cleanOutput
  };
});
