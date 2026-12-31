#!/usr/bin/env python3
"""問題の図（グラフ・模式図）を SVG で書く小さな道具。依存なし。

できる SVG は class="dg ch"（Fig(…, paper=True) なら "dg ch pp"：ダークでも白い紙の上に描く）。色は css/style.css のクラスで塗るので、明暗の設定に合わせて変わる
（色を直接書かない）。使えるクラス：
  線の色   s0（灰）s1（青）s2（赤）s3（黄土）s4（紫）sk（文字色）   線の太さ w1・w2・w3   破線 dash・dot2
  塗り     f0（文字色）f1〜f4（線の色と同じ）fw（背景色）fl（灰）
           b1 青 b2 赤 b3 橙 b4 紫 b5 緑 b6 濃い緑 b7 黄 b8 灰 b9 桃 b10 青緑 b11 茶（淡い色）
  線なし   nos
  文字     既定は中央寄せ・太字13px。ts 左寄せ・te 右寄せ・tn 普通の太さ・tk 目盛り（11px）・tl 大きめ
           c1〜c4 色付き
文字の中の _{…} は下付き、^{…} は上付きになる（例 'O_{2}'、'Ca^{2+}'）。

使い方：
  from figlib import Fig
  f = Fig(420, 280)
  ax = f.axes(box=(56, 16, 340, 210), x=(0, 20), y=(0, 150), xticks=range(0, 21, 5), yticks=range(0, 151, 50),
              xlabel='群れの大きさ（羽）', ylabel='時間（分）')
  ax.curve(lambda n: 120 / n, 2, 20, cls='s1 w2')
  ax.line([(0, 0), (20, 24)], cls='s2 w2 dash')
  ax.points([(5, 30), (10, 20)], marker='o', cls='s1', fill='f1')
  ax.text(18, 120 / 18, '警戒', dx=6, dy=-6, cls='ts c1')
  f.save('q-fig.svg')
"""
import math
import re
from xml.sax.saxutils import escape

__all__ = ['Fig', 'Axes', 'nice_ticks']


def _num(v):
    s = f'{v:.2f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def rich(text):
    """'O_{2}' → 下付きの tspan。^{…} は上付き"""
    out, pos = [], 0
    for m in re.finditer(r'([_^])\{([^{}]*)\}', text):
        out.append(escape(text[pos:m.start()]))
        sh = 'sub' if m.group(1) == '_' else 'super'
        out.append(f'<tspan baseline-shift="{sh}" font-size="75%">{escape(m.group(2))}</tspan>')
        pos = m.end()
    out.append(escape(text[pos:]))
    return ''.join(out)


def _cls(c):
    return f' class="{c}"' if c else ''


class Fig:
    def __init__(self, w, h, paper=False):
        """paper=True：ダークでも白い紙の上にライトの色で描く（本文が「黒塗り」「白丸」など色で意味を決めている図）"""
        self.w, self.h = w, h
        self.paper = paper
        self.items = []

    # ---- 基本の図形（座標は SVG のピクセル）
    def raw(self, s):
        self.items.append(s)
        return self

    def line(self, x1, y1, x2, y2, cls=''):
        return self.raw(f'<path d="M{_num(x1)} {_num(y1)}L{_num(x2)} {_num(y2)}"{_cls(cls)}/>')

    def polyline(self, pts, cls='', close=False):
        if not pts:
            return self
        d = 'M' + 'L'.join(f'{_num(x)} {_num(y)}' for x, y in pts) + ('Z' if close else '')
        return self.raw(f'<path d="{d}"{_cls(cls)}/>')

    def path(self, d, cls=''):
        return self.raw(f'<path d="{d}"{_cls(cls)}/>')

    def rect(self, x, y, w, h, cls='', rx=0):
        r = f' rx="{_num(rx)}"' if rx else ''
        return self.raw(f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" height="{_num(h)}"{r}{_cls(cls)}/>')

    def circle(self, x, y, r, cls=''):
        return self.raw(f'<circle cx="{_num(x)}" cy="{_num(y)}" r="{_num(r)}"{_cls(cls)}/>')

    def ellipse(self, x, y, rx, ry, cls=''):
        return self.raw(f'<ellipse cx="{_num(x)}" cy="{_num(y)}" rx="{_num(rx)}" ry="{_num(ry)}"{_cls(cls)}/>')

    def text(self, x, y, s, cls='', rotate=None):
        tr = f' transform="rotate({_num(rotate)} {_num(x)} {_num(y)})"' if rotate is not None else ''
        return self.raw(f'<text x="{_num(x)}" y="{_num(y)}"{tr}{_cls(cls)}>{rich(str(s))}</text>')

    def arrow(self, x1, y1, x2, y2, cls='sk', head=8, fill='f0', both=False):
        """矢印（先端は塗った三角）。cls は線、fill は先端の塗り"""
        self.line(x1, y1, x2, y2, cls)
        for (ax, ay, bx, by) in ([(x1, y1, x2, y2)] + ([(x2, y2, x1, y1)] if both else [])):
            a = math.atan2(by - ay, bx - ax)
            p1 = (bx - head * math.cos(a - 0.4), by - head * math.sin(a - 0.4))
            p2 = (bx - head * math.cos(a + 0.4), by - head * math.sin(a + 0.4))
            self.polyline([(bx, by), p1, p2], cls=f'{fill} nos', close=True)
        return self

    def marker(self, x, y, kind='o', size=4.5, cls='s1', fill='f1'):
        """点の印：o 丸・s 四角・^ 三角・v 逆三角・d ひし形・x ばつ。fill='fw' で白抜き"""
        c = f'{cls} {fill}'.strip()
        r = size
        if kind == 'o':
            return self.circle(x, y, r, c)
        if kind == 's':
            return self.rect(x - r, y - r, 2 * r, 2 * r, c)
        if kind == '^':
            return self.polyline([(x, y - r * 1.2), (x + r * 1.1, y + r * 0.8), (x - r * 1.1, y + r * 0.8)], c, close=True)
        if kind == 'v':
            return self.polyline([(x, y + r * 1.2), (x + r * 1.1, y - r * 0.8), (x - r * 1.1, y - r * 0.8)], c, close=True)
        if kind == 'd':
            return self.polyline([(x, y - r * 1.3), (x + r, y), (x, y + r * 1.3), (x - r, y)], c, close=True)
        if kind == 'x':
            self.line(x - r, y - r, x + r, y + r, cls + ' w2')
            return self.line(x - r, y + r, x + r, y - r, cls + ' w2')
        raise ValueError(kind)

    def legend(self, x, y, entries, gap=20, width=26):
        """凡例。entries = [(線のクラス, 印の種類か None, 塗り, 文字), …]"""
        for i, (cls, mk, fill, label) in enumerate(entries):
            yy = y + i * gap
            if cls:
                self.line(x, yy, x + width, yy, cls)
            if mk:
                self.marker(x + width / 2, yy, mk, cls=(cls or 's0').split()[0], fill=fill or 'fw')
            self.text(x + width + 6, yy + 4, label, 'ts tn')
        return self

    def axes(self, **kw):
        return Axes(self, **kw)

    def svg(self):
        body = '\n'.join(self.items)
        cls = 'dg ch pp' if self.paper else 'dg ch'
        return (f'<svg class="{cls}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}">\n'
                f'{body}\n</svg>\n')

    def save(self, path):
        with open(path, 'w', encoding='utf-8') as fp:
            fp.write(self.svg())
        return path


def nice_ticks(lo, hi, n=5):
    span = hi - lo
    step = 10 ** math.floor(math.log10(span / n))
    for m in (1, 2, 2.5, 5, 10):
        if span / (step * m) <= n:
            step *= m
            break
    t, out = math.ceil(lo / step) * step, []
    while t <= hi + 1e-9:
        out.append(round(t, 10))
        t += step
    return out


class Axes:
    """グラフの軸。box=(左, 上, 幅, 高さ)（ピクセル）。x・y は値の範囲。log=True で対数軸"""

    def __init__(self, fig, box, x, y, xticks=None, yticks=None, xlabel='', ylabel='', xlog=False, ylog=False,
                 grid=False, xticklabels=None, yticklabels=None, frame=False, ylabel_pos='top', xlabel_pos='below',
                 y2=None, y2ticks=None, y2label='', tick_fmt=None):
        self.f = fig
        self.l, self.t, self.w, self.h = box
        self.x0, self.x1 = x
        self.y0, self.y1 = y
        self.xlog, self.ylog = xlog, ylog
        self.y2 = y2
        fmt = tick_fmt or _num
        xticks = list(xticks) if xticks is not None else nice_ticks(*x)
        yticks = list(yticks) if yticks is not None else nice_ticks(*y)
        L, T, W, H = self.l, self.t, self.w, self.h
        B = T + H
        if grid:
            for v in yticks:
                fig.line(L, self.Y(v), L + W, self.Y(v), 'grid')
            for v in xticks:
                fig.line(self.X(v), T, self.X(v), B, 'grid')
        if frame:
            fig.rect(L, T, W, H, 'ax')
        else:
            fig.line(L, B, L + W, B, 'ax')
            fig.line(L, B, L, T, 'ax')
        for i, v in enumerate(xticks):
            xx = self.X(v)
            fig.line(xx, B, xx, B + 4, 'ax')
            lab = xticklabels[i] if xticklabels is not None else fmt(v)
            if lab != '':
                fig.text(xx, B + 17, lab, 'tk')
        for i, v in enumerate(yticks):
            yy = self.Y(v)
            fig.line(L - 4, yy, L, yy, 'ax')
            lab = yticklabels[i] if yticklabels is not None else fmt(v)
            if lab != '':
                fig.text(L - 7, yy + 4, lab, 'tk te')
        if xlabel:
            if xlabel_pos == 'right':
                fig.text(L + W + 6, B + 4, xlabel, 'ts tn')
            else:
                fig.text(L + W / 2, B + 36, xlabel, 'tn')
        if ylabel:
            if ylabel_pos == 'side':
                fig.text(L - 40, T + H / 2, ylabel, 'tn', rotate=-90)
            else:
                fig.text(L - 6, T - 8, ylabel, 'ts tn')   # 軸の上に横書き（日本語の教科書の書き方）
        if y2:
            fig.line(L + W, B, L + W, T, 'ax')
            for v in (list(y2ticks) if y2ticks is not None else nice_ticks(*y2)):
                yy = self.Y2(v)
                fig.line(L + W, yy, L + W + 4, yy, 'ax')
                fig.text(L + W + 7, yy + 4, fmt(v), 'tk ts')
            if y2label:
                fig.text(L + W + 6, T - 8, y2label, 'te tn')

    def X(self, v):
        if self.xlog:
            return self.l + self.w * (math.log10(v) - math.log10(self.x0)) / (math.log10(self.x1) - math.log10(self.x0))
        return self.l + self.w * (v - self.x0) / (self.x1 - self.x0)

    def Y(self, v):
        if self.ylog:
            return self.t + self.h * (1 - (math.log10(v) - math.log10(self.y0)) / (math.log10(self.y1) - math.log10(self.y0)))
        return self.t + self.h * (1 - (v - self.y0) / (self.y1 - self.y0))

    def Y2(self, v):
        a, b = self.y2
        return self.t + self.h * (1 - (v - a) / (b - a))

    def P(self, x, y, right=False):
        return self.X(x), (self.Y2(y) if right else self.Y(y))

    # ---- 値の座標で描く
    def line(self, pts, cls='s1 w2', right=False):
        return self.f.polyline([self.P(x, y, right) for x, y in pts], cls)

    def curve(self, fn, a, b, n=120, cls='s1 w2', right=False):
        pts = []
        for i in range(n + 1):
            x = a + (b - a) * i / n
            try:
                y = fn(x)
            except (ZeroDivisionError, ValueError):
                continue
            pts.append((x, y))
        return self.line(pts, cls, right)

    def smooth(self, pts, cls='s1 w2', right=False):
        """点を通るなめらかな曲線（Catmull-Rom）。実験値の傾向を描くとき"""
        P = [self.P(x, y, right) for x, y in pts]
        if len(P) < 3:
            return self.f.polyline(P, cls)
        d = f'M{_num(P[0][0])} {_num(P[0][1])}'
        for i in range(len(P) - 1):
            p0 = P[i - 1] if i else P[i]
            p1, p2 = P[i], P[i + 1]
            p3 = P[i + 2] if i + 2 < len(P) else P[i + 1]
            c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
            c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
            d += f'C{_num(c1[0])} {_num(c1[1])} {_num(c2[0])} {_num(c2[1])} {_num(p2[0])} {_num(p2[1])}'
        return self.f.path(d, cls)

    def points(self, pts, marker='o', cls='s1', fill='f1', size=4.5, right=False):
        for x, y in pts:
            px, py = self.P(x, y, right)
            self.f.marker(px, py, marker, size, cls, fill)
        return self

    def bars(self, items, width=0.6, cls='s0', fill='b1', offset=0.0):
        """棒グラフ。items = [(x, 値), …]（x は値の座標、width も値の単位）"""
        for x, v in items:
            x0, x1 = self.X(x - width / 2 + offset), self.X(x + width / 2 + offset)
            y0, y1 = self.Y(max(self.y0, 0) if not self.ylog else self.y0), self.Y(v)
            self.f.rect(min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0), f'{cls} {fill}')
        return self

    def errbars(self, items, cap=4, cls='sk w1'):
        """誤差棒。items = [(x, y, ±)]"""
        for x, y, e in items:
            px = self.X(x)
            a, b = self.Y(y - e), self.Y(y + e)
            self.f.line(px, a, px, b, cls)
            self.f.line(px - cap, a, px + cap, a, cls)
            self.f.line(px - cap, b, px + cap, b, cls)
        return self

    def hline(self, y, cls='s0 dash', a=None, b=None):
        return self.f.line(self.X(self.x0 if a is None else a), self.Y(y), self.X(self.x1 if b is None else b), self.Y(y), cls)

    def vline(self, x, cls='s0 dash', a=None, b=None):
        return self.f.line(self.X(x), self.Y(self.y0 if a is None else a), self.X(x), self.Y(self.y1 if b is None else b), cls)

    def text(self, x, y, s, dx=0, dy=0, cls='tn', right=False):
        px, py = self.P(x, y, right)
        return self.f.text(px + dx, py + dy, s, cls)

    def arrow(self, x1, y1, x2, y2, cls='sk', fill='f0', head=7):
        a, b = self.P(x1, y1)
        c, d = self.P(x2, y2)
        return self.f.arrow(a, b, c, d, cls, head, fill)

    def fill_between(self, pts_top, pts_bottom, cls='b1 nos'):
        P = [self.P(x, y) for x, y in pts_top] + [self.P(x, y) for x, y in reversed(pts_bottom)]
        return self.f.polyline(P, cls, close=True)
