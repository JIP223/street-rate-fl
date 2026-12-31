"""Tests for tools/check_site.py (stdlib only)."""
import os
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


class MapTests(unittest.TestCase):
    def site(self, home, full):
        d = tempfile.mkdtemp()
        for name, price in (('index.html', home), ('counties.html', full)):
            with open(os.path.join(d, name), 'w') as f:
                f.write('<a href="st-lucie-county-storage.html" class="ct t4"><title>St. Lucie County: '
                        f'from {price}/mo</title><rect/><text class="pr">{price}</text></a>')
        return d

    def test_the_two_maps_must_agree(self):
        self.assertEqual(c.check_maps(self.site('$39', '$39')), [])
        self.assertEqual(c.main(self.site('$39', '$39')), 0)
        wrong = c.check_maps(self.site('$50', '$39'))
        self.assertEqual(len(wrong), 1)
        self.assertIn('st-lucie', wrong[0])
        self.assertEqual(c.main(self.site('$50', '$39')), 1)

    def test_all_67_counties_are_on_both_maps(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
        for name in ('index.html', 'counties.html'):
            tiles = c.TILE.findall(open(os.path.join(root, name), encoding='utf-8').read())
            self.assertEqual(len({t[0] for t in tiles}), 67, name)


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

if __name__ == '__main__':
    unittest.main()
