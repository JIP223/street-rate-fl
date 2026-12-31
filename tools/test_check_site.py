"""Tests for tools/check_site.py (stdlib only)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import check_site as c  # noqa: E402


class MathTests(unittest.TestCase):
    def test_good_formulas_pass(self):
        t = ('$84 × 12 + $29 = $1,037 and ($84 × 4) + ($167 × 8) + $29 = $1,701 '
             'and $1 + $62 × 11 + $29 = $712 and $34.50 + $69 × 11 + $29 = $822.50')
        n, errors = c.check_text(t)
        self.assertEqual((n, errors), (4, []))

    def test_wrong_total_fails(self):
        n, errors = c.check_text('($84 × 4) + ($167 × 8) + $29 = $1,710')
        self.assertEqual(n, 1)
        self.assertIn('$1,701.00', errors[0])

    def test_month5_step(self):
        self.assertEqual(c.check_text('$84 /mo → $167 /mo +$83 from month 5')[1], [])
        self.assertEqual(len(c.check_text('$84 /mo → $167 /mo +$73 from month 5')[1]), 1)

    def test_plain_prices_ignored(self):
        self.assertEqual(c.check_text('From $80/mo online or $118 in-store.'), (0, []))


class PageTests(unittest.TestCase):
    def page(self, body):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, 'x.html'), 'w') as f:
            f.write(f'<html><script>G-L0DSH6DGEX</script><body>{body}</body></html>')
        return d

    def test_main_exit_codes(self):
        ok = self.page('<p>$84 × 12 + $29 = $1,037</p>')
        bad = self.page('<p>$84 × 12 + $29 = $1,038</p>')
        self.assertEqual(c.main(ok), 0)
        self.assertEqual(c.main(bad), 1)

    def test_rate_line_variants_accepted(self):
        for line in ('Public Storage changes web rates often — check the link.',
                     'They change often, so confirm the total before you book.'):
            raw = f'<a href="https://www.publicstorage.com/x">PS</a><p>{line}</p>'
            self.assertTrue(c.RATE_LIKE.search(c.text_of(raw)))
        self.assertIsNone(c.RATE_LIKE.search('Figures can change'))



class FaqTests(unittest.TestCase):
    LD = ('<script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"FAQPage",'
          '"mainEntity":[{"@type":"Question","name":"How much is a 10x10 in Ocala?",'
          '"acceptedAnswer":{"@type":"Answer","text":"$63 a month online."}}]}]}</script>')

    def page(self, body):
        return f'<html><head>{self.LD}</head><body>{body}</body></html>'

    def test_hidden_question_fails(self):
        errors, _ = c.check_faq(self.page('<p>$63 a month.</p>'))
        self.assertEqual(len(errors), 1)

    def test_rendered_question_passes(self):
        import render_faq as rf
        raw = rf.render(self.page('<p>Ocala lists $63/mo.</p><!-- TEMPLATE 9 --><h2 id="sources">Sources</h2>'))
        self.assertIn('<h2 id="faq">Common questions</h2>', raw)
        self.assertEqual(c.check_faq(raw), ([], []))
        self.assertEqual(rf.render(raw), raw)            # idempotent

    def test_faq_amount_missing_elsewhere_warns(self):
        import render_faq as rf
        raw = rf.render(self.page('<p>Ocala lists $70/mo.</p><!-- TEMPLATE 9 --><h2 id="sources">Sources</h2>'))
        errors, warns = c.check_faq(raw)
        self.assertEqual(errors, [])
        self.assertEqual(len(warns), 1)
        self.assertIn('$63', warns[0])

    def test_visible_check_ignores_x_vs_times_sign(self):
        errors, _ = c.check_faq(self.page('<h3>How much is a 10×10 in Ocala?</h3><p>$63 a month online.</p>'))
        self.assertEqual(errors, [])


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
TILES = re.compile(r'class="ct (t\d)"><title>([^<]*)</title>.*?class="pr">([^<]*)<')
# runs the site's own script on a stand-in page made of the real tiles
FAKE_PAGE = r"""
const fs = require('fs'), tiles = JSON.parse(process.argv[2]).map(([c, , price]) => {
  const on = new Set(['ct', c]);
  return {on, querySelector: () => ({textContent: price}), classList: {toggle: (k, v) => v ? on.add(k) : on.delete(k)}};
});
globalThis.window = globalThis;
globalThis.document = {readyState: 'complete', querySelectorAll: q => q === 'a.ct' ? tiles : []};
eval(fs.readFileSync(process.argv[1], 'utf8'));
console.log(JSON.stringify(tiles.map(t => [...t.on].filter(c => c !== 'ct').join())));
"""


@unittest.skipUnless(shutil.which('node'), 'needs node')
class MapColorTests(unittest.TestCase):
    def test_every_tile_wears_the_color_of_its_price(self):
        for name in ('index.html', 'counties.html'):
            with open(os.path.join(ROOT, name), encoding='utf-8') as f:
                tiles = TILES.findall(f.read())
            self.assertEqual(len(tiles), 67)
            out = subprocess.run(['node', '-e', FAKE_PAGE, os.path.join(ROOT, 'js', 'zip-search.js'), json.dumps(tiles)],
                                 capture_output=True, text=True, check=True).stdout
            for (_, title, price), got in zip(tiles, json.loads(out)):
                n = None if price == 'call' else float(price.strip('$'))
                want = 't0' if n is None else 't4' if n < 60 else 't3' if n < 80 else 't2' if n < 90 else 't1'
                self.assertEqual(got, want, f'{name}: {title}')


class CityRangeTests(unittest.TestCase):
    def test_counties_page_quotes_one_range_per_city(self):
        with open(os.path.join(ROOT, 'counties.html'), encoding='utf-8') as f:
            page = f.read()
        for city in ('miami-storage', 'tampa-10x10', 'orlando-storage', 'jacksonville-storage'):
            links = re.findall(rf'href="{city}\.html".*?(?=<a |</li>|</ul>)', page, re.S)
            ranges = {r for x in links for r in re.findall(r'\$\d+–\$\d+', x)}
            self.assertEqual(len(ranges), 1, f'{city}: {ranges}')


if __name__ == '__main__':
    unittest.main()
