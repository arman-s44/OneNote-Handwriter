"""Writes maths into OneNote as real pen ink, in your own handwriting (built by setup_handwriting.py).

An AI (or you) runs this; see README.md and AI_INSTRUCTIONS.md for the workflow.
    python handwriter.py pages [filter]
    python handwriter.py read  PAGE [--official]
    python handwriter.py write plan.json [--dry-run] [--force]     (plan.json can be the word: clipboard)
    python handwriter.py undo
PAGE is a page id, a page name, part of "notebook / section / name", or "current".
All coordinates are page points (1/72 inch), y downwards, exactly as OneNote stores them.
"""
import argparse, glob, html, json, math, os, random, re, subprocess, sys, time

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, 'work')
BRIDGE = os.path.join(HERE, 'onenote_bridge.ps1')
PINK, PEN = 'CC0066', .99  # pen colour and width; replaced by style.json, which setup_handwriting.py measures from your own pen
sys.stdout.reconfigure(encoding='utf-8')


def bridge(cmd, **kw):
    args = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', BRIDGE, cmd]
    for k, v in kw.items():
        args += ['-' + k, str(v)]
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode or r.stderr.strip():
        sys.exit('OneNote error:\n' + (r.stderr or r.stdout).strip())
    return r.stdout.strip()


def work(name):
    os.makedirs(WORK, exist_ok=True)
    return os.path.join(WORK, name)


def load(path):
    with open(path, encoding='utf-8-sig') as f:
        return json.load(f)


def parse_plan(text):
    """JSON from a file or from an AI's chat reply: tolerates ``` fences and chatter around the JSON."""
    text = text.strip().lstrip('﻿')
    m = re.search(r'```(?:json)?\s*(.*?)```', text, re.S)
    if m:
        text = m.group(1)
    elif not text.startswith('{'):
        text = text[text.find('{'):text.rfind('}') + 1]
    try:
        return json.loads(text)
    except ValueError as e:
        sys.exit(f'The plan is not valid JSON ({e}). Ask the AI to send it again as plain JSON.')


def load_plan(src):
    if src.lower() == 'clipboard':
        r = subprocess.run(['powershell', '-NoProfile', '-Command', '[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw'],
                           capture_output=True, encoding='utf-8')
        return parse_plan(r.stdout)
    with open(src, encoding='utf-8-sig') as f:
        return parse_plan(f.read())


def find_page(q):
    bridge('list', Out=work('pages.json'))
    pages = load(work('pages.json'))
    full = lambda p: p['path'] + ' / ' + p['name']
    hits = ([p for p in pages if p['id'] == q] or [p for p in pages if q == 'current' and p['current']]
            or [p for p in pages if p['name'].strip().lower() == q.lower()]
            or [p for p in pages if q.lower() in full(p).lower()])
    if len(hits) != 1:
        sys.exit(f'{len(hits)} pages match "{q}":\n' + '\n'.join(full(p) + '   ' + p['id'] for p in hits[:30]))
    print('Page:', full(hits[0]))
    return hits[0]['id']


# ---------------------------------------------------------------- handwriting

GLYPHS = load(os.path.join(HERE, 'glyphs.json')) if os.path.exists(os.path.join(HERE, 'glyphs.json')) else {}
if os.path.exists(os.path.join(HERE, 'style.json')):
    _style = load(os.path.join(HERE, 'style.json'))
    PINK, PEN = _style.get('color', PINK), _style.get('width', PEN)
WORDS = {'sin', 'cos', 'tan', 'sec', 'cosec', 'cot', 'ln', 'log', 'exp', 'sinh', 'cosh', 'tanh', 'arcsin', 'arccos',
         'arctan', 'arsinh', 'arcosh', 'artanh', 'lim', 'Re', 'Im', 'arg', 'max', 'min', 'det'}
SYMBOLS = {'int': '∫', 'sum': 'Σ', 'theta': 'θ', 'pi': 'π', 'alpha': 'α', 'beta': 'β', 'gamma': 'γ', 'lambda': 'λ',
           'mu': 'μ', 'phi': 'φ', 'omega': 'ω', 'Delta': 'Δ', 'infty': '∞', 'times': '×', 'cdot': '·', 'pm': '±',
           'div': '÷', 'le': '≤', 'leq': '≤', 'ge': '≥', 'geq': '≥', 'ne': '≠', 'neq': '≠', 'to': '→', 'approx': '≈',
           'rightarrow': '→', 'Rightarrow': '⇒', 'implies': '⇒', 'therefore': '∴', 'degree': '°', 'tick': '✓',
           'lt': '<', 'gt': '>', 'lbrace': '{', 'rbrace': '}'}
OPERATORS = set('=+-×÷<>≤≥≠±→⇒≈')
OPEN, CLOSE = '([{', ')]}'
last_variant = {}


class Box:
    """Strokes around a baseline at y=0, starting at x=0. up/down: extent above/below the baseline."""

    def __init__(self, strokes=(), w=0.0, up=0.0, down=0.0):
        self.s, self.w, self.up, self.down, self.eq = list(strokes), w, up, down, None

    def add(self, o, x, y=0.0, k=1.0):
        self.s += [[(a * k + x, b * k + y, p) for a, b, p in s] for s in o.s]
        self.w = max(self.w, x + o.w * k)
        self.up, self.down = max(self.up, o.up * k - y), max(self.down, o.down * k + y)


def measure(strokes):
    xs = [p[0] for s in strokes for p in s]
    ys = [p[1] for s in strokes for p in s]
    return Box([[(x - min(xs), y, p) for x, y, p in s] for s in strokes], max(xs) - min(xs), -min(ys), max(ys))


def glyph(ch, stretch=None):
    """One handwritten character: a random real sample, then slightly resized, slanted, turned and wobbled."""
    if ch not in GLYPHS:
        if not GLYPHS:
            sys.exit('There is no handwriting yet. Run setup_handwriting.py first (see README.md, step 3).')
        sys.exit(f'Your handwriting has no sample for "{ch}". Rewrite the line without it, '
                 'or add that character on the practice sheet and run: python setup_handwriting.py build')
    n = len(GLYPHS[ch])
    i = random.choice([j for j in range(n) if n < 2 or j != last_variant.get(ch)])
    last_variant[ch] = i
    kx, ky = random.uniform(.95, 1.07), random.uniform(.95, 1.06)
    slant, turn = random.uniform(-.05, .06), random.uniform(-.03, .03)
    ax, ay, fx, fy, dy = random.random() * 6, random.random() * 6, random.uniform(2, 4), random.uniform(2, 4), random.uniform(-.03, .03)
    out = []
    for s in GLYPHS[ch][i]:
        r = []
        for x, y, p in s:
            x2 = x * kx - y * slant - y * turn + .012 * math.sin(fx * y + ax)
            y2 = y * ky + x * turn + .012 * math.sin(fy * x + ay) + dy
            r.append((x2, y2, p))
        out.append(r)
    b = measure(out)
    if stretch:  # brackets grow to cover what is inside them
        up, down = stretch
        k = (up + down) / (b.up + b.down)
        kw = 1 + (k - 1) * .35
        b = measure([[(x * kw, (y + b.up) * k - up, p) for x, y, p in s] for s in b.s])
    return b


def rule(w):
    """A nearly straight hand-drawn line (fraction bar, root top)."""
    n, rise, bow, ph = max(6, int(w / .12)), random.uniform(-.018, .006), random.uniform(-.03, .03), random.random() * 6
    return [(w * i / n, rise * w * i / n + bow * math.sin(math.pi * i / n) + .008 * math.sin(5 * i / n + ph), .5) for i in range(n + 1)]


def tokenize(t):
    return re.findall(r'\\[A-Za-z]+|\\.|\s+|.', t)


class Parser:
    def __init__(self, tex):
        self.t, self.i = tokenize(tex.replace('−', '-').replace('*', '×')), 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def next(self):
        self.i += 1
        return self.t[self.i - 1]

    def arg(self):
        while self.peek() is not None and self.peek().isspace():
            self.next()
        if self.peek() is None:
            sys.exit('Something is missing at the end of: ' + ''.join(self.t))
        if self.peek() == '{':
            self.next()
            r = self.row('}')
            if self.peek() != '}':
                sys.exit('Missing } in: ' + ''.join(self.t))
            self.next()
            return r
        return self.atom()

    def raw_arg(self):
        self.next()
        depth, out = 1, ''
        while self.peek() is not None:
            c = self.next()
            depth += (c == '{') - (c == '}')
            if not depth:
                return out
            out += c
        sys.exit('Missing } in: ' + ''.join(self.t))

    def atom(self):
        c = self.next()
        if c == '{':
            self.i -= 1
            return self.arg()
        if c[0] == '\\' and len(c) > 1:
            n = c[1:]
            if n == 'frac':
                return frac(self.arg(), self.arg())
            if n == 'sqrt':
                return root(self.arg())
            if n == 'text':
                return word(self.raw_arg())
            if n == 'circle':
                return ring(self.arg())
            if n in WORDS:
                return word(n, .07)
            if n in SYMBOLS:
                return self.symbol(SYMBOLS[n])
            if n in ('{', '}', '%'):
                return self.symbol(n)
            if n in (',', ';', 'quad', ' '):
                return Box(w={'quad': 1.1}.get(n, .3))
            sys.exit(f'Unknown command {c}')
        return self.symbol(c)

    def symbol(self, c):
        if c in OPEN:
            inner = self.row(CLOSE)
            up, down = max(1.15, inner.up + .15), max(.18, inner.down + .15)
            b = Box()
            b.add(glyph(c, (up, down)), 0)
            b.add(inner, b.w + .1)
            if self.peek() and self.peek() in (')', ']') or self.peek() == '\\}':
                b.add(glyph(self.next()[-1], (up, down)), b.w + .1)
            return b
        return glyph(c)

    def row(self, stop=''):
        b, prev, tight = Box(), None, True
        while self.peek() is not None and self.peek() not in stop and not (self.peek() == '\\}' and '}' in stop and stop != '}'):
            c = self.peek()
            if c.isspace():
                self.next()
                continue
            sym = SYMBOLS.get(c[1:], c) if c[0] == '\\' else c
            is_op = sym in OPERATORS
            unary = is_op and prev in (None, 'op') and sym in '-±+'
            a = self.atom()
            is_big = sym in ('∫', 'Σ') or c == '\\lim'
            sup = sub = None
            while True:
                while self.peek() is not None and self.peek().isspace() and self.i + 1 < len(self.t) and self.t[self.i + 1] in '^_':
                    self.next()
                if self.peek() == '^' and sup is None:
                    self.next(); sup = self.arg()
                elif self.peek() == '_' and sub is None:
                    self.next(); sub = self.arg()
                else:
                    break
            if sup or sub:
                a = scripts(a, sup, sub, sym if is_big else '')
            if prev is None:
                gap = 0
            elif is_op:
                gap = .42 if unary else .28
            elif prev == 'op':
                gap = .24
            elif prev == 'unary':
                gap = .1
            elif prev == 'word' or c[1:] in WORDS or c in ('\\text', '\\int', '\\sum'):
                gap = .22
            else:
                gap = .17
            gap *= random.uniform(.8, 1.25)
            x = b.w + gap
            if sym == '=' and b.eq is None:
                b.eq = x
            b.add(a, x, random.uniform(-.025, .025))
            prev = 'unary' if unary else 'op' if is_op else 'word' if c[1:] in WORDS or c == '\\text' else 'x'
        return b


def word(t, gap=.1):
    b = Box()
    for c in t:
        if c == ' ':
            b.w += .42
        else:
            b.add(glyph(c), b.w + (gap * random.uniform(.7, 1.3) if b.w else 0), random.uniform(-.02, .02))
    return b


def frac(a, b):
    k = .86
    w = max(a.w, b.w) * k + .34
    r = Box()
    r.add(measure([[(x, y - .38, p) for x, y, p in rule(w)]]), 0)
    r.add(a, (w - a.w * k) / 2 + random.uniform(-.04, .04), -.38 - .17 - a.down * k, k)
    r.add(b, (w - b.w * k) / 2 + random.uniform(-.04, .04), -.38 + .19 + b.up * k, k)
    return r


def root(a):
    up, down = max(a.up, .9) + .2, max(a.down, 0) + .06
    h, x0 = up + down, .42
    line = rule(a.w + .25)
    pts = [(0, down - h * .42), (.08, down - h * .46), (.2, down - .12), (.25, down), (.3, down - h * .4), (x0, -up)]
    pen = []
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        pen += [(xa + (xb - xa) * i / 5, ya + (yb - ya) * i / 5, .5) for i in range(5)]
    pen += [(x + x0, y - up, p) for x, y, p in line]
    r = Box()
    r.add(measure([pen]), 0)
    r.add(a, x0 + .1)
    return r


def ring(a):
    """Question label in a circle."""
    cx, cy = a.w / 2, (a.down - a.up) / 2
    rx, ry, t0 = a.w / 2 + .42, (a.up + a.down) / 2 + .36, random.uniform(-2, -1.4)
    r = Box()
    r.add(a, 0)
    r.s.append([(cx + rx * (1 + .02 * i / 40) * math.cos(t0 - 6.6 * i / 40), cy + ry * math.sin(t0 - 6.6 * i / 40), .5) for i in range(41)])
    return measure(r.s)


def scripts(a, sup, sub, big):
    k = .62
    r = Box()
    r.add(a, 0)
    if big in ('Σ', '\\lim'):
        if sup:
            r.add(sup, max(0, (a.w - sup.w * k) / 2), -a.up - .14 - sup.down * k, k)
        if sub:
            r.add(sub, max(0, (a.w - sub.w * k) / 2), a.down + .14 + sub.up * k, k)
        return r
    if sup:
        low = -max(.62, a.up - .3)
        r.add(sup, a.w + .07, low - sup.down * k, k)
    if sub:
        r.add(sub, a.w + (-.05 if big else .06), (a.down - .05 if big else .3) + (.0 if big else sub.up * k - .42), k)
    return r


def typeset(tex):
    p = Parser(tex)
    b = p.row()
    if p.peek() is not None:
        sys.exit(f'Unexpected "{p.peek()}" in: {tex}')
    return b


def layout(block):
    """Block {x, y, lines, size?, width?} -> page-point strokes and a bounding box. y is the top of the first line."""
    if 'graph' in block:
        return graph_block(block['graph'])
    size, x0, y = block.get('size', 17), block['x'], block['y']
    rows = []
    for ln in block['lines']:
        ln = {'tex': ln} if isinstance(ln, str) else ln
        b = typeset(ln['tex'])
        rows.append((b, ln.get('indent', 0)))
    col = None  # a line that starts with = sits under the = of the line above
    for n, (b, i) in enumerate(rows):
        if b.eq == 0 and col is not None and not i:
            rows[n] = (b, max(0, col + random.uniform(-.12, .12)))
        elif b.eq is not None:
            col = b.eq + i
    need = max(b.w + i for b, i in rows) * size
    if block.get('width') and need > block['width']:
        size *= block['width'] / need
        print(f'  block at ({x0}, {y}) shrunk to size {size:.1f} to fit the width')
        if size < 10:
            print('  WARNING: that is small. Split the long line or give it more width.')
    out, gap = [], block.get('gap', .5)
    for (b, ind), ln in zip(rows, block['lines']):
        base = ln['base'] if isinstance(ln, dict) and 'base' in ln else y + b.up * size  # base: sit on a ruled line
        drift, ph, amp = random.uniform(-.014, .008), random.random() * 6, random.uniform(.01, .035)
        for s in b.s:
            cx = sum(p[0] for p in s) / len(s)
            dy = cx * drift + amp * math.sin(cx * .9 + ph)
            out.append([(x0 + (px + ind) * size, base + (py + dy) * size, p) for px, py, p in s])
        y = base + (b.down + gap) * size * random.uniform(.97, 1.06)
    return out, extent(out)


def graph_block(g):
    """A hand-drawn graph. g: x, y (top left of the plot), w, h, xmin, xmax, ymin, ymax,
    curves [{fn: "tan(x)", from?, to?}], asymptotes [x, ...], hlines [y, ...] (dashed),
    xticks/yticks [{at, label}] (tex labels), xlabel, ylabel, labels [{tex, x, y}] in graph units, points [{x, y}], size."""
    X0, Y0, W, H = g['x'], g['y'], g['w'], g['h']
    xa, xb, ya, yb = g['xmin'], g['xmax'], g['ymin'], g['ymax']
    size = g.get('size', 13)
    px = lambda x: X0 + (x - xa) / (xb - xa) * W
    py = lambda y: Y0 + (yb - y) / (yb - ya) * H
    out = []

    def wobbly(pts, amp=.35):
        """Nearly-smooth line through page points, nudged sideways a touch like a real pen."""
        ph, f = random.random() * 6, random.uniform(.05, .09)
        r, d = [], 0.0
        for i, (x, y) in enumerate(pts):
            if i:
                d += math.hypot(x - pts[i - 1][0], y - pts[i - 1][1])
            r.append((x + amp * math.sin(d * f + ph), y + amp * math.cos(d * f * 1.3 + ph), .5))
        return r

    def line(a, b, n=None):
        n = n or max(4, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 6))
        return wobbly([(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)], .25)

    def dashed(a, b, dash=7, gap=5):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        t = 0.0
        while t < L:
            t2 = min(L, t + dash)
            u = lambda s: (a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L)
            out.append(line(u(t), u(t2), 3))
            t = t2 + gap

    def label(tex, cx, cy, anchor='c'):
        """cy = vertical centre of the label."""
        b = typeset(tex)
        w, mid = b.w * size, (b.down - b.up) / 2 * size
        ox = cx - (w / 2 if anchor == 'c' else w if anchor == 'r' else 0)
        for s in b.s:
            out.append([(ox + x * size, cy - mid + y * size, p) for x, y, p in s])

    # axes, crossing at (0, 0) when that is inside the plot, with arrow heads
    ax_y = py(0) if ya < 0 < yb else py(ya)
    ax_x = px(0) if xa < 0 < xb else px(xa)
    out.append(line((X0 - 4, ax_y), (X0 + W + 4, ax_y)))
    out.append(wobbly([(X0 + W - 6, ax_y - 3.5), (X0 + W + 4, ax_y), (X0 + W - 6, ax_y + 3.5)], .1))
    out.append(line((ax_x, Y0 + H + 4), (ax_x, Y0 - 4)))
    out.append(wobbly([(ax_x - 3.5, Y0 + 6), (ax_x, Y0 - 4), (ax_x + 3.5, Y0 + 6)], .1))
    label(g.get('xlabel', 'x'), X0 + W + 12, ax_y + 1)
    label(g.get('ylabel', 'y'), ax_x + 1, Y0 - 12)
    for t in g.get('xticks', []):
        out.append(line((px(t['at']), ax_y - 3), (px(t['at']), ax_y + 3), 3))
        label(t['label'], px(t['at']), ax_y + 4 + size * 1.25)
    for t in g.get('yticks', []):
        out.append(line((ax_x - 3, py(t['at'])), (ax_x + 3, py(t['at'])), 3))
        label(t['label'], ax_x - 6, py(t['at']), 'r')
    if (xa < 0 < xb) and (ya < 0 < yb) and g.get('origin', True):
        label('O', ax_x - 9, ax_y + size * .8)
    for x in g.get('asymptotes', []):
        dashed((px(x), Y0 - 2), (px(x), Y0 + H + 2))
    for y in g.get('hlines', []):
        dashed((X0, py(y)), (X0 + W, py(y)))
    env = {k: getattr(math, k) for k in dir(math) if not k.startswith('_')}
    for c in g.get('curves', []):
        f = eval('lambda x: ' + c['fn'], dict(env, __builtins__={}))
        lo, hi = eval(str(c.get('from', xa)), {'__builtins__': {}}, env), eval(str(c.get('to', xb)), {'__builtins__': {}}, env)
        n = int(c.get('n', 500))
        seg = []
        for i in range(n + 1):
            x = lo + (hi - lo) * i / n
            try:
                y = f(x)
            except (ValueError, ZeroDivisionError, OverflowError):
                y = None
            if y is not None and ya - .15 * (yb - ya) <= y <= yb + .15 * (yb - ya):
                seg.append((px(x), min(max(py(y), Y0 - 3), Y0 + H + 3)))
            else:
                if len(seg) > 2:
                    out.append(wobbly(seg, .3))
                seg = []
        if len(seg) > 2:
            out.append(wobbly(seg, .3))
    for p in g.get('points', []):
        cx, cy = px(p['x']), py(p['y'])
        out.append([(cx + 2.2 * math.cos(t / 8 * 6.5), cy + 2.2 * math.sin(t / 8 * 6.5), .5) for t in range(9)])
    for l in g.get('labels', []):
        label(l['tex'], px(l['x']), py(l['y']), l.get('anchor', 'c'))
    return out, extent(out)


def extent(strokes):
    xs = [p[0] for s in strokes for p in s]
    ys = [p[1] for s in strokes for p in s]
    return min(xs), min(ys), max(xs), max(ys)


# ---------------------------------------------------------------- reading the page

def export(pid):
    for f in glob.glob(work('img*.*')):
        os.remove(f)
    bridge('export', Page=pid, Out=work('page.json'))
    page = load(work('page.json'))
    boxes, page['texts'] = page['texts'], []
    for b in boxes:
        place_items(b, page)
    return page


def place_items(box, page):
    """Works out where each line and picture inside a text box sits (OneNote only gives the box itself).

    Items stack from the top. Picture heights are known; text heights are estimated, then scaled so the
    total matches the real height of the box.
    """
    if 'x' not in box:  # the page title has no position; it always sits here
        box.update(x=36, y=14, w=300, h=50)
    font = ImageFont.truetype('calibri.ttf', 44)
    for i in box['items']:
        i['x'] = box['x'] + 27 * max(0, i['depth'] - 1 - i['cell'])
        if 'file' not in i:
            i['text'] = html.unescape(re.sub('<[^>]+>', '', re.sub(r'<br\s*/?>', '\n', i['text'])))
            room = max(40, box['x'] + box['w'] - i['x'])
            i['h'] = 13.43 * sum(max(1, math.ceil(font.getlength(p) / 4 / room)) for p in i['text'].split('\n'))
    fixed = sum(i['h'] for i in box['items'] if 'file' in i)
    loose = sum(i['h'] for i in box['items'] if 'file' not in i)
    k = (box['h'] - fixed) / loose if loose else 1
    if (box['kind'] == 'Outline' and loose and not .85 < k < 1.2) or any(i['cell'] for i in box['items']):
        page['unsure'] = True
    y = box['y']
    for i in box['items']:
        i['y'] = y
        if 'file' in i:
            page['images'].append({n: i[n] for n in ('x', 'y', 'w', 'h', 'file')})
        else:
            i['h'] *= max(.5, k)
            if i['text'].strip():
                w = max(font.getlength(p) / 4 for p in i['text'].split('\n'))
                page['texts'].append({'x': i['x'], 'y': y, 'w': min(w, box['w']), 'h': i['h'], 'text': i['text'], 'wrap': box['w']})
        y += i['h']


def ink_lines(k):
    pts = [p for s in k['strokes'] for p in s['pts']]
    mx, my = min(p[0] for p in pts), min(p[1] for p in pts)
    for s in k['strokes']:
        h = s['width'] / 2
        yield s, [(p[0] - mx + k['x'] + h, p[1] - my + k['y'] + h) for p in s['pts']]


def draw(page, box, path, extra=(), z=1.8, grid=True):
    """Draws the page exactly in page points, with a grid so positions can be read off."""
    x0, y0, x1, y1 = box
    im = Image.new('RGB', (int((x1 - x0) * z), int((y1 - y0) * z)), 'white')
    g = ImageDraw.Draw(im)
    small, text = ImageFont.truetype('arial.ttf', 12), ImageFont.truetype('calibri.ttf', int(11 * z))
    for i in page['images']:
        if i['y'] > y1 or i['y'] + i['h'] < y0:
            continue
        pic = Image.open(i['file']).convert('RGBA').resize((max(1, int(i['w'] * z)), max(1, int(i['h'] * z))))
        im.paste(pic, (int((i['x'] - x0) * z), int((i['y'] - y0) * z)), pic)
    for t in page['texts']:
        if 'x' in t and t['y'] <= y1 and t['y'] + t['h'] >= y0:
            a, b = (t['x'] - x0) * z, (t['y'] - y0) * z
            g.rectangle([a, b, a + t['w'] * z, b + t['h'] * z], outline='#bbbbff')
            g.multiline_text((a, b), wrap(t['text'], text, t['wrap'] * z), fill='black', font=text, spacing=2)
    if grid:  # blended in darker-only, so it never hides printed text
        lines = Image.new('RGB', im.size, 'white')
        q = ImageDraw.Draw(lines)
        for y in range(math.ceil(y0 / 50) * 50, int(y1), 50):
            q.line([(0, (y - y0) * z), (im.width, (y - y0) * z)], fill='#c8d8e8')
            q.text((1, (y - y0) * z), str(y), fill='#4477aa', font=small)
        for x in range(math.ceil(x0 / 50) * 50, int(x1), 50):
            q.line([(x - x0) * z, 0, (x - x0) * z, im.height], fill='#e8eef4')
            q.text(((x - x0) * z + 2, 0), str(x), fill='#4477aa', font=small)
        im.paste(ImageChops.darker(im, lines))
    for k in page['ink']:
        if k['strokes'] and k['y'] <= y1 and k['y'] + k['h'] >= y0:
            for s, p in ink_lines(k):
                p = [((a - x0) * z, (b - y0) * z) for a, b in p]
                g.line(p if len(p) > 1 else p * 2, fill='#' + s['color'], width=max(1, round(s['width'] * z)), joint='curve')
    for s in extra:
        g.line([((p[0] - x0) * z, (p[1] - y0) * z) for p in s], fill='#' + PINK, width=max(1, round(PEN * z)), joint='curve')
    im.save(path)


def wrap(t, font, room):
    out = []
    for para in t.split('\n'):
        line = ''
        for w in para.split(' '):
            if line and font.getlength(line + ' ' + w) > room:
                out.append(line)
                line = w
            else:
                line = (line + ' ' + w).strip()
        out.append(line)
    return '\n'.join(out)


def page_extent(page):
    b = [i for k in ('ink', 'images', 'texts') for i in page[k] if 'x' in i]
    if not b:
        return 0, 0, 620, 700
    return (min(0, min(i['x'] for i in b)), min(0, min(i['y'] for i in b)),
            max(620, max(i['x'] + i['w'] for i in b) + 40), max(i['y'] + i['h'] for i in b) + 200)


def cmd_read(a):
    t = time.time()
    pid = find_page(a.page)
    page = export(pid)
    x0, y0, x1, y1 = page_extent(page)
    for f in glob.glob(work('view*.png')):
        os.remove(f)
    y, n = y0, 0
    z = max(1.2, min(1.8, 1500 / (x1 - x0)))
    while y < y1 - (30 if n else 0):
        n += 1
        draw(page, (x0, y, x1, min(y1, y + 800)), work(f'view{n}.png'), z=z)
        print(work(f'view{n}.png'), f'y {y:.0f} to {min(y1, y + 800):.0f}')
        y += 780
    print('Page id:', pid)
    print(f"{len(page['ink'])} pen strokes, {len(page['images'])} pictures, {len(page['texts'])} text boxes")
    for i in page['images']:
        print('  picture x {x:.0f} y {y:.0f} w {w:.0f} h {h:.0f}'.format(**i))
    for i in page['texts']:
        if 'x' in i:
            print('  text    x {x:.0f} y {y:.0f} w {w:.0f} h {h:.0f}'.format(**i), repr(i['text'][:200]))
    if page.get('unsure'):
        print('NOTE: text positions on this page are estimates. Compare with the --official pictures before choosing where to write.')
    if a.official:
        print(bridge('render', Page=pid, Out=WORK))
    print(f'read in {time.time() - t:.1f}s')


# ---------------------------------------------------------------- writing

def no_rules(pic):
    """Blanks out ruled answer lines (dark for over half the width), which are there to be written on."""
    row = pic.point(lambda v: 255 if v < 170 else 0).resize((1, pic.height), Image.BOX).load()
    g = ImageDraw.Draw(pic)
    for y in range(pic.height):
        if row[0, y] > 128:
            g.rectangle([0, y - 2, pic.width, y + 2], fill=255)
    return pic


def overlaps(page, blocks):
    """Existing pen strokes or text that a new block would sit on top of."""
    bad = []
    for n, (strokes, _) in enumerate(blocks, 1):
        mine = [extent([s]) for s in strokes]
        hit = 0
        for k in page['ink'] + [t for t in page['texts'] if 'x' in t]:
            hit += any(m[0] < k['x'] + k['w'] and m[2] > k['x'] and m[1] < k['y'] + k['h'] and m[3] > k['y'] for m in mine)
        if hit:
            bad.append(f'block {n} touches {hit} thing(s) already on the page')
    for i in page['images']:  # writing on blank parts of a worksheet is fine, writing over its print is not
        pic = None
        for n, (strokes, _) in enumerate(blocks, 1):
            hit = 0
            for s in strokes:
                m = extent([s])
                if m[0] < i['x'] + i['w'] and m[2] > i['x'] and m[1] < i['y'] + i['h'] and m[3] > i['y']:
                    if pic is None:
                        src = Image.open(i['file']).convert('RGBA')
                        pic = no_rules(Image.alpha_composite(Image.new('RGBA', src.size, 'white'), src).convert('L'))
                    kx, ky = pic.width / i['w'], pic.height / i['h']
                    c = (max(0, int((m[0] - i['x']) * kx)), max(0, int((m[1] - i['y']) * ky)),
                         min(pic.width, int((m[2] - i['x']) * kx) + 1), min(pic.height, int((m[3] - i['y']) * ky) + 1))
                    hit += c[2] > c[0] and c[3] > c[1] and pic.crop(c).getextrema()[0] < 130
            if hit:
                bad.append(f'block {n} covers printed text or a diagram ({hit} strokes)')
    for i in range(len(blocks)):
        for j in range(i):
            p, q = blocks[i][1], blocks[j][1]
            if p[0] < q[2] and p[2] > q[0] and p[1] < q[3] and p[3] > q[1]:
                bad.append(f'blocks {j + 1} and {i + 1} overlap')
    return bad


def cmd_write(a):
    t = time.time()
    plan = load_plan(a.plan)
    random.seed(plan.get('seed'))
    pid = find_page(plan['page'])
    page = export(pid)
    blocks = [layout(b) for b in plan['blocks']]
    for n, (s, e) in enumerate(blocks, 1):
        print(f'  block {n}: {len(s)} strokes, x {e[0]:.0f} to {e[2]:.0f}, y {e[1]:.0f} to {e[3]:.0f}')
    texts = plan.get('texts', [])  # typed OneNote text boxes: {x, y, width, size?, text}; \n starts a new line
    boxes = []
    for tb in texts:
        n_lines = sum(max(1, math.ceil(len(l) * tb.get('size', 12) * .5 / tb['width'])) for l in tb['text'].split('\n'))
        h = n_lines * tb.get('size', 12) * 1.45 + 6
        boxes.append(([[(tb['x'], tb['y'], .5), (tb['x'] + tb['width'], tb['y'], .5), (tb['x'] + tb['width'], tb['y'] + h, .5), (tb['x'], tb['y'] + h, .5)]],
                      (tb['x'], tb['y'], tb['x'] + tb['width'], tb['y'] + h)))
    strokes = [s for b, _ in blocks for s in b]
    allb = blocks + boxes
    x0, y0, x1, y1 = extent([s for b, _ in allb for s in b])
    view = (min(0, x0 - 20), max(0, y0 - 60), max(620, x1 + 30), y1 + 40)
    bad = overlaps(page, allb)
    for b in bad:
        print('OVERLAP:', b)
    if a.dry_run or (bad and not a.force):
        draw(page, view, work('preview.png'), strokes)
        print('Nothing written. Preview:', work('preview.png'))
        return
    rows = []
    h = PEN / 2
    text_ids = []
    if texts:
        with open(work('texts.txt'), 'w', encoding='utf-8') as f:
            for tb in texts:
                f.write(f"{tb['x']}|{tb['y']}|{tb['width']}|{tb.get('size', 12)}|{tb['text'].replace(chr(10), chr(92) + 'n')}\n")
        bridge('text', Page=pid, In=work('texts.txt'), Out=work('text_ids.txt'))
        text_ids = [l.strip() for l in open(work('text_ids.txt'), encoding='utf-8').read().splitlines() if l.strip()]
        print(f'  typed text boxes added: {len(text_ids)} of {len(texts)}')
    for s in strokes:
        e = extent([s])
        pts = ' '.join(f'{x - e[0] + h:.3f},{y - e[1] + h:.3f},{p:.2f}' for x, y, p in s)
        rows.append(((e[0] - h, e[1] - h, e[2] - e[0] + PEN, e[3] - e[1] + PEN), pts))
    with open(work('strokes.txt'), 'w') as f:
        for (x, y, w, hh), pts in rows:
            f.write(f'{x:.3f} {y:.3f} {w:.3f} {hh:.3f} {PEN} {PINK}|{pts}\n')
    t1 = time.time()
    bridge('write', Page=pid, In=work('strokes.txt'), Out=work('written.json'))
    t2 = time.time()
    r = load(work('written.json'))
    old = {k['id'] for k in r['before']['ink']}
    new = [k for k in r['after']['ink'] if k['id'] not in old]
    # Match by position and size, so ink added by hand at the same moment is never mistaken for ours.
    ids, missing = [], 0
    for (x, y, w, hh), _ in rows:
        m = next((k for k in new if abs(k['x'] - x) < .3 and abs(k['y'] - y) < .3 and abs(k['w'] - w) < .5 and abs(k['h'] - hh) < .5), None)
        if m:
            new.remove(m)
            ids.append(m['id'])
        else:
            missing += 1
    lost = len(old - {k['id'] for k in r['after']['ink']})
    with open(work(f'run-{time.strftime("%Y%m%d-%H%M%S")}.json'), 'w') as f:
        json.dump({'page': pid, 'ids': ids, 'text_ids': text_ids}, f)
    draw(export(pid), view, work('check.png'), grid=False)
    bridge('show', Page=pid)
    print(f'CHECK: {len(ids)} of {len(rows)} strokes landed in the right place, {missing} missing, {lost} existing strokes changed')
    print('Look at:', work('check.png'))
    print(f'writing took {t2 - t1:.1f}s, whole run {time.time() - t:.1f}s')


def cmd_undo(a):
    """Removes only the strokes made by the most recent write."""
    runs = sorted(glob.glob(work('run-*.json')))
    if not runs:
        sys.exit('Nothing to undo.')
    run = load(runs[-1])
    there = {k['id'] for k in export(run['page'])['ink']}
    ids = [i for i in run['ids'] if i in there]
    tids = run.get('text_ids', [])
    with open(work('remove.txt'), 'w') as f:
        f.write('\n'.join(ids + tids))
    if ids or tids:
        bridge('remove', Page=run['page'], In=work('remove.txt'))
    os.remove(runs[-1])
    print(f'removed {len(ids)} strokes and {len(tids)} typed text boxes written by the last run')


def cmd_pages(a):
    bridge('list', Out=work('pages.json'))
    for p in load(work('pages.json')):
        line = p['path'] + ' / ' + p['name']
        if (a.filter or '').lower() in line.lower():
            print(('* ' if p['current'] else '  ') + line)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('pages'); p.add_argument('filter', nargs='?'); p.set_defaults(f=cmd_pages)
    p = sub.add_parser('read'); p.add_argument('page'); p.add_argument('--official', action='store_true'); p.set_defaults(f=cmd_read)
    p = sub.add_parser('write'); p.add_argument('plan'); p.add_argument('--dry-run', action='store_true'); p.add_argument('--force', action='store_true'); p.set_defaults(f=cmd_write)
    p = sub.add_parser('undo'); p.set_defaults(f=cmd_undo)
    a = ap.parse_args()
    a.f(a)
