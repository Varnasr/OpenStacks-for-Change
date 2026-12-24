#!/usr/bin/env python3
"""Checks for the family index.

    python3 scripts/check.py

No network. This page is the family's front door, so the failure that matters
is the index and the data behind it disagreeing about what exists.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
errors = []
checks = 0


def check(name, ok, detail=''):
    global checks
    checks += 1
    if not ok:
        errors.append('%s: %s' % (name, detail))


def read(p):
    with open(os.path.join(ROOT, p), encoding='utf-8', errors='replace') as fh:
        return fh.read()


def main():
    index = read('index.html')
    data = json.loads(read('data/repos.json'))

    check('data/repos.json carries a fetch date',
          re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(data.get('fetched', ''))),
          '%r' % data.get('fetched'))

    # repo_stats.py reads the repositories out of the tiles on this page, so
    # the two cannot disagree unless a fetch failed. One that failed on its own
    # used to write the file anyway and exit 0, which left a tile on the page
    # with no row behind it and nothing saying so.
    tiles = re.findall(r'<a class="tile[^"]*"[^>]*>.*?</a>', index, re.S)
    check('the page has tiles', tiles, 'none matched, so this check sees nothing')
    linked = []
    for tile in tiles:
        for full in re.findall(r'github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)', tile):
            full = full.rstrip('.')
            if full not in linked:
                linked.append(full)

    rows = data.get('repos', {})
    rowless = [r for r in linked if r not in rows]
    check('every repository linked from a tile has a row', not rowless,
          '%s: a fetch failed and the file was written anyway' % rowless)
    extra = sorted(r for r in rows if r not in linked)
    check('no row outlives its tile', not extra,
          '%s in data/repos.json and on no tile' % extra)

    for full, row in sorted(rows.items()):
        for field in ('stars', 'open_issues', 'archived', 'language', 'pushed_at'):
            check('%s carries %s' % (full, field), field in row, 'absent')
        check('%s pushed_at is a date' % full,
              re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(row.get('pushed_at', ''))),
              '%r' % row.get('pushed_at'))

    # A tile marked live points at a site. A tile whose status says archived
    # or retired should not claim to be active in the same markup.
    for tile in tiles:
        name = re.search(r'<h3>([^<]+)</h3>', tile)
        name = name.group(1) if name else '(unnamed tile)'
        status = re.search(r'data-s="([a-z]+)"', tile)
        check('%s declares a status' % name, status is not None, 'no data-s attribute')
        if status:
            check('%s status is one the page styles' % name,
                  status.group(1) in {'active', 'stable', 'retired', 'archived'},
                  '%r' % status.group(1))

    # Counts. A tile that states a count ("259 state-level choropleth maps")
    # is repeating a number that lives in another repository, and nothing here
    # can read that repository. What can be held is that the number was read
    # from somewhere and that this repository says it one way: data/claims.json
    # records each count with its source, the tile must say it, the README and
    # the stack guide must say the same, and a tile may not state a count that
    # has no entry. On 21 November 2026 eight tiles carried counts that their
    # repositories had moved on from, and two of them had been corrected in the
    # README two weeks earlier and left as they were on the page.
    claims = json.loads(read('data/claims.json')).get('claims', [])
    check('data/claims.json holds claims', claims, 'none found, so the count checks see nothing')
    readme = read('README.md')
    by_name = {}
    for tile in tiles:
        m = re.search(r'<h3>([^<]+)</h3>', tile)
        if m:
            by_name[m.group(1)] = tile
    for c in claims:
        label = '%s: %s' % (c.get('tile'), c.get('page'))
        for field in ('tile', 'value', 'page', 'source', 'checked'):
            check('claim %s carries %s' % (label, field), c.get(field), 'absent or empty')
        check('claim %s contains its own value' % label,
              str(c.get('value')) in str(c.get('page')), 'value %r is not in the page text' % c.get('value'))
        tile = by_name.get(c.get('tile'))
        check('claim %s names a tile on the page' % label, tile is not None, 'no tile with that heading')
        if tile is not None:
            check('the tile says %s' % label, c['page'] in tile,
                  'the tile no longer says %r; change data/claims.json and the tile together' % c['page'])
        if c.get('readme'):
            check('README.md says %s' % label, c['readme'] in readme,
                  'README.md does not say %r' % c['readme'])
        for path, text in c.get('also', []):
            check('%s says %s' % (path, label), text in read(path), '%s does not say %r' % (path, text))
    # A number in a tile's description that is a count and has no entry. Years,
    # the DOI and the ISBN are left alone, and so is a number joined to a word
    # or to another number ("14-year-old", "2025-26", "IV/2SLS").
    number = re.compile(r'(?<![\w./-])\d[\d,]*\+?(?![\w/-]|\.\d)')
    for name, tile in sorted(by_name.items()):
        para = re.search(r'<p>(.*?)</p>', tile, re.S)
        text = re.sub(r'<[^>]+>', '', para.group(1)) if para else ''
        for n in number.findall(text):
            digits = n.replace(',', '').rstrip('+')
            if len(digits) >= 8 or (len(digits) == 4 and digits[:2] in ('19', '20')):
                continue
            check('%s: the count %s has a source' % (name, n),
                  any(c.get('tile') == name and str(c.get('value')) == n for c in claims),
                  'no entry in data/claims.json for %r on this tile' % n)

    for page in sorted(f for f in os.listdir(ROOT) if f.endswith('.html')):
        check('%s sets a viewport' % page,
              re.search(r'<meta[^>]*name=["\']?viewport', read(page), re.I) is not None,
              'a phone lays the page out at desktop width and zooms out')

    # The year page repeats three figures that this repository itself defines:
    # how many tiles the index has, how many are marked live, and how many
    # repositories sit in the retired block. Each is marked data-count on the
    # page and compared with the index here, so the two cannot drift apart.
    review = '2026.html'
    if os.path.isfile(os.path.join(ROOT, review)):
        rv = read(review)
        stated = dict(re.findall(r'data-count="([a-z]+)">(\d+)</b>', rv))
        live = sum(1 for t in tiles if 'data-live="1"' in t)
        retired = index.split('<div class="ret">', 1)[-1].split('<div class="notice">', 1)[0].count('<h3>')
        check('the retired block was found', 0 < retired < len(tiles),
              'counted %d retired headings, so this check sees nothing' % retired)
        for key, want in (('tiles', len(tiles)), ('live', live), ('retired', retired)):
            check('%s states %s as the index has it' % (review, key),
                  stated.get(key) == str(want),
                  'the page says %r and the index has %d; change the page' % (stated.get(key), want))

    # Search engines. robots.txt names the sitemap, the sitemap lists exactly the
    # pages that can be indexed (a noindex page stays out), every listed address
    # has a file behind it, and every indexable page carries its own canonical.
    # The site has no build step, so these files are kept by hand and this is
    # what notices a page added without them.
    host = 'https://openstacks.dev'
    check('robots.txt names the sitemap',
          re.search(r'^Sitemap: %s/sitemap\.xml$' % re.escape(host), read('robots.txt'), re.M),
          'add "Sitemap: %s/sitemap.xml"' % host)
    check('robots.txt allows crawling',
          re.search(r'^User-agent: \*\s*\nAllow: /\s*$', read('robots.txt'), re.M),
          'expected "User-agent: *" then "Allow: /"')
    pages = sorted(f for f in os.listdir(ROOT) if f.endswith('.html'))
    indexable = [f for f in pages
                 if not re.search(r'<meta[^>]+name=["\']robots["\'][^>]*noindex', read(f), re.I)]

    def url_of(f):
        return host + '/' if f == 'index.html' else '%s/%s' % (host, f[:-5])

    locs = re.findall(r'<loc>([^<]+)</loc>', read('sitemap.xml'))
    check('sitemap.xml lists pages', locs, 'no <loc> found')
    for loc in locs:
        path = loc[len(host):] if loc.startswith(host) else None
        f = None if path is None else ('index.html' if path == '/' else path.lstrip('/') + '.html')
        check('sitemap address %s has a file behind it' % loc,
              f is not None and os.path.isfile(os.path.join(ROOT, f)),
              'no file %s' % f)
    check('sitemap.xml lists exactly the indexable pages',
          sorted(locs) == sorted(url_of(f) for f in indexable),
          '%s in the sitemap, %s on disk' % (sorted(locs), sorted(url_of(f) for f in indexable)))
    for f in indexable:
        check('%s has its own canonical link' % f,
              '<link rel="canonical" href="%s">' % url_of(f) in read(f),
              'expected <link rel="canonical" href="%s">' % url_of(f))

    if errors:
        print('FAIL: %d of %d checks' % (len(errors), checks))
        for e in errors:
            print('  - %s' % e)
        return 1
    print('PASS: %d checks (%d tiles, %d repositories)' % (checks, len(tiles), len(rows)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
