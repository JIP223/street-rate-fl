#!/usr/bin/env python3
"""Show each page's FAQ questions on the page itself (Street Rate FL).

Why: 23 pages carried FAQPage structured data whose questions appeared
nowhere on the page. Google's rules say FAQ markup must match text a
visitor can see, so hidden FAQs risk being ignored or flagged. This
renders the page's own FAQPage questions and answers, word for word, as a
"Common questions" section just before Sources. It changes no number and
writes no new answer: the visible text is the structured data.

Idempotent: a page that already has id="faq", or whose questions are all
visible, is left alone. Usage: python3 tools/render_faq.py [ROOT]
"""
import glob
import html
import json
import os
import re
import sys

ANCHORS = ('<!-- TEMPLATE 9', '<h2>Sources and corrections</h2>', '\n</div>\n</main>')


def norm(x):
    return re.sub(r'\W+', '', html.unescape(x).replace('x', '×').replace('X', '×')).lower()


def visible(raw):
    body = raw[raw.index('<body'):] if '<body' in raw else raw
    return html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<script.*?</script>', '', body, flags=re.S)))


def faqs(raw):
    out = []
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', raw, re.S):
        d = json.loads(block)
        for node in d.get('@graph', [d]):
            if node.get('@type') == 'FAQPage':
                out += [(q['name'], q['acceptedAnswer']['text']) for q in node['mainEntity']]
    return out


def hidden(raw):
    v = norm(visible(raw))
    return [q for q, _ in faqs(raw) if norm(q) not in v]


def section(pairs):
    esc = lambda t: html.escape(t, quote=False)
    parts = ['<h2 id="faq">Common questions</h2>']
    for q, a in pairs:
        parts.append(f'<h3>{esc(q)}</h3><p>{esc(a)}</p>')
    return '<!-- FAQ: rendered from this page\'s FAQPage data by tools/render_faq.py -->' + ''.join(parts) + '\n'


def render(raw):
    pairs = faqs(raw)
    if not pairs or 'id="faq"' in raw or not hidden(raw):
        return raw
    for a in ANCHORS:
        i = raw.find(a)
        if i >= 0:
            if a.startswith('\n'):
                i += 1
            line = raw.rfind('\n', 0, i) + 1
            indent = raw[line:i] if raw[line:i].strip() == '' else ''
            return raw[:i] + section(pairs) + indent + raw[i:]
    raise ValueError('no place to put the FAQ')


def main(root='.'):
    changed = []
    for p in sorted(glob.glob(os.path.join(root, '*.html')) + glob.glob(os.path.join(root, 'wind', '*.html'))):
        raw = open(p, encoding='utf-8').read()
        new = render(raw)
        if new != raw:
            open(p, 'w', encoding='utf-8').write(new)
            changed.append(os.path.relpath(p, root))
    print('\n'.join(changed) or 'nothing to change')
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
