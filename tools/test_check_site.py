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


if __name__ == '__main__':
    unittest.main()
