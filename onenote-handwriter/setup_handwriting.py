"""Builds YOUR handwriting from your own pen, in two steps.

    python setup_handwriting.py sheet            makes a practice sheet on the OneNote page that is open
    (you write each character in the boxes, with your pen, in OneNote)
    python setup_handwriting.py build            turns what you wrote into glyphs.json and style.json

Options for `sheet`:  --level 1|2   1 = digits, a-z and the basic symbols (about 15 minutes, enough for most maths)
                                    2 = adds capitals, Greek letters and more symbols (do level 1 first)
                      --page NAME   a page other than the one open in OneNote
                      --y 60        where on the page the sheet starts
Re-run `build` any time after writing more samples; it always rebuilds from the whole sheet.
`python handwriter.py undo` removes a sheet that was just created.
"""
import argparse, collections, json, math, os, statistics, sys, time

import handwriter as H

GUIDE = 'BBBBBB'            # colour of the sheet's grey guide lines; they are ignored when building
CW, CH, BASE = 68, 62, 44   # cell width, cell height, and where the baseline sits inside a cell
X0, LABEL_X = 140, 30       # where the first box starts and where the label sits

LEVEL1 = [(c, 6) for c in '0123456789'] + [(c, 5) for c in 'abcdefghijklmnopqrstuvwxyz'] + \
         [(c, 4) for c in '+-=(),.×÷/:']
LEVEL2 = [(c, 3) for c in 'ABCDEFGHIJKLMNPQRTUW'] + \
         [(c, 3) for c in 'πθΣ∫αβγλμφωΔ∞<>≤≥≠≈±→⇒∴[]{}|°!\'%✓·']
NAMES = {'x': 'x (the letter)', '×': '× (times sign)', '÷': '÷ (divide)', '-': '- (minus)', '.': '. (full stop)',
         ',': ', (comma)', ':': ': (colon)', '/': '/ (slash)', '=': '= (equals)', '+': '+ (plus)', '(': '( (bracket)',
         ')': ') (bracket)', '0': '0 (zero)', 'o': 'o (letter)', 'l': 'l (letter L)', '1': '1 (one)', 'I': 'I (capital i)',
         '∫': '∫ (integral)', 'Σ': 'Σ (sigma)', '∞': '∞ (infinity)', '≤': '≤ (less or equal)', '≥': '≥ (more or equal)',
         '≠': '≠ (not equal)', '≈': '≈ (approx)', '±': '± (plus-minus)', '→': '→ (arrow)', '⇒': '⇒ (implies)',
         '∴': '∴ (therefore)', '°': '° (degree)', "'": "' (dash)", '✓': '✓ (tick)', '·': '· (dot, middle)', '|': '| (bar)',
         '<': '< (less than)', '>': '> (more than)', '[': '[', ']': ']', '{': '{', '}': '}', 'π': 'π (pi)', 'θ': 'θ (theta)'}
# Capitals that look like the small letter or a digit are made from those (as people usually write them).
ALIAS = {'O': '0', 'S': 's', 'V': 'v', 'X': 'x', 'Y': 'y', 'Z': 'z'}
SHEET = H.work('sheet.json')


def sheet_rows(level):
    rows = list(LEVEL1)
    if level >= 2:
        rows += LEVEL2
    return rows


def line_for(pts, width, color):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    h = width / 2
    x, y, w, hh = min(xs) - h, min(ys) - h, max(xs) - min(xs) + width, max(ys) - min(ys) + width
    return f'{x:.3f} {y:.3f} {w:.3f} {hh:.3f} {width} {color}|' + ' '.join(f'{px - x:.3f},{py - y:.3f},.5' for px, py in pts)


def cmd_sheet(a):
    pid = H.find_page(a.page)
    rows = sheet_rows(a.level)
    top = a.y + 70
    cells, ink, texts = [], [], []
    texts.append((LABEL_X, a.y, 520, 12, 'Handwriting practice sheet. For each label on the left, write that character once in every box, '
                  'resting it on the grey line. Use your normal pen and your normal handwriting, and let each one come out a little '
                  'different, as it naturally does. Do not trace and do not rub out the grey lines. Digits are measured against each other, '
                  'so write them at the size you really write maths.'))
    for n, (ch, count) in enumerate(rows):
        y = top + n * CH
        texts.append((LABEL_X, y + 14, 105, 14, NAMES.get(ch, ch)))
        for k in range(count):
            x = X0 + k * CW
            ink.append(line_for([(x, y), (x + CW, y), (x + CW, y + CH), (x, y + CH), (x, y)], .5, GUIDE))
            ink.append(line_for([(x + 5, y + BASE), (x + CW - 5, y + BASE)], .5, GUIDE))
            cells.append({'ch': ch, 'x': x, 'y': y, 'w': CW, 'h': CH, 'base': y + BASE})
    with open(H.work('texts.txt'), 'w', encoding='utf-8') as f:
        for x, y, w, size, t in texts:
            f.write(f'{x}|{y}|{w}|{size}|{t}\n')
    with open(H.work('strokes.txt'), 'w') as f:
        f.write('\n'.join(ink))
    H.bridge('text', Page=pid, In=H.work('texts.txt'), Out=H.work('text_ids.txt'))
    text_ids = [l.strip() for l in open(H.work('text_ids.txt'), encoding='utf-8').read().splitlines() if l.strip()]
    H.bridge('write', Page=pid, In=H.work('strokes.txt'), Out=H.work('written.json'))
    r = H.load(H.work('written.json'))
    old = {k['id'] for k in r['before']['ink']}
    ids = [k['id'] for k in r['after']['ink'] if k['id'] not in old]
    with open(H.work(f'run-{time.strftime("%Y%m%d-%H%M%S")}.json'), 'w') as f:
        json.dump({'page': pid, 'ids': ids, 'text_ids': text_ids}, f)
    with open(SHEET, 'w', encoding='utf-8') as f:
        json.dump({'page': pid, 'cells': cells}, f)
    H.bridge('show', Page=pid)
    print(f'Practice sheet ready on that page: {len(rows)} characters, {len(cells)} boxes, down to y {top + len(rows) * CH:.0f}.')
    print('Now write in the boxes with your pen, then run: python setup_handwriting.py build')


def stroke_list(item):
    """Ink item -> list of (colour, width, points in page coordinates)."""
    pts = [p for s in item['strokes'] for p in s['pts']]
    mx, my = min(p[0] for p in pts), min(p[1] for p in pts)
    return [(s['color'], s['width'], [(p[0] - mx + item['x'], p[1] - my + item['y'], p[2]) for p in s['pts']]) for s in item['strokes']]


def thin(s, step):
    out = [s[0]]
    for p in s[1:-1]:
        if math.dist(p[:2], out[-1][:2]) >= step:
            out.append(p)
    return out + [s[-1]] if len(s) > 1 else [s[0], (s[0][0] + .02, s[0][1] + .02, s[0][2])]


def cmd_build(a):
    if not os.path.exists(SHEET):
        sys.exit('No practice sheet found. Run: python setup_handwriting.py sheet')
    sh = H.load(SHEET)
    page = H.load(a.export) if a.export else H.export(sh['page'])
    cells = sh['cells']
    mine = collections.defaultdict(list)  # cell index -> [(colour, width, pts)]
    unused, colours, widths = 0, collections.Counter(), []
    for item in page['ink']:
        if not item['strokes']:
            continue
        for col, wid, pts in stroke_list(item):
            if col.upper() == GUIDE or len(pts) < 2:
                continue
            cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
            hit = next((i for i, c in enumerate(cells) if c['x'] <= cx < c['x'] + c['w'] and c['y'] <= cy < c['y'] + c['h']), None)
            if hit is None:
                unused += 1
                continue
            mine[hit].append((col, wid, pts))
            colours[col] += 1
            widths.append(wid)
    if not mine:
        sys.exit('Nothing is written in the boxes yet.')
    # one unit = the height of a digit
    dh = [cells[i]['base'] - min(p[1] for _, _, pts in st for p in pts) for i, st in mine.items() if cells[i]['ch'].isdigit()]
    if len(dh) < 5:
        sys.exit('Write some digits (0 to 9) first. They are used to measure the size of your writing.')
    unit = statistics.median(dh)
    glyphs = {}
    for i, st in sorted(mine.items()):
        c = cells[i]
        if len(st) > 8:
            continue
        allp = [p for _, _, pts in st for p in pts]
        x0 = min(p[0] for p in allp)
        if (max(p[0] for p in allp) - x0) > 3.5 * unit or (c['base'] - min(p[1] for p in allp)) > 3.2 * unit:
            print(f'  skipped a messy "{c["ch"]}" sample (it is far bigger than the rest)')
            continue
        v = [[[round((p[0] - x0) / unit, 4), round((p[1] - c['base']) / unit, 4), round(p[2], 3)] for p in thin(pts, .03 * unit)] for _, _, pts in st]
        glyphs.setdefault(c['ch'], []).append(v)
    for cap, src in ALIAS.items():
        if cap not in glyphs and src in glyphs:
            out = []
            for v in glyphs[src]:
                top = -min(p[1] for s in v for p in s)
                k = 1 / top if top > .05 else 1
                out.append([[[round(x * k, 4), round(y * k, 4), p] for x, y, p in s] for s in v])
            glyphs[cap] = out
    here = os.path.dirname(os.path.abspath(__file__))
    json.dump(glyphs, open(os.path.join(here, 'glyphs.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    style = {'color': colours.most_common(1)[0][0], 'width': round(statistics.median(widths), 2)}
    json.dump(style, open(os.path.join(here, 'style.json'), 'w'))
    print(f'Built {len(glyphs)} characters, {sum(map(len, glyphs.values()))} versions. Pen: colour {style["color"]}, width {style["width"]}.')
    if unused:
        print(f'  ({unused} strokes were outside the boxes and ignored)')
    wanted = {c['ch'] for c in cells}
    missing = [ch for ch in sorted(wanted) if ch not in glyphs]
    if missing:
        print('Not written yet:', ' '.join(missing))
    few = [ch for ch, v in sorted(glyphs.items()) if len(v) < 3 and ch in wanted]
    if few:
        print('Fewer than 3 versions (write a few more in the empty boxes, then build again):', ' '.join(few))
    preview(glyphs, H.work('alphabet.png'))
    print('Look at your alphabet:', H.work('alphabet.png'))


def preview(glyphs, path, z=34):
    from PIL import Image, ImageDraw
    keys = sorted(glyphs)
    per, cw = 5, 4.2
    img = Image.new('RGB', (int(per * 2 * cw * z * .55) + 60, 90 + (len(keys) + 1) // 2 * int(z * 2.6)), 'white')
    g = ImageDraw.Draw(img)
    for n, ch in enumerate(keys):
        col, row = n % 2, n // 2
        ox, oy = 20 + col * (img.width // 2), 60 + row * int(z * 2.6) + z * 1.4
        for j, v in enumerate(glyphs[ch][:per]):
            w = max(p[0] for s in v for p in s)
            for s in v:
                g.line([(ox + 30 + j * z * 1.9 + p[0] * z, oy + p[1] * z) for p in s], fill='#CC0066', width=2)
        g.text((ox, oy - 8), ch, fill='black')
    img.save(path)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('sheet'); p.add_argument('--level', type=int, choices=(1, 2), default=1)
    p.add_argument('--page', default='current'); p.add_argument('--y', type=float, default=40); p.set_defaults(f=cmd_sheet)
    p = sub.add_parser('build'); p.add_argument('--export', help='(testing) read this exported page file instead of OneNote'); p.set_defaults(f=cmd_build)
    a = ap.parse_args()
    a.f(a)
