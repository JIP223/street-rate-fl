#!/usr/bin/env python3
"""Street Rate FL page checks, run on every PR and push (free GitHub Action).

Why: county pages and price refreshes carry first-year cost math typed by
hand (by Mogul, Openbot, ChatGPT or Claude). One wrong total misleads a
renter, and Claude's audit happens after the fact when a refresh goes
straight to main. This checks the arithmetic on every page in seconds.

FAILS the run (exit 1) on:
  - a first-year formula whose total is wrong, e.g.
    "$84 × 12 + $29 = $1,037" or "($84 × 4) + ($167 × 8) + $29 = $1,701"
  - a month-5 step whose difference is wrong, e.g.
    "$84 /mo → $167 /mo +$83 from month 5"
  - FAQPage structured data with a question that isn't shown on the page
    (Google: FAQ markup must match visible text; tools/render_faq.py shows it)
  - a county whose price on the home page map differs from counties.html
    (St. Lucie read $50 on one and $39 on the other, Dec 10 to 30)
WARNS (printed, exit 0) on:
  - an FAQ answer with a dollar amount that appears nowhere else on the page
    (a sign the FAQ was not updated with the prices)
  - a page that links publicstorage.com with no rates-change-often line
    (Muse's mogul-sites #1 ruling; pages word it their own way)
  - a page without the GA tag G-L0DSH6DGEX
Usage: python3 tools/check_site.py [ROOT]
"""
import glob
import html
import os
import re
import sys

MONEY = r'\$([\d,]+(?:\.\d{1,2})?)'
TERM = rf'\(?{MONEY}\s*×\s*(\d+)\)?'
FORMULA = re.compile(rf'((?:{MONEY}\s*\+\s*)*{TERM}(?:\s*\+\s*(?:{TERM}|{MONEY}))*)\s*=\s*{MONEY}')
STEP = re.compile(rf'{MONEY}\s*/mo\s*→\s*{MONEY}\s*/mo\s*\+{MONEY}')
PS_LINK = 'publicstorage.com'
RATE_LINE = 'Public Storage changes web rates often'
# Pages may word it their own way ("They change often, so confirm...").
RATE_LIKE = re.compile(r'chang\w*\s+(?:web rates\s+)?often', re.I)
GA = 'G-L0DSH6DGEX'
FAQ_SECTION = re.compile(r'<h2 id="faq".*?(?=<h2|<!-- TEMPLATE|</main>)', re.S)


def num(s):
    return float(s.replace(',', ''))


def text_of(raw):
    t = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', raw, flags=re.S)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
    return ' '.join(t.split())


def eval_lhs(lhs):
    total = 0.0
    for part in re.split(r'\s*\+\s*', lhs):
        m = re.fullmatch(TERM, part.strip())
        if m:
            total += num(m.group(1)) * int(m.group(2))
            continue
        m = re.fullmatch(MONEY, part.strip())
        if m:
            total += num(m.group(1))
            continue
        return None
    return total


def check_text(t):
    errors, n = [], 0
    for m in FORMULA.finditer(t):
        lhs, rhs = m.group(1), num(m.groups()[-1])
        got = eval_lhs(lhs)
        if got is None:
            continue
        n += 1
        if abs(got - rhs) > 0.005:
            errors.append(f'{lhs} = ${rhs:,.2f}, but the terms add to ${got:,.2f}')
    for m in STEP.finditer(t):
        a, b, d = num(m.group(1)), num(m.group(2)), num(m.group(3))
        n += 1
        if abs((b - a) - d) > 0.005:
            errors.append(f'${a:g}/mo -> ${b:g}/mo shown as +${d:g}, but the step is +${b - a:g}')
    return n, errors


def check_faq(raw):
    """(errors, warnings) for one page's FAQPage data."""
    import render_faq as rf
    try:
        pairs = rf.faqs(raw)
    except ValueError as e:  # bad JSON-LD
        return [f'structured data does not parse: {e}'], []
    errors = [f'FAQ question not shown on the page: "{q}"' for q in rf.hidden(raw)]
    rest = text_of(FAQ_SECTION.sub(' ', raw[raw.find('<body'):]))
    amounts = lambda t: {m.rstrip(',') for m in re.findall(MONEY, t)}
    shown = amounts(rest)
    warns = []
    for q, a in pairs:
        missing = sorted(amounts(a) - shown)
        if missing:
            warns.append(f'FAQ answer to "{q}" has ' + ', '.join('$' + m for m in missing) +
                         ' that appear nowhere else on the page')
    return errors, warns


TILE = re.compile(r'<a href="([\w-]+-county-storage\.html)" class="ct.*?<title>(.*?)</title>.*?class="pr">(.*?)<', re.S)


def check_maps(root):
    """The same map is typed into two pages, so a refresh can miss one."""
    maps = []
    for name in ('index.html', 'counties.html'):
        path = os.path.join(root, name)
        if not os.path.exists(path):
            return []
        maps.append({m[0]: m[1:] for m in TILE.findall(open(path, encoding='utf-8').read())})
    home, full = maps
    return [f'{c}: the home page map says "{" / ".join(home.get(c, ("missing",)))}", '
            f'counties.html says "{" / ".join(full.get(c, ("missing",)))}"'
            for c in sorted(set(home) | set(full)) if home.get(c) != full.get(c)]


def main(root='.'):
    failed, checked, warns = 0, 0, []
    for e in check_maps(root):
        failed += 1
        print(f'::error file=index.html::{e}')
    for path in sorted(glob.glob(os.path.join(root, '**', '*.html'), recursive=True)):
        raw = open(path, encoding='utf-8').read()
        n, errors = check_text(text_of(raw))
        checked += n
        rel = os.path.relpath(path, root)
        for e in errors:
            failed += 1
            print(f'::error file={rel}::{e}')
        if PS_LINK in raw and not RATE_LIKE.search(text_of(raw)):
            warns.append(f'{rel}: links Public Storage but has no rates-change-often line ("{RATE_LINE}")')
        ferr, fwarn = check_faq(raw)
        for e in ferr:
            failed += 1
            print(f'::error file={rel}::{e}')
        warns += [f'{rel}: {w}' for w in fwarn]
        if GA not in raw:
            warns.append(f'{rel}: no GA tag {GA}')
    for w in warns:
        print(f'::warning::{w}')
    print(f'checked {checked} formulas/steps, {failed} wrong, {len(warns)} warnings')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else '.'))
