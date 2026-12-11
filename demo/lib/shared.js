/*
 * Shared logic: request building, response normalisation, term matching.
 *
 * The server's `POST /v1/mfds/compliance-check` 200 body is now known exactly
 * (captured from the live service on 2026-12-12; fixtures live in tests/fixtures):
 *
 * {
 *   ok: true, tool: "mfds.compliance_check",
 *   data: {
 *     report: { products_checked, verdict_counts, checked_at, regulation_reference,
 *               table_coverage, licence, source_urls, limits_note, matching_note },
 *     results: [{
 *       product_name, brand, url, reference_id,
 *       verdict: "prohibited" | "restricted" | "no_restriction_found" | "no_ingredients_provided",
 *       ingredients_count, matched_count, coverage_pct,
 *       prohibited_count, restricted_count, allergen_count,
 *       prohibited_ingredients:  [Flag],      // MFDS Annex 1
 *       restricted_ingredients:  [Flag],      // MFDS Annex 2
 *       fragrance_allergens:     [Flag],      // labelling allergens
 *       by_section: { "< Annex 2 section >": n },
 *       unmatched_count, unmatched_ingredients: [string],
 *       regulation_reference, checked_at, ingredient_list
 *     }],
 *     legal_basis: [{ key, instrument, instrument_en, issuer, parent_act, provisions{...},
 *                     table_edition, current_notice, table_is_current, source_urls }],
 *     sourceErrors: [{ source, kind, severity: "warning"|"error", message, retryable, ... }]
 *   },
 *   meta: { request_id, elapsed_ms, units, units_label, tool, version }
 * }
 *
 * Flag = { ingredient, matched_inci, name_ko, type: "prohibited"|"restricted"|"allergen",
 *          section, limit, note, cas: [string], reference, legal_basis{...} }
 *
 * readEnvelope() reads that shape field by field. Anything it cannot positively
 * recognise falls through to a tolerant reader, and if that cannot recognise either
 * findings or an explicit "nothing found" signal, status is "unknown" and the UI says
 * so instead of showing a clean result. The extension never shows a false all-clear.
 */
(function (root) {
  'use strict';
  var K = (root.KBIS = root.KBIS || {});

  K.API_BASE = 'https://regulatory-data-api.onrender.com';
  K.ENDPOINT = '/v1/mfds/compliance-check';
  K.MAX_CHARS = 20000;
  K.MIN_CHARS = 3;

  K.SEVERITY = {
    banned: { rank: 0, label: 'Prohibited', blurb: 'Listed as not permitted in cosmetics (MFDS Annex 1).' },
    restricted: { rank: 1, label: 'Restricted', blurb: 'Permitted only within the stated limit or condition (MFDS Annex 2).' },
    allergen: { rank: 2, label: 'Allergen', blurb: 'Must be declared on the label; this is not a use ban.' },
    flagged: { rank: 3, label: 'Flagged', blurb: 'Matched a rule in the server response; see details.' }
  };
  var SEV_ORDER = ['banned', 'restricted', 'allergen', 'flagged'];

  /* ---------- request ---------- */

  K.prepareText = function (raw) {
    var t = String(raw == null ? '' : raw)
      .replace(/ /g, ' ')
      .replace(/\r/g, '')
      .replace(/[\t ]+/g, ' ')
      .replace(/^\s*(full\s+)?(ingredients?|inci)\s*[:：\-]\s*/i, '')
      .replace(/^\s*(전성분|성분)\s*[:：\-]?\s*/, '')
      .replace(/\n{3,}/g, '\n\n')
      .trim();
    var truncated = t.length > K.MAX_CHARS;
    if (truncated) t = t.slice(0, K.MAX_CHARS);
    return { text: t, truncated: truncated };
  };

  // MfdsRequest has additionalProperties:false -> send only declared fields.
  K.buildRequestBody = function (text) {
    return { inciText: text, includeIngredientList: true };
  };

  /* ---------- helpers ---------- */

  function str(v) {
    return typeof v === 'string' ? v.trim() : '';
  }
  function arr(v) {
    return Array.isArray(v) ? v : [];
  }
  function isObj(v) {
    return v !== null && typeof v === 'object' && !Array.isArray(v);
  }
  function clip(s, n) {
    s = String(s || '').trim();
    return s.length > n ? s.slice(0, n - 3) + '...' : s;
  }
  function pushUnique(list, value) {
    var v = str(value);
    if (v && list.indexOf(v) === -1) list.push(v);
  }

  /* ---------- exact reader for the live schema ---------- */

  var FLAG_LISTS = [
    ['prohibited_ingredients', 'banned'],
    ['restricted_ingredients', 'restricted'],
    ['fragrance_allergens', 'allergen']
  ];

  function flagDetails(flag) {
    var out = [];
    var limit = str(flag.limit);
    if (limit) out.push('Limit: ' + clip(limit, 120));
    var section = str(flag.section);
    if (section) out.push('Section: ' + clip(section, 80));
    var reference = str(flag.reference);
    var basis = isObj(flag.legal_basis) ? flag.legal_basis : {};
    var parentAct = str(basis.parent_act);
    if (reference) out.push('Reference: ' + reference + (parentAct ? ' (' + parentAct + ')' : ''));
    var cas = arr(flag.cas).map(str).filter(Boolean);
    if (cas.length) out.push('CAS: ' + cas.join(', '));
    var note = str(flag.note);
    if (note) out.push('Note: ' + clip(note, 200));
    return out.slice(0, 5);
  }

  function flagTerms(flag) {
    var terms = [];
    pushUnique(terms, flag.ingredient);
    pushUnique(terms, flag.matched_inci);
    pushUnique(terms, flag.name_ko);
    // dedupe case-insensitively, keeping the first spelling
    var seen = {};
    return terms.filter(function (t) {
      var k = t.toLowerCase();
      if (seen[k]) return false;
      seen[k] = true;
      return t.length >= 2;
    });
  }

  function itemFromFlag(flag, severity) {
    var terms = flagTerms(flag);
    if (!terms.length) return null;
    return { name: terms[0], severity: severity, terms: terms, details: flagDetails(flag) };
  }

  function readRow(row) {
    var items = [];
    FLAG_LISTS.forEach(function (pair) {
      arr(row[pair[0]]).forEach(function (flag) {
        if (!isObj(flag)) return;
        var item = itemFromFlag(flag, pair[1]);
        if (item) items.push(item);
      });
    });
    return items;
  }

  function readCoverage(row) {
    var total = typeof row.ingredients_count === 'number' ? row.ingredients_count : null;
    var unmatched = arr(row.unmatched_ingredients).map(str).filter(Boolean);
    if (total === null && !unmatched.length) return null;
    return {
      ingredients: total,
      unmatchedCount: typeof row.unmatched_count === 'number' ? row.unmatched_count : unmatched.length,
      unmatched: unmatched.slice(0, 40),
      bySection: isObj(row.by_section) ? row.by_section : {}
    };
  }

  function readCaveats(data) {
    var out = [];
    arr(data.sourceErrors).forEach(function (e) {
      if (!isObj(e)) return;
      var message = str(e.message);
      if (!message) return;
      out.push({
        severity: str(e.severity) === 'error' ? 'error' : 'warning',
        kind: str(e.kind),
        source: str(e.source),
        message: message
      });
    });
    return out;
  }

  function readLegalBasis(data) {
    var out = [];
    arr(data.legal_basis).forEach(function (b) {
      if (!isObj(b)) return;
      var instrument = str(b.instrument_en) || str(b.instrument);
      if (!instrument) return;
      var provisions = [];
      if (isObj(b.provisions)) {
        Object.keys(b.provisions).forEach(function (k) { provisions.push(k); });
      }
      out.push({
        instrument: instrument,
        instrumentKo: str(b.instrument),
        issuer: str(b.issuer),
        parentAct: str(b.parent_act),
        provisions: provisions,
        edition: str(b.table_edition),
        notice: isObj(b.current_notice) ? str(b.current_notice.notice) : '',
        noticeUrl: isObj(b.current_notice) ? str(b.current_notice.url) : '',
        isCurrent: typeof b.table_is_current === 'boolean' ? b.table_is_current : null
      });
    });
    return out;
  }

  var LIVE_VERDICTS = ['prohibited', 'restricted', 'no_restriction_found', 'no_ingredients_provided'];

  // A row of the live schema always carries the three flag lists or a known verdict.
  function looksLikeLiveRow(row) {
    if (!isObj(row)) return false;
    if ('prohibited_ingredients' in row || 'restricted_ingredients' in row || 'fragrance_allergens' in row) return true;
    return LIVE_VERDICTS.indexOf(str(row.verdict)) !== -1;
  }

  // Returns a model when the payload is the live envelope, otherwise null.
  function readEnvelope(envelope) {
    if (!isObj(envelope)) return null;
    var data = envelope.data;
    if (!isObj(data)) return null;
    var rows = data.results;
    if (!Array.isArray(rows) || !rows.length) return null;
    if (!rows.some(looksLikeLiveRow)) return null;

    var items = [];
    var counts = { banned: 0, restricted: 0, allergen: 0, flagged: 0 };
    var verdicts = [];
    var coverage = null;
    var flaggedRowsMissingItems = 0;

    rows.forEach(function (row) {
      if (!isObj(row)) return;
      var verdict = str(row.verdict);
      if (verdict) verdicts.push(verdict);
      var rowItems = readRow(row);
      if (!rowItems.length && (verdict === 'prohibited' || verdict === 'restricted')) {
        // The row claims a flag but carries no flag object: refuse to guess.
        flaggedRowsMissingItems++;
      }
      rowItems.forEach(function (it) {
        var key = it.terms[0].toLowerCase() + '|' + it.severity;
        var existing = null;
        for (var i = 0; i < items.length; i++) {
          if (items[i].terms[0].toLowerCase() + '|' + items[i].severity === key) { existing = items[i]; break; }
        }
        if (existing) {
          it.terms.forEach(function (term) { pushUnique(existing.terms, term); });
          it.details.forEach(function (d) { pushUnique(existing.details, d); });
        } else {
          items.push(it);
        }
      });
      var cov = readCoverage(row);
      if (cov) {
        if (!coverage) coverage = { ingredients: 0, unmatchedCount: 0, unmatched: [], bySection: {} };
        if (typeof cov.ingredients === 'number') coverage.ingredients += cov.ingredients;
        coverage.unmatchedCount += cov.unmatchedCount;
        cov.unmatched.forEach(function (u) { pushUnique(coverage.unmatched, u); });
        Object.keys(cov.bySection).forEach(function (k) {
          coverage.bySection[k] = (coverage.bySection[k] || 0) + cov.bySection[k];
        });
      }
    });

    items.sort(function (a, b) {
      return K.SEVERITY[a.severity].rank - K.SEVERITY[b.severity].rank || a.name.localeCompare(b.name);
    });
    items.forEach(function (i) { counts[i.severity]++; });

    var status;
    if (items.length) status = 'flagged';
    else if (flaggedRowsMissingItems) status = 'unknown';
    else if (verdicts.length && verdicts.every(function (v) { return v === 'no_ingredients_provided'; })) status = 'empty';
    else if (verdicts.length && verdicts.every(function (v) {
      return v === 'no_restriction_found' || v === 'compliant' || v === 'clear';
    })) status = 'clear';
    else status = 'unknown';

    var report = isObj(data.report) ? data.report : {};
    var meta = isObj(envelope.meta) ? envelope.meta : {};
    var firstRow = isObj(rows[0]) ? rows[0] : {};

    return {
      status: status,
      verdict: verdicts.length === 1 ? verdicts[0] : (verdicts[0] || ''),
      items: items,
      counts: counts,
      coverage: coverage,
      unmatchedCount: coverage ? coverage.unmatchedCount : null,
      caveats: readCaveats(data),
      legalBasis: readLegalBasis(data),
      source: {
        regulation: str(report.regulation_reference) || str(firstRow.regulation_reference),
        checkedAt: str(report.checked_at) || str(firstRow.checked_at),
        licence: str(report.licence)
      },
      requestId: str(meta.request_id),
      elapsedMs: typeof meta.elapsed_ms === 'number' ? meta.elapsed_ms : null,
      truncated: false,
      raw: ''
    };
  }

  /* ---------- tolerant fallback (unknown shapes, fails safe) ---------- */

  var NAME_KEYS = [
    'ingredient', 'ingredient_name', 'ingredientName', 'inci_name', 'inciName', 'inci',
    'name', 'name_en', 'name_ko', 'korean_name', 'matched_name', 'matchedName',
    'matched', 'input', 'query', 'term', 'substance'
  ];
  var CAT_KEYS = [
    'annex', 'list', 'table', 'category', 'type', 'status', 'classification', 'rule',
    'rule_type', 'ruleType', 'result', 'verdict', 'level', 'severity', 'flag', 'kind'
  ];
  var DETAIL_KEYS = [
    'limit', 'max_concentration', 'maxConcentration', 'max', 'concentration', 'condition',
    'conditions', 'restriction', 'restrictions', 'usage_limit', 'warning', 'reason',
    'note', 'notes', 'description', 'message', 'cas', 'cas_no', 'casNo', 'section', 'reference'
  ];
  var PROV_KEYS = [
    'notice', 'notice_no', 'noticeNo', 'regulation', 'regulation_reference', 'rule_table', 'ruleTable',
    'table_version', 'tableVersion', 'rule_version', 'source', 'as_of', 'asOf',
    'effective_date', 'effectiveDate', 'checked_at'
  ];

  var RE_BANNED = /annex\s*[:_-]?\s*(1|i)(?![0-9a-z])|prohibit|banned|forbidden|not\s+(be\s+)?(used|allowed|permitted)|금지|사용할\s*수\s*없/i;
  var RE_RESTRICTED = /annex\s*[:_-]?\s*(2|ii)(?![0-9a-z])|restrict|conditional|제한/i;
  var RE_ALLERGEN = /allerg|알레르기|sensiti[sz]/i;
  var RE_GENERIC_CTX = /finding|flag|violation|issue|warning|alert|hit/i;
  var RE_ROW_KEY = /finding|flag|violation|match|issue|result|prohibit|restrict|banned|allerg|ingredient|warning|alert/i;
  var RE_OK = /^(ok|pass|passed|clear|none|allowed|permitted|compliant|safe|no|false|n\/a|-|)$/i;
  var RE_EVID_KEY = /flag|violation|finding|issue|prohibit|restrict|banned|allerg|hit/i;
  var RE_CLEAN_BOOL = /^(compliant|passed|pass|clean|all_?clear|safe)$/i;

  function isPrimitive(v) {
    return v !== null && v !== undefined && typeof v !== 'object';
  }

  function sevFromText(s) {
    if (RE_BANNED.test(s)) return 'banned';
    if (RE_RESTRICTED.test(s)) return 'restricted';
    if (RE_ALLERGEN.test(s)) return 'allergen';
    return null;
  }

  function sevFromKey(key, allowGeneric) {
    if (!key) return null;
    var s = sevFromText(key);
    if (s) return s;
    if (allowGeneric && RE_GENERIC_CTX.test(key)) return 'flagged';
    return null;
  }

  function classifyNode(node) {
    var vals = [];
    CAT_KEYS.forEach(function (k) {
      if (isPrimitive(node[k])) vals.push([k, String(node[k])]);
    });
    if (!vals.length) return null;
    var joined = vals.map(function (p) { return p[0] + ':' + p[1]; }).join(' | ');
    var s = sevFromText(joined);
    if (s) return s;
    var allOk = vals.every(function (p) { return RE_OK.test(p[1].trim()); });
    return allOk ? 'ok' : 'flagged';
  }

  function collectNames(node) {
    var out = [];
    NAME_KEYS.forEach(function (k) {
      var v = node[k];
      if (typeof v === 'string') {
        v = v.trim();
        if (v.length >= 2 && v.length <= 80 && out.indexOf(v) === -1) out.push(v);
      }
    });
    return out;
  }

  function collectDetails(node) {
    var out = [];
    DETAIL_KEYS.forEach(function (k) {
      var v = node[k];
      if (Array.isArray(v) && v.every(isPrimitive)) v = v.join('; ');
      if (isPrimitive(v) && String(v).trim() !== '') {
        var txt = String(v).trim();
        if (txt.length > 200) txt = txt.slice(0, 197) + '...';
        out.push(k.replace(/[_-]+/g, ' ').replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase() + ': ' + txt);
      }
    });
    return out.slice(0, 5);
  }

  function isContainer(node) {
    return Object.keys(node).some(function (k) {
      var v = node[k];
      return RE_ROW_KEY.test(k) && Array.isArray(v) && v.length && v[0] !== null && typeof v[0] === 'object';
    });
  }

  function addItem(out, names, sev, details) {
    if (!names.length) return;
    var key = names[0].toLowerCase() + '|' + sev;
    var existing = out.map[key];
    if (existing) {
      names.forEach(function (n) { if (existing.terms.indexOf(n) === -1) existing.terms.push(n); });
      (details || []).forEach(function (d) { if (existing.details.indexOf(d) === -1) existing.details.push(d); });
      return;
    }
    var item = { name: names[0], severity: sev, terms: names.slice(), details: (details || []).slice() };
    out.map[key] = item;
    out.list.push(item);
  }

  function visit(node, ctxKey, depth, out) {
    if (node === null || typeof node !== 'object' || depth > 10) return;

    if (Array.isArray(node)) {
      if (node.length && node.every(function (x) { return typeof x === 'string'; })) {
        var sevList = sevFromKey(ctxKey, false);
        if (sevList) {
          node.forEach(function (n) {
            if (n.trim().length >= 2) addItem(out, [n.trim()], sevList, []);
          });
        }
        return;
      }
      node.forEach(function (x) { visit(x, ctxKey, depth + 1, out); });
      return;
    }

    if (!isContainer(node)) {
      var names = collectNames(node);
      if (names.length) {
        var sev = classifyNode(node);
        if (sev === null) sev = sevFromKey(ctxKey, true);
        if (sev && sev !== 'ok') addItem(out, names, sev, collectDetails(node));
      }
    }
    Object.keys(node).forEach(function (k) {
      if (node[k] !== null && typeof node[k] === 'object') visit(node[k], k, depth + 1, out);
    });
  }

  function evidence(node, depth, acc) {
    if (node === null || typeof node !== 'object' || depth > 10) return;
    if (Array.isArray(node)) {
      node.forEach(function (x) { evidence(x, depth + 1, acc); });
      return;
    }
    Object.keys(node).forEach(function (k) {
      var v = node[k];
      if (RE_EVID_KEY.test(k)) {
        if (typeof v === 'number') { if (v === 0) acc.zero++; else acc.nonzero++; }
        else if (Array.isArray(v)) { if (v.length === 0) acc.zero++; else acc.nonzero++; }
      }
      if (RE_CLEAN_BOOL.test(k) && typeof v === 'boolean') { if (v) acc.zero++; else acc.nonzero++; }
      if (v !== null && typeof v === 'object') evidence(v, depth + 1, acc);
    });
  }

  function collectProvenance(data, meta) {
    var out = [];
    function scan(obj, depth) {
      if (!obj || typeof obj !== 'object' || Array.isArray(obj) || depth > 2) return;
      Object.keys(obj).forEach(function (k) {
        var v = obj[k];
        if (PROV_KEYS.indexOf(k) !== -1 && isPrimitive(v) && String(v).trim()) {
          out.push(k.replace(/[_-]+/g, ' ') + ': ' + String(v).slice(0, 120));
        } else if (v && typeof v === 'object' && !Array.isArray(v)) {
          scan(v, depth + 1);
        }
      });
    }
    scan(data, 0);
    return out.slice(0, 4);
  }

  function readGenerically(envelope) {
    var data = envelope && typeof envelope.data === 'object' && envelope.data ? envelope.data : {};
    var meta = (envelope && envelope.meta) || {};
    var out = { map: {}, list: [] };
    visit(data, '', 0, out);

    var items = out.list.sort(function (a, b) {
      return K.SEVERITY[a.severity].rank - K.SEVERITY[b.severity].rank || a.name.localeCompare(b.name);
    });
    var counts = { banned: 0, restricted: 0, allergen: 0, flagged: 0 };
    items.forEach(function (i) { counts[i.severity]++; });

    var status;
    if (items.length) {
      status = 'flagged';
    } else {
      var acc = { zero: 0, nonzero: 0 };
      evidence(data, 0, acc);
      status = acc.zero > 0 && acc.nonzero === 0 ? 'clear' : 'unknown';
    }
    return {
      status: status,
      verdict: '',
      items: items,
      counts: counts,
      coverage: null,
      unmatchedCount: null,
      caveats: [],
      legalBasis: [],
      source: { regulation: '', checkedAt: '', licence: '' },
      provenance: collectProvenance(data, meta),
      requestId: meta.request_id || '',
      elapsedMs: typeof meta.elapsed_ms === 'number' ? meta.elapsed_ms : null,
      truncated: false,
      raw: ''
    };
  }

  K.normalizeResponse = function (envelope) {
    return readEnvelope(envelope) || readGenerically(envelope);
  };

  /* ---------- term matching / highlighting ---------- */

  function escapeRe(s) {
    // With the `u` flag, escaping "-" or "/" outside a class is a SyntaxError, so only escape real metacharacters.
    return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  K.buildTermMap = function (items) {
    var map = {};
    (items || []).forEach(function (it) {
      it.terms.forEach(function (t) {
        var key = t.toLowerCase().replace(/\s+/g, ' ').trim();
        if (key.length < 2) return;
        if (!map[key] || K.SEVERITY[it.severity].rank < K.SEVERITY[map[key]].rank) map[key] = it.severity;
      });
    });
    return map;
  };

  K.buildTermRegex = function (map) {
    var terms = Object.keys(map).sort(function (a, b) { return b.length - a.length; }).slice(0, 400);
    if (!terms.length) return null;
    var parts = terms.map(function (t) {
      var body = t.split(' ').map(escapeRe).join('\\s+');
      return /^[\x00-\x7F]+$/.test(t) ? '(?<![A-Za-z0-9])' + body + '(?![A-Za-z0-9])' : body;
    });
    return new RegExp('(?:' + parts.join('|') + ')', 'giu');
  };

  K.splitByTerms = function (text, items) {
    var map = K.buildTermMap(items);
    var re = K.buildTermRegex(map);
    if (!re) return [{ text: text, severity: null }];
    var segs = [];
    var last = 0;
    var m;
    while ((m = re.exec(text))) {
      if (m[0].length === 0) { re.lastIndex++; continue; }
      if (m.index > last) segs.push({ text: text.slice(last, m.index), severity: null });
      segs.push({ text: m[0], severity: map[m[0].toLowerCase().replace(/\s+/g, ' ')] || 'flagged' });
      last = m.index + m[0].length;
    }
    if (last < text.length) segs.push({ text: text.slice(last), severity: null });
    return segs;
  };

  K.SEV_ORDER = SEV_ORDER;

  if (typeof module !== 'undefined' && module.exports) module.exports = K;
})(globalThis);
