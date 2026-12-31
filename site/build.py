"""Generate the static website into blog/.

    python3 site/build.py           write pages
    python3 site/build.py --check   exit 1 if committed pages are out of date

Uses only the standard library. Handwritten files in blog/ are never touched.
"""
import datetime
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE, OUT = ROOT / 'site', ROOT / 'blog'
sys.path.insert(0, str(ROOT))
from compiler import checker, ir, lowering, parsing  # noqa: E402
from compiler.lexer import KEYWORDS  # noqa: E402
from compiler.source import Source  # noqa: E402

# Set to the public address, without a trailing slash, once the Vercel domain is
# confirmed. Canonical links, the sitemap and the feed need absolute URLs.
SITE_URL = None

REPO = 'https://github.com/medevilunknown/Mend/blob/main/'
NAV = [('Mend', '/mend/'), ('Anvil', '/anvil/'), ('Playground', '/playground/'),
       ('Notes', '/blog/'), ('Benchmarks', '/benchmarks/')]
FOOTER = [
    ('Mend', [('Overview', '/mend/'), ('Install', '/mend/install/'), ('Learn', '/mend/learn/'), ('Specification', '/mend/docs/'),
              ('Source', 'https://github.com/medevilunknown/Mend')]),
    ('Anvil', [('Overview', '/anvil/'), ('Architecture', '/anvil/architecture/'),
               ('Compiler explorer', '/playground/#ir'), ('Source', 'https://github.com/medevilunknown/ANVIL')]),
    ('Work', [('Notes', '/blog/'), ('Experiments', '/experiments/'), ('Research', '/research/'),
              ('Benchmarks', '/benchmarks/'), ('Scorecard', '/scorecard/')]),
    ('Project', [('Roadmap', '/roadmap/'), ('Ecosystem', '/mend/ecosystem/'), ('Changelog', '/changelog/'), ('Brand', '/brand/'),
                 ('Issues', 'https://github.com/medevilunknown/Mend/issues')]),
]
# Repository documents published as pages, and where links to them should go.
DOCS = {'docs/SCORECARD.md': '/scorecard/', 'docs/SPEC.md': '/mend/docs/',
        'docs/RESEARCH.md': '/research/',
        'docs/rfcs/0001-resource-contracts.md': '/research/resource-contracts/',
        'docs/rfcs/0002-arrays-and-structures.md': '/research/arrays-and-structures/',
        'docs/rfcs/0003-changing-in-place.md': '/research/changing-in-place/',
        'docs/rfcs/0004-calling-c.md': '/research/calling-c/',
        'docs/rfcs/0005-bytes.md': '/research/bytes/',
        'docs/rfcs/0006-memory.md': '/research/memory/',
        'docs/rfcs/0007-fractions.md': '/research/fractions/',
        'docs/rfcs/0008-modules.md': '/research/modules/',
        'docs/rfcs/0009-files-and-arguments.md': '/research/files-and-arguments/',
        'docs/rfcs/0010-command-and-tests.md': '/research/command-and-tests/',
        'docs/rfcs/0011-packages.md': '/research/packages/',
        'docs/rfcs/0012-enumerations.md': '/research/enumerations/',
        'docs/rfcs/0013-bits.md': '/research/bits/'}
# Published before this generator existed. The HTML files stay as they were written.
OLD_ARTICLES = [
    {'title': 'How Anvil turns a greeting into a program', 'number': '002', 'topic': 'Anvil',
     'date': '2026-12-27', 'url': '/anvil.html',
     'description': 'Follow a line of Mend through the first compiler, all the way to a native executable.'},
    {'title': 'Where did 16 MiB go?', 'number': '001', 'topic': 'Benchmark', 'date': '2026-12-27',
     'url': '/memory.html',
     'description': 'One fewer array, 32 bytes off the executable, and a much bigger change in RAM.'},
]


# Markdown: headings, paragraphs, lists, tables, fences, rules for links, code and
# emphasis. A block that starts with an HTML tag is copied unchanged.
def inline(text, base):
    kept = []

    def keep(value):
        kept.append(value)
        return f'\0{len(kept) - 1}\0'

    text = re.sub(r'`([^`]+)`', lambda m: keep(f'<code>{html.escape(m[1])}</code>'), text)
    text = html.escape(text, quote=False)
    text = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', lambda m: f'<a href="{html.escape(link(m[2], base))}">{m[1]}</a>', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'\*([^*\s][^*]*)\*', r'<em>\1</em>', text)
    return re.sub(r'\0(\d+)\0', lambda m: kept[int(m[1])], text)


def link(target, base):
    if re.match(r'(https?:|/|#)', target):
        return target
    path, _, anchor = target.partition('#')
    relative = (base.parent / path).resolve().relative_to(ROOT).as_posix()
    return DOCS.get(relative, REPO + relative) + ('#' + anchor if anchor else '')


def highlight(code):
    def color(match):
        kind, text = match.lastgroup, html.escape(match.group(), quote=False)
        if kind == 'word':
            kind = 'key' if match.group() in KEYWORDS else 'type' if match.group() in ('i64', 'f64', 'u8', 'bool', 'str') else None
        return f'<i class="{kind}">{text}</i>' if kind else text
    pattern = r'(?P<note>//[^\n]*)|(?P<text>"(?:[^"\\\n]|\\.)*")|(?P<key>@\w+|(?<=[\w)\]] )of\b(?= [\w"\[(!-])|extern(?= *"))|(?P<word>[A-Za-z_]\w*)|(?P<num>\b\d+(?:\.\d+(?:[eE][+-]?\d+)?)?\b)|[^\w"/@]+|.'
    return re.sub(pattern, color, code)


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', re.sub(r'[`*]', '', text).lower()).strip('-')


def markdown(text, base):
    out, blocks = [], re.split(r'\n{2,}(?=\S)', text.strip() + '\n')
    joined = []
    for block in blocks:  # put fences with blank lines back together
        if joined and joined[-1].startswith('```') and not joined[-1].rstrip().endswith('\n```'):
            joined[-1] += '\n\n' + block
        else:
            joined.append(block)
    for block in joined:
        lines = block.rstrip('\n').split('\n')
        if block.startswith('```'):
            language, code = lines[0][3:], '\n'.join(lines[1:lines.index('```', 1)])
            body = highlight(code) if language in ('mend', 'mend-part', 'rust') else html.escape(code, quote=False)
            attribute = f' data-language="{language}"' if language else ''
            out.append(f'<pre tabindex="0"{attribute}><code>{body}</code></pre>')
            rest = '\n'.join(lines[lines.index('```', 1) + 1:])
            if rest.strip():
                out.append(markdown(rest, base))
        elif block.startswith('<'):
            out.append(block.rstrip())
        elif re.match(r'#{1,4} ', block):
            level, title = lines[0].split(' ', 1)
            n = len(level)
            out.append(f'<h{n} id="{slug(title)}">{inline(title, base)}</h{n}>')
            if len(lines) > 1:
                out.append(markdown('\n'.join(lines[1:]), base))
        elif block.startswith('|'):
            rows = [[c.strip() for c in re.split(r'(?<!\\)\|', row.strip()[1:-1])] for row in lines]
            align = [' class="number"' if cell.endswith(':') else '' for cell in rows[1]]

            def row(cells, tag):
                return '<tr>' + ''.join(f'<{tag}{a}>{inline(c, base)}</{tag}>' for c, a in zip(cells, align)) + '</tr>'
            out.append('<div class="scroll" tabindex="0"><table><thead>' + row(rows[0], 'th') + '</thead><tbody>'
                       + ''.join(row(r, 'td') for r in rows[2:]) + '</tbody></table></div>')
        elif re.match(r'(- |\d+\. )', block):
            ordered = block[0] != '-'
            items = re.split(r'\n(?=- |\d+\. )', block.rstrip())
            first = re.match(r'(\d+)\.', block)
            start = f' start="{first[1]}"' if first and first[1] != '1' else ''
            out.append(f'<{"ol" if ordered else "ul"}{start}>' + ''.join(
                '<li>' + inline(re.sub(r'^(- |\d+\. )', '', item), base) + '</li>' for item in items)
                + f'</{"ol" if ordered else "ul"}>')
        else:
            out.append(f'<p>{inline(" ".join(lines), base)}</p>')
    return '\n'.join(out)


def front_matter(path):
    _, head, body = path.read_text(encoding='utf8').split('---\n', 2)
    return dict(line.split(': ', 1) for line in head.strip().splitlines()), body


LOGOS = ('<picture><source media="(prefers-color-scheme: dark)" srcset="/brand/mend-white.svg">'
         '<img src="/brand/mend-ink.svg" alt="Mend"></picture>'
         '<img class="wordmark" src="/brand/anvil-wordmark.svg" alt="and Anvil">')


def page(url, title, description, body, kind='page', scripts=()):
    current = next((u for _, u in reversed(NAV) if url.startswith(u)), None)
    nav = ''.join(f'<a href="{u}"{" aria-current=page" if u == current else ""}>{n}</a>' for n, u in NAV)
    footer = ''.join(f'<div><h2>{group}</h2>' + ''.join(f'<a href="{u}">{n}</a>' for n, u in links) + '</div>'
                     for group, links in FOOTER)
    name = title if url == '/' else f'{title} · Mend and Anvil'
    meta = f'<link rel="canonical" href="{SITE_URL}{url}">\n<meta property="og:url" content="{SITE_URL}{url}">\n' \
           '<link rel="alternate" type="application/rss+xml" title="Build Notes" href="/feed.xml">\n' if SITE_URL else ''
    tags = ''.join(f'<script type="module" src="/assets/{s}"></script>\n' for s in ('site.js', *scripts))
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{html.escape(name)}</title>
<meta name="description" content="{html.escape(description)}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:type" content="{'article' if kind == 'article' else 'website'}">
{meta}<link rel="icon" href="/brand/favicon.svg">
<link rel="stylesheet" href="/assets/site.css">
{tags}</head>
<body>
<a class="skip" href="#content">Skip to content</a>
<header><a class="home" href="/">{LOGOS}</a><nav aria-label="Main">{nav}</nav></header>
<main id="content" class="{kind}">
{body}
</main>
<footer>{footer}</footer>
</body>
</html>
'''


def articles():
    found = []
    for path in sorted((SITE / 'articles').glob('*.md')):
        meta, body = front_matter(path)
        words = len(re.sub(r'<[^>]+>', ' ', body).split())
        found.append({**meta, 'url': f'/{path.stem}.html', 'path': path, 'body': body,
                      'minutes': max(1, round(words / 220))})
    return sorted(found, key=lambda a: a['number'], reverse=True) + OLD_ARTICLES


def day(date):
    d = datetime.date.fromisoformat(date)
    return f'{d.day} {d:%B %Y}'


def entries(items):
    return '<div class="entries">' + ''.join(
        f'<a class="entry" href="{a["url"]}"><span>{a["number"]} · {a["topic"]}</span><div><h3>{a["title"]}</h3>'
        f'<p>{a["description"]}</p></div></a>' for a in items) + '</div>'


def experiments():
    """Every public record of the registry."""
    records = json.loads((ROOT / 'experiments/registry.json').read_text(encoding='utf8'))['experiments']

    def cell(record, field):
        text = html.escape(str(record[field]), quote=False)
        # A hyphen where a line cannot end.
        return f'<td>{text.replace("-", "&#8209;") if field in ("id", "date") else text}</td>'

    rows = ''.join('<tr>' + ''.join(cell(r, field) for field in ('id', 'title', 'date', 'status', 'verification', 'conclusion')) + '</tr>'
                   for r in records)
    return ('<div class="scroll" tabindex="0"><table><thead><tr><th>ID</th><th>Experiment</th><th>Date</th><th>Status</th><th>Numbers</th>'
            f'<th>Conclusion</th></tr></thead><tbody>{rows}</tbody></table></div>')


def benchmark(name, *more):
    """Bars from a recorded Mend Bench result. Python would flatten the others, so it stays in tables."""
    results = [json.loads((ROOT / f'bench/results/{n}.json').read_text()) for n in (name, *more)]
    data = results[0]
    if any(r[key] != data[key] for r in results for key in ('runs', 'host', 'tools', 'date')):
        raise ValueError(f'{(name, *more)} were not recorded the same way')
    medians = {workload: variants for r in results for workload, variants in r['medians'].items()}
    links = ' and '.join(f'<a href="{REPO}bench/results/{n}.csv">{"every run" if i else "Every run"}{" of " + ", ".join(r["medians"]) if more else ""}</a>'
                         for i, (n, r) in enumerate(zip((name, *more), results)))
    names = {'mend': 'Mend', 'c-checked': 'C, checked', 'c': 'C, unchecked',
             'rust-checked': 'Rust, checked', 'rust': 'Rust, default'}
    metrics = {'cpu_ms': ('CPU time', 'ms'), 'peak_rss_kib': ('Peak memory', 'KiB'), 'binary_bytes': ('Executable', 'bytes')}
    buttons = ''.join(f'<button type="button" data-metric="{m}" aria-pressed="{str(m == "cpu_ms").lower()}">{label}</button>'
                      for m, (label, _) in metrics.items())
    groups = ''
    for workload, variants in medians.items():
        variants = {v: values for v, values in variants.items() if v in names}
        top = max(v['cpu_ms'] for v in variants.values())
        groups += f'<div class="group"><h3>{workload}</h3>' + ''.join(
            f'<div class="bar {v}" ' + ' '.join(f'data-{m.replace("_", "-")}="{values[m]:g}"' for m in metrics)
            + f'><span>{names[v]}</span><i style="width:{100 * values["cpu_ms"] / top:.1f}%"></i>'
            f'<b>{values["cpu_ms"]:.1f} ms</b></div>' for v, values in variants.items()) + '</div>'
    units = html.escape(json.dumps({m: unit for m, (_, unit) in metrics.items()}))
    host = data['host']
    return (f'<figure class="chart" data-units="{units}"><div class="choices" role="group" aria-label="Metric">{buttons}</div>'
            f'<div aria-live="polite">{groups}</div><figcaption>Median of {data["runs"]} runs on {host["cpu"]}, '
            f'{data["tools"]["cc"].split(" (")[0]}, {day(data["date"])}. Bars start at zero. Shorter is better. '
            f'{links}</figcaption></figure>')


# The marks from blog/brand, with a ribbon and a ground line long enough to run off the card.
KNOT = ('<svg viewBox="110 195 400 200" aria-hidden="true"><path d="M-900 275H215Q252 275 275 311C228 327 177 321 70 321H-900Z '
        'M158 270C189 207 262 201 321 291L280 309Q254 270 216 270Z '
        'M297 254C451 164 501 366 371 378Q340 380 313 357C371 335 397 326 388 297Q379 269 345 282L326 289Q313 268 297 254Z '
        'M158 326C253 329 248 323 349 286Q378 275 384 301C391 326 353 334 295 360C225 393 171 370 158 326Z '
        'M441 275H1500V321H446Q451 299 441 275Z"/></svg>')
ANVIL = ('<svg viewBox="-20 0 340 185" aria-hidden="true"><path d="M4 41H102V28H294V78H264Q215 79 215 112Q215 145 261 157L274 160V182H208Q198 164 167 164Q136 164 126 182H60'
         'V160L73 157Q119 145 119 113Q119 97 95 94Q34 86 4 41Z M-900 182H1300V185H-900Z"/></svg>')


def first_function_ir(path):
    """The IR of the first function in the first Mend program on a page."""
    program = re.search(r'```mend\n(.*?)```', path.read_text(encoding='utf8'), re.S)[1]
    module = lowering.lower(checker.check(parsing.parse(Source(path.name, program.encode()))))
    ir.validate(module)
    return ir.to_text(module).strip().split('\n}\n')[0].strip() + '\n}'


def build():
    """Return every generated file as {path relative to blog/: bytes}."""
    notes, files = articles(), {}
    values = {'latest': entries(notes[:3]), 'notes': entries(notes), 'experiments': experiments(), 'benchmark': benchmark('2026-12-28-m2-languages', '2026-12-28-m2-particles'),
              'overflow_benchmark': benchmark('2026-12-27-m2'),
              'knot': KNOT, 'anvil': ANVIL,
              'ir': '<pre tabindex="0"><code>' + html.escape(first_function_ir(SITE / 'pages/index.md'), quote=False) + '</code></pre>',
              'icons': ''.join(f'<li><img src="/brand/icons/{p.name}" alt="" width="24" height="24">{p.stem}</li>'
                               for p in sorted((OUT / 'brand/icons').glob('*.svg')))}

    def fill(text):
        return re.sub(r'\{\{(\w+)\}\}', lambda m: values[m[1]], text)

    def add(url, content):
        files[url.lstrip('/') + ('index.html' if url.endswith('/') else '')] = content.encode()

    for path in sorted((SITE / 'pages').glob('*.md')):
        meta, body = front_matter(path)
        add(meta['url'], page(meta['url'], meta['title'], meta['description'], fill(markdown(body, path)),
                              meta.get('kind', 'page'), meta.get('scripts', '').split()))
    for source, url in DOCS.items():
        path = ROOT / source
        text = path.read_text(encoding='utf8')
        title = re.match(r'# (.+)', text)[1]
        add(url, page(url, title, f'{title}, from the Mend repository.',
                      markdown(text, path) + f'\n<p class="source"><a href="{REPO}{source}">Edit this page on GitHub</a></p>', 'document'))
    for note in notes:
        if 'body' not in note:
            continue
        head = (f'<p class="label">{note["number"]} · {note["topic"]}</p>\n<h1>{note["title"]}</h1>\n<p class="byline">'
                f'Mend project · <time datetime="{note["date"]}">{day(note["date"])}</time> · {note["minutes"]} min read</p>\n')
        add(note['url'], page(note['url'], note['title'], note['description'],
                              head + fill(markdown(note['body'], note['path'])), 'article'))
    for path in (SITE / 'assets').rglob('*'):
        if path.is_file():
            files['assets/' + path.relative_to(SITE / 'assets').as_posix()] = path.read_bytes()
    compiler = {p.name: p.read_text(encoding='utf8') for p in sorted((ROOT / 'compiler').glob('*.py'))}
    library = {p.name: p.read_text(encoding='utf8') for p in sorted((ROOT / 'lib').glob('*.mend'))}
    examples = {p.stem: p.read_text(encoding='utf8')
                for folder in (ROOT / 'examples', SITE / 'examples') for p in sorted(folder.glob('*.mend'))}
    driver = (SITE / 'playground.py').read_text(encoding='utf8')
    files['assets/anvil.json'] = json.dumps({'compiler': compiler, 'library': library, 'driver': driver, 'examples': examples}, ensure_ascii=False).encode()
    if SITE_URL:
        pages = [n for n in files if n.endswith('.html') and n != '404.html'] + ['anvil.html', 'memory.html']
        files['sitemap.xml'] = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                + ''.join(f'<url><loc>{SITE_URL}/{re.sub("index.html$", "", n)}</loc></url>' for n in sorted(pages))
                                + '</urlset>\n').encode()
        items = ''.join(
            f'<item><title>{html.escape(a["title"])}</title><link>{SITE_URL}{a["url"]}</link><guid>{SITE_URL}{a["url"]}</guid>'
            f'<pubDate>{datetime.date.fromisoformat(a["date"]):%a, %d %b %Y} 00:00:00 GMT</pubDate>'
            f'<description>{html.escape(a["description"])}</description></item>' for a in notes)
        files['feed.xml'] = (f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Mend and Anvil Build Notes</title>'
                             f'<link>{SITE_URL}/</link><description>Language and compiler engineering notes</description>{items}</channel></rss>\n').encode()
    return files


def main():
    files = build()
    stale = [n for n, data in files.items() if not (OUT / n).is_file() or (OUT / n).read_bytes() != data]
    if '--check' in sys.argv[1:]:
        print('\n'.join('out of date: ' + n for n in stale) or 'website is up to date')
        return int(bool(stale))
    for name in stale:
        (OUT / name).parent.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_bytes(files[name])
    print(f'{len(files)} files, {len(stale)} updated')
    return 0


if __name__ == '__main__':
    sys.exit(main())
