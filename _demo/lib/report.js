/* Shared DOM renderer for the English report (popup + on-page panel). Text only via textContent. */
(function (root) {
  'use strict';
  var K = (root.KBIS = root.KBIS || {});

  K.REPORT_CSS = `
.kbis-report{font:13px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1f2933}
.kbis-report *{box-sizing:border-box}
.kbis-summary{border-radius:8px;padding:10px 12px;margin:0 0 10px;border:1px solid transparent}
.kbis-sum-flagged{background:#fdecea;border-color:#f2b8b5}
.kbis-sum-clear{background:#e6f4ea;border-color:#b7dfc4}
.kbis-sum-empty{background:#eef1f4;border-color:#d3dae0}
.kbis-sum-unknown{background:#fff4d6;border-color:#f0d58a}
.kbis-sum-title{font-weight:700;font-size:14px}
.kbis-sum-text{margin-top:4px}
.kbis-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.kbis-chip{display:inline-block;padding:2px 8px;border-radius:999px;font-weight:600;font-size:12px}
.kbis-banned{background:#b3261e;color:#fff}
.kbis-restricted{background:#f5b301;color:#3b2a00}
.kbis-allergen{background:#6f4fc2;color:#fff}
.kbis-flagged{background:#546e7a;color:#fff}
.kbis-caveat{border-radius:8px;padding:8px 10px;margin:0 0 10px;font-size:12.5px;border:1px solid}
.kbis-caveat-warning{background:#fff8e6;border-color:#eccf8a;color:#5c4400}
.kbis-caveat-error{background:#fdf0ef;border-color:#e7b3ae;color:#7a201a}
.kbis-caveat b{display:block;margin-bottom:2px}
.kbis-group{margin:10px 0}
.kbis-group-head{font-weight:700;margin-bottom:2px}
.kbis-group-blurb{color:#52606d;font-size:12px;margin-bottom:6px}
.kbis-item{border-left:4px solid #546e7a;background:#f7f9fa;border-radius:4px;padding:6px 8px;margin:0 0 6px}
.kbis-item.kbis-banned{border-left-color:#b3261e;background:#fdf3f2;color:#1f2933}
.kbis-item.kbis-restricted{border-left-color:#f5b301;background:#fffaeb;color:#1f2933}
.kbis-item.kbis-allergen{border-left-color:#6f4fc2;background:#f5f1fd;color:#1f2933}
.kbis-item.kbis-flagged{border-left-color:#546e7a;background:#f7f9fa;color:#1f2933}
.kbis-item-name{font-weight:600;word-break:break-word}
.kbis-item-detail{color:#52606d;font-size:12px;word-break:break-word}
.kbis-coverage{color:#3e4c59;font-size:12px;margin:10px 0 0;border-top:1px solid #e4e7eb;padding-top:8px}
.kbis-meta{color:#52606d;font-size:12px;margin-top:6px}
.kbis-note{color:#7a4b00;font-size:12px;margin-top:6px}
.kbis-disclaimer{color:#52606d;font-size:11.5px;margin-top:10px;border-top:1px solid #e4e7eb;padding-top:8px}
.kbis-raw summary,.kbis-fold summary{cursor:pointer;color:#0f766e;font-size:12px;margin-top:8px}
.kbis-raw pre{max-height:220px;overflow:auto;background:#f0f4f8;border-radius:6px;padding:8px;font:11px/1.4 ui-monospace,Menlo,Consolas,monospace;white-space:pre-wrap;word-break:break-word}
.kbis-fold ul{margin:4px 0 0 16px;padding:0;color:#3e4c59;font-size:12px}
.kbis-fold li{word-break:break-word}
.kbis-preview{white-space:pre-wrap;word-break:break-word;background:#fff;border:1px solid #d9dee3;border-radius:6px;padding:8px;margin:0 0 10px;max-height:160px;overflow:auto;font-size:12.5px}
.kbis-preview mark{color:inherit;border-radius:2px;padding:0 1px}
.kbis-preview mark.kbis-banned{background:#f8c9c6;border-bottom:2px solid #b3261e}
.kbis-preview mark.kbis-restricted{background:#ffe9a8;border-bottom:2px solid #f5b301}
.kbis-preview mark.kbis-allergen{background:#e2d8f7;border-bottom:2px solid #6f4fc2}
.kbis-preview mark.kbis-flagged{background:#dfe6ea;border-bottom:2px solid #546e7a}
`;

  function h(doc, tag, cls, text) {
    var e = doc.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  function plural(n, one, many) {
    return n + ' ' + (n === 1 ? one : (many || one + 's'));
  }

  function joinList(parts) {
    if (parts.length <= 1) return parts.join('');
    if (parts.length === 2) return parts[0] + ' and ' + parts[1];
    return parts.slice(0, -1).join(', ') + ', and ' + parts[parts.length - 1];
  }

  function foldList(doc, label, values) {
    if (!values || !values.length) return null;
    var det = h(doc, 'details', 'kbis-fold');
    det.appendChild(h(doc, 'summary', null, label));
    var ul = h(doc, 'ul');
    values.forEach(function (v) { ul.appendChild(h(doc, 'li', null, v)); });
    det.appendChild(ul);
    return det;
  }

  function summaryBox(doc, model) {
    var sum = h(doc, 'div', 'kbis-summary kbis-sum-' + (model.status || 'unknown'));

    if (model.status === 'flagged') {
      var n = model.items.length;
      sum.appendChild(h(doc, 'div', 'kbis-sum-title', plural(n, 'ingredient') + ' flagged'));
      var chips = h(doc, 'div', 'kbis-chips');
      K.SEV_ORDER.forEach(function (s) {
        if (model.counts[s]) chips.appendChild(h(doc, 'span', 'kbis-chip kbis-' + s, K.SEVERITY[s].label + ' ' + model.counts[s]));
      });
      sum.appendChild(chips);
      var lead = [];
      if (model.counts.banned) lead.push('a prohibited ingredient (Annex 1)');
      if (model.counts.restricted) lead.push('a restricted ingredient (Annex 2)');
      if (model.counts.allergen) lead.push('a fragrance allergen that must be declared on the label');
      if (lead.length) {
        sum.appendChild(h(doc, 'div', 'kbis-sum-text',
          'This list contains ' + joinList(lead) + '. Check the limit and the legal reference under each ingredient.'));
      }
    } else if (model.status === 'clear') {
      sum.appendChild(h(doc, 'div', 'kbis-sum-title', 'No prohibited or restricted ingredient matched'));
      var total = model.coverage && typeof model.coverage.ingredients === 'number' ? model.coverage.ingredients : null;
      sum.appendChild(h(doc, 'div', 'kbis-sum-text',
        (total ? 'All ' + plural(total, 'ingredient') + ' in' : 'Every ingredient in') +
        ' the list you submitted were looked up in the MFDS Annex 1 and Annex 2 tables, and none matched. ' +
        'This is a name-match screen, not an approval of the product, its concentration or its labelling.'));
    } else if (model.status === 'empty') {
      sum.appendChild(h(doc, 'div', 'kbis-sum-title', 'No ingredient names recognised'));
      sum.appendChild(h(doc, 'div', 'kbis-sum-text',
        'The text you submitted did not contain an ingredient list the service could parse. Paste the full ingredient list (INCI or Korean 전성분).'));
    } else {
      sum.appendChild(h(doc, 'div', 'kbis-sum-title', 'Result could not be interpreted'));
      sum.appendChild(h(doc, 'div', 'kbis-sum-text',
        'The server answered, but the response format was not recognised. This is NOT a clearance. Please review the raw response below.'));
    }
    return sum;
  }

  function caveatBox(doc, caveat) {
    var box = h(doc, 'div', 'kbis-caveat kbis-caveat-' + (caveat.severity === 'error' ? 'error' : 'warning'));
    box.appendChild(h(doc, 'b', null, caveat.severity === 'error'
      ? 'Part of this answer is missing'
      : 'Before you rely on this result'));
    box.appendChild(h(doc, 'span', null, caveat.message));
    return box;
  }

  K.renderReport = function (doc, model) {
    var root = h(doc, 'div', 'kbis-report');
    root.appendChild(summaryBox(doc, model));

    (model.caveats || []).forEach(function (c) { root.appendChild(caveatBox(doc, c)); });

    K.SEV_ORDER.forEach(function (s) {
      var group = model.items.filter(function (i) { return i.severity === s; });
      if (!group.length) return;
      var g = h(doc, 'div', 'kbis-group');
      g.appendChild(h(doc, 'div', 'kbis-group-head', K.SEVERITY[s].label + ' (' + group.length + ')'));
      g.appendChild(h(doc, 'div', 'kbis-group-blurb', K.SEVERITY[s].blurb));
      group.forEach(function (it) {
        var row = h(doc, 'div', 'kbis-item kbis-' + s);
        row.appendChild(h(doc, 'div', 'kbis-item-name', it.name));
        it.details.forEach(function (d) { row.appendChild(h(doc, 'div', 'kbis-item-detail', d)); });
        g.appendChild(row);
      });
      root.appendChild(g);
    });

    if (model.coverage && model.coverage.ingredients !== null) {
      var cov = model.coverage;
      var line = 'Looked up ' + plural(cov.ingredients, 'ingredient') + ' in the rule table';
      if (cov.unmatchedCount) {
        line += '; ' + cov.unmatchedCount + ' of them ' + (cov.unmatchedCount === 1 ? 'is' : 'are') +
          ' not listed in Annex 1 or 2, so no restriction applies to ' + (cov.unmatchedCount === 1 ? 'it' : 'them');
      }
      var p = h(doc, 'div', 'kbis-coverage', line + '.');
      root.appendChild(p);
      var unfolded = foldList(doc, 'Show the ingredients that are not listed in the annexes', cov.unmatched);
      if (unfolded) root.appendChild(unfolded);
    }

    if (model.source && model.source.regulation) {
      var meta = 'Rule table: ' + model.source.regulation;
      if (model.source.checkedAt) meta += ' · checked ' + model.source.checkedAt;
      root.appendChild(h(doc, 'div', 'kbis-meta', meta));
    } else if (model.provenance && model.provenance.length) {
      root.appendChild(h(doc, 'div', 'kbis-meta', 'Rule source reported by server: ' + model.provenance.join(' · ')));
    }

    if (model.legalBasis && model.legalBasis.length) {
      var det = h(doc, 'details', 'kbis-fold');
      det.appendChild(h(doc, 'summary', null, 'Legal instruments used'));
      var ul = h(doc, 'ul');
      model.legalBasis.forEach(function (b) {
        var parts = [b.instrument];
        if (b.provisions && b.provisions.length) parts.push(b.provisions.join(' · '));
        if (b.parentAct) parts.push(b.parentAct);
        if (b.issuer) parts.push(b.issuer);
        ul.appendChild(h(doc, 'li', null, parts.join(' — ')));
      });
      det.appendChild(ul);
      root.appendChild(det);
    }

    if (model.truncated) {
      root.appendChild(h(doc, 'div', 'kbis-note', 'Only the first ' + K.MAX_CHARS.toLocaleString('en-US') + ' characters were checked.'));
    }
    if (model.requestId) {
      root.appendChild(h(doc, 'div', 'kbis-meta', 'Request ID: ' + model.requestId));
    }
    root.appendChild(h(doc, 'div', 'kbis-disclaimer',
      'Informational screening against the Korean MFDS cosmetic ingredient rules served by our API. Not legal, regulatory or medical advice. ' +
      'Always verify against the official MFDS notice, the product label and your importer or regulatory adviser.'));

    if (model.raw) {
      var raw = h(doc, 'details', 'kbis-raw');
      raw.appendChild(h(doc, 'summary', null, 'Show raw server response'));
      raw.appendChild(h(doc, 'pre', null, model.raw));
      root.appendChild(raw);
    }
    return root;
  };

  K.renderHighlighted = function (doc, text, items) {
    var box = h(doc, 'div', 'kbis-preview');
    K.splitByTerms(text, items).forEach(function (seg) {
      if (!seg.severity) {
        box.appendChild(doc.createTextNode(seg.text));
      } else {
        var m = h(doc, 'mark', 'kbis-' + seg.severity, seg.text);
        m.title = K.SEVERITY[seg.severity].label;
        box.appendChild(m);
      }
    });
    return box;
  };
})(globalThis);
