"""Brewed to Perfection: a sleepy owl barista's first latte art.

Procedural storybook illustration drawn with a tiny stdlib rasterizer
(supersampled shapes, box downsample, hand-rolled PNG encoder).
Deterministic: same bytes every run, no network, no secrets.
Writes one 1024x1024 PNG to /output/entry.png.
"""
import math, struct, zlib

SS = 2            # supersample factor
W = H = 1024

def C(hexs):
    return tuple(int(hexs[i:i+2], 16) for i in (0, 2, 4))

# palette
WALL   = C("f6dfba"); WALL2 = C("f2d3a4"); GLOW = C("fbeecb")
SKY    = C("bfe3dd"); SKY2  = C("8fc9c4"); SUN  = C("ffd66e"); HILL = C("7fb98e")
WOOD   = C("a9714b"); WOODD = C("8a5738"); WOODL = C("c08a5e")
OWL    = C("9a6a48"); OWLD  = C("7c5236"); OWLL  = C("b98a5f")
CREAM  = C("fff3da"); BELLY = C("f7e3bd")
INK    = C("3d2b23"); EYE   = C("2e2019")
APRON  = C("5e9186"); APROND= C("47736a"); APRONL= C("7fb0a4")
MUG    = C("d95f4b"); MUGD  = C("b84a39"); COFFEE= C("6b3f2a"); COFFEE2=C("7d4c33")
FOAM   = C("fff6e3"); STEEL = C("cfd8dc"); STEELD= C("9fb2ba")
ORANGE = C("f2a03d"); BLUSH = C("f4a988"); PINK  = C("ef8fa8")
GREEN  = C("6da87c"); CHALK = C("40534c"); RED   = C("c94f42")

class Canvas:
    def __init__(self):
        self.w = W * SS; self.h = H * SS
        self.buf = bytearray(self.w * self.h * 3)
        self.clip = None
    def span(self, y, x0, x1, col):
        if self.clip:
            cx0, cy0, cx1, cy1 = self.clip
            if y < cy0 or y > cy1: return
            x0 = max(x0, cx0); x1 = min(x1, cx1)
            if x1 < x0: return
        y = int(round(y * SS)); x0 = int(round(x0 * SS)); x1 = int(round(x1 * SS))
        if y < 0 or y >= self.h: return
        x0 = max(0, x0); x1 = min(self.w - 1, x1)
        if x1 < x0: return
        i = (y * self.w + x0) * 3
        self.buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
    def rect(self, x0, y0, x1, y1, col):
        y = y0
        while y <= y1:
            self.span(y, x0, x1, col)
            y += 0.5
    def ellipse(self, cx, cy, rx, ry, col, y0=None, y1=None):
        top = cy - ry if y0 is None else max(cy - ry, y0)
        bot = cy + ry if y1 is None else min(cy + ry, y1)
        y = top
        while y <= bot:
            t = (y - cy) / ry
            if abs(t) <= 1:
                dx = rx * math.sqrt(1 - t * t)
                self.span(y, cx - dx, cx + dx, col)
            y += 0.5
    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)
    def poly(self, pts, col):
        ys = [p[1] for p in pts]
        y = min(ys)
        n = len(pts)
        while y <= max(ys):
            xs = []
            for i in range(n):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], col)
            y += 0.5
    def line(self, x1, y1, x2, y2, wdt, col):
        d = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(d / max(1.0, wdt * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, wdt / 2, col)
    def stroke(self, pts, wdt, col, closed=False):
        seq = pts + [pts[0]] if closed else pts
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], wdt, col)
    def ellipse_stroke(self, cx, cy, rx, ry, wdt, col, a0=0, a1=2 * math.pi):
        pts = []
        n = 90
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.stroke(pts, wdt, col)
    def rrect(self, x0, y0, x1, y1, r, col):
        self.rect(x0 + r, y0, x1 - r, y1, col)
        self.rect(x0, y0 + r, x1, y1 - r, col)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, col)
    def bezier(self, p0, p1, p2, p3, wdt, col, w1=None):
        n = 60
        prev = None
        for i in range(n + 1):
            t = i / n; u = 1 - t
            x = u**3*p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0]
            y = u**3*p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1]
            w = wdt if w1 is None else wdt + (w1 - wdt) * t
            if prev: self.line(prev[0], prev[1], x, y, w, col)
            prev = (x, y)
    def heart(self, cx, cy, s, col, rot=0.0, squash=1.0, lopsided=0.0):
        pts = []
        for i in range(140):
            t = 2 * math.pi * i / 140
            x = 16 * math.sin(t) ** 3
            y = 13*math.cos(t) - 5*math.cos(2*t) - 2*math.cos(3*t) - math.cos(4*t)
            x *= (1 + lopsided) if x < 0 else (1 - lopsided * 0.7)
            px, py = x * s, -y * s * squash
            rx = px * math.cos(rot) - py * math.sin(rot)
            ry = px * math.sin(rot) + py * math.cos(rot)
            pts.append((cx + rx, cy + ry))
        self.poly(pts, col)
        return pts
    def png(self):
        # box downsample SSx -> 1024 (generic in SS, not hardcoded to 2)
        w, buf = self.w, self.buf
        out = bytearray(W * H * 3)
        n = SS * SS
        for oy in range(H):
            ob = oy * W * 3
            for ox in range(W):
                o = ob + ox * 3
                for ch in range(3):
                    total = 0
                    for sy in range(SS):
                        i = ((oy * SS + sy) * w + ox * SS) * 3 + ch
                        for sx in range(SS):
                            total += buf[i + sx * 3]
                    out[o + ch] = (total + n // 2) // n
        raw = bytearray()
        stride = W * 3
        for y in range(H):
            raw.append(0)
            raw += out[y*stride:(y+1)*stride]
        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
        ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))

FONT = {
 'F':["11111","10000","10000","11110","10000","10000","10000"],
 'I':["01110","00100","00100","00100","00100","00100","01110"],
 'R':["11110","10001","10001","11110","10100","10010","10001"],
 'S':["01111","10000","10000","01110","00001","00001","11110"],
 'T':["11111","00100","00100","00100","00100","00100","00100"],
 'L':["10000","10000","10000","10000","10000","10000","11111"],
 'A':["01110","10001","10001","11111","10001","10001","10001"],
 'E':["11111","10000","10000","11110","10000","10000","11111"],
 '!':["00100","00100","00100","00100","00100","00000","00100"],
 ' ':["00000"]*7,
}
def text(cv, s, x, y, px, col):
    cx = x
    for ch in s:
        g = FONT.get(ch, FONT[' '])
        for r, row in enumerate(g):
            for c, bit in enumerate(row):
                if bit == '1':
                    cv.rrect(cx + c*px, y + r*px, cx + c*px + px*0.92, y + r*px + px*0.92, px*0.3, col)
        cx += px * 6.2
    return cx

def draw():
    cv = Canvas()
    # fixed composition: close-up owl left, oversized mug right (tiny barista)
    P = dict(ox=395, oy=485, os=1.0, mx=725, my=700, sign=True, zzz=True,
             heart=3.9, squash=0.62)
    ox, oy, s = P['ox'], P['oy'], P['os']
    mx, my = P['mx'], P['my']   # mug top centre

    # --- room ---
    cv.rect(0, 0, 1024, 1024, WALL)
    cv.circle(430, 430, 470, GLOW)
    # arched window behind owl, left (contents clipped to the frame)
    wx0, wy0, wx1, wy1 = 70, 90, 470, 640
    wcx = (wx0 + wx1) / 2
    cv.ellipse(wcx, wy0+196, 216, 212, WOODD, y1=wy0+196)
    cv.rect(wx0-16, wy0+196, wx1+16, wy1+16, WOODD)
    cv.ellipse(wcx, wy0+196, 200, 196, SKY, y1=wy0+196)
    cv.rect(wx0, wy0+196, wx1, wy1, SKY)
    cv.clip = (wx0+4, wy0+4, wx1-4, wy1-4)
    cv.circle(165, 205, 76, C("ffe29a")); cv.circle(165, 205, 54, SUN)
    cv.ellipse(140, 665, 275, 155, HILL)
    cv.ellipse(445, 685, 255, 145, C("94c49b"))
    cv.clip = None
    cv.rect((wx0+wx1)/2-7, wy0+14, (wx0+wx1)/2+7, wy1, WOODD)
    cv.rect(wx0+8, 400, wx1-8, 414, WOODD)
    for bx, by in ((330, 200), (388, 248)):
        cv.stroke([(bx-16, by), (bx, by-9), (bx+16, by)], 5, INK)

    # hanging lamp top centre-right
    cv.line(585, 0, 585, 95, 7, INK)
    cv.poly([(520, 165), (650, 165), (612, 92), (558, 92)], RED)
    cv.circle(585, 170, 19, SUN)

    # chalk sign
    if P['sign']:
        cv.rrect(712, 62, 988, 228, 18, WOODD)
        cv.rrect(726, 76, 974, 214, 12, CHALK)
        text(cv, "FIRST", 762, 94, 6.4, CREAM)
        text(cv, "LATTE!", 742, 150, 6.4, C("ffd66e"))
        cv.heart(748, 112, 0.8, PINK, rot=-0.25, lopsided=0.25)

    # small shelf with cups, right wall clear of the pour
    cv.rect(800, 332, 992, 348, WOOD)
    for i, cc in enumerate((APRON, MUG)):
        cx = 852 + i * 92
        cv.rrect(cx-25, 290, cx+25, 332, 8, cc)
        cv.ellipse_stroke(cx+33, 311, 12, 14, 7, cc, -1.2, 1.2)

    # --- counter ---
    cv.rect(0, 768, 1024, 1024, WOOD)
    cv.rect(0, 768, 1024, 800, WOODL)
    cv.rect(0, 800, 1024, 812, WOODD)
    for gx in range(60, 1024, 150):
        cv.line(gx, 812, gx-24, 1024, 5, WOODD)
    cv.line(0, 905, 1024, 905, 4, C("96653f"))

    # ================= OWL =================
    # tail feathers peeking left
    for i, dy in enumerate((-30, 0, 30)):
        cv.poly([(ox-215*s, oy+150*s+dy), (ox-300*s, oy+205*s+dy), (ox-205*s, oy+215*s+dy)], OWLD)
    # body
    cv.ellipse(ox, oy, 228*s, 272*s, OWLD)
    cv.ellipse(ox, oy-6*s, 218*s, 262*s, OWL)
    # speckles on body sides
    import random
    rng = random.Random(7)
    for _ in range(46):
        a = rng.uniform(0, 2*math.pi); rr = rng.uniform(0.72, 0.95)
        px, py = ox + 218*s*rr*math.cos(a), oy - 6*s + 262*s*rr*math.sin(a)
        if py < oy + 40*s:
            cv.ellipse(px, py, 7*s, 4*s, OWLL)
    # ear tufts (ruffled zigzag)
    for side in (-1, 1):
        bx = ox + side*150*s; by = oy - 225*s
        tuft = [(bx-side*58*s, by+48*s), (bx-side*6*s, by-72*s), (bx+side*16*s, by-20*s),
                (bx+side*64*s, by-66*s), (bx+side*52*s, by+4*s), (bx+side*92*s, by-2*s),
                (bx+side*48*s, by+58*s)]
        cv.poly(tuft, OWLD)
        cv.poly([(x - side*4*s, y + 8*s) for x, y in tuft], OWL)
    # ruffled cheek feathers
    for side in (-1, 1):
        for i in range(4):
            cy = oy - 60*s + i*52*s
            cv.poly([(ox+side*205*s, cy), (ox+side*258*s, cy+22*s), (ox+side*200*s, cy+44*s)], OWL)
    # face disc
    cv.ellipse(ox, oy-95*s, 168*s, 148*s, BELLY)
    cv.ellipse(ox-78*s, oy-105*s, 92*s, 105*s, CREAM)
    cv.ellipse(ox+78*s, oy-105*s, 92*s, 105*s, CREAM)
    # forehead ruffle sprig
    for dx, dy, ln in ((-30, 0, 46), (0, -8, 58), (32, 0, 44)):
        cv.bezier((ox+dx*s, oy-238*s), (ox+(dx-14)*s, oy-(238+ln*0.6)*s),
                  (ox+(dx+16)*s, oy-(238+ln)*s), (ox+(dx+30)*s, oy-(238+ln*0.75)*s), 9*s, OWLD)

    ey = oy - 118*s
    # LEFT eye: half-shut (sleepy lid + lashes)
    lx = ox - 82*s
    cv.ellipse(lx, ey, 40*s, 44*s, EYE)
    cv.ellipse(lx+10*s, ey+16*s, 15*s, 17*s, C("5a4636"))
    cv.circle(lx-12*s, ey+20*s, 7*s, CREAM)
    # lid covering top ~60%
    cv.ellipse(lx, ey-38*s, 46*s, 40*s, BELLY)
    cv.ellipse_stroke(lx, ey-6*s, 42*s, 30*s, 8*s, INK, 0.15*math.pi, 0.85*math.pi)
    for dx in (-30, -10, 12, 32):
        cv.line(lx+dx*s, ey+16*s, lx+(dx-6)*s, ey+30*s, 6*s, INK)
    # RIGHT eye: wide, looking down at the mug
    rx = ox + 84*s
    cv.ellipse(rx, ey, 42*s, 48*s, EYE)
    cv.ellipse(rx+13*s, ey+15*s, 17*s, 20*s, C("5a4636"))
    cv.circle(rx-13*s, ey-16*s, 11*s, CREAM)
    cv.circle(rx+16*s, ey+24*s, 5*s, CREAM)
    # raised hopeful brow over right eye, droopy brow over left
    cv.bezier((rx-44*s, ey-66*s), (rx-10*s, ey-86*s), (rx+30*s, ey-84*s), (rx+46*s, ey-60*s), 9*s, OWLD)
    cv.bezier((lx-44*s, ey-52*s), (lx-5*s, ey-62*s), (lx+32*s, ey-58*s), (lx+44*s, ey-44*s), 9*s, OWLD)
    # beak: tiny open 'o' of concentration
    cv.poly([(ox-24*s, oy-52*s), (ox+24*s, oy-52*s), (ox, oy-18*s)], ORANGE)
    cv.ellipse(ox, oy-40*s, 10*s, 8*s, C("c97a24"))
    # blush
    cv.ellipse(ox-140*s, oy-45*s, 34*s, 18*s, BLUSH)
    cv.ellipse(ox+142*s, oy-45*s, 34*s, 18*s, BLUSH)

    # chest scallops above apron
    for row in range(2):
        for i in range(5):
            cx = ox + (i-2)*62*s + (30*s if row else 0)
            cy = oy + 28*s + row*34*s
            cv.ellipse_stroke(cx, cy, 30*s, 20*s, 6*s, OWLL, 0.1*math.pi, 0.9*math.pi)

    # apron
    ap = [(ox-118*s, oy+78*s), (ox+118*s, oy+78*s), (ox+152*s, oy+268*s), (ox-152*s, oy+268*s)]
    cv.poly(ap, APROND)
    cv.poly([(x, y-8*s) for x, y in ap], APRON)
    # straps
    cv.line(ox-104*s, oy+84*s, ox-150*s, oy-6*s, 20*s, APRON)
    cv.line(ox+104*s, oy+84*s, ox+150*s, oy-6*s, 20*s, APRON)
    cv.circle(ox-104*s, oy+84*s, 11*s, SUN); cv.circle(ox+104*s, oy+84*s, 11*s, SUN)
    # pocket + crooked heart patch echo
    cv.rrect(ox-58*s, oy+178*s, ox+58*s, oy+248*s, 14*s, APRONL)
    cv.heart(ox, oy+208*s, 1.5*s, PINK, rot=-0.3, lopsided=0.35)
    # apron stitch line
    cv.stroke([(ox-128*s, oy+96*s), (ox+128*s, oy+96*s)], 5*s, APRONL)

    # left wing resting on counter, wingtip feathers
    cv.ellipse(ox-205*s, oy+150*s, 62*s, 128*s, OWLD)
    cv.ellipse(ox-200*s, oy+142*s, 54*s, 118*s, OWL)
    for i in range(3):
        cv.line(ox-(228-i*22)*s, oy+215*s, ox-(222-i*22)*s, oy+262*s, 7*s, OWLD)

    # tiny feet on counter edge
    for fx in (ox-95*s, ox+80*s):
        cv.ellipse(fx, 774, 42*s, 15*s, ORANGE)
        for dx in (-24, 0, 24):
            cv.line(fx+dx*s, 780, fx+dx*s, 790, 6*s, C("c97a24"))

    # Zzz drifting from the sleepy side
    if P['zzz']:
        for zx, zy, zs, col in ((ox-252*s, oy-232*s, 14, APROND),
                                (ox-298*s, oy-302*s, 20, APRON),
                                (ox-262*s, oy-388*s, 27, APRONL)):
            cv.stroke([(zx-zs, zy-zs), (zx+zs, zy-zs), (zx-zs, zy+zs), (zx+zs, zy+zs)], zs*0.42, col)

    # ================= PITCHER + POUR =================
    px, py = mx - 95, my - 265          # pitcher centre
    # right wing reaching to pitcher handle (behind pitcher)
    cv.bezier((ox+185*s, oy+90*s), (ox+300*s, oy+70*s), (px-120, py+30), (px-72, py+18), 74*s, OWLD)
    cv.bezier((ox+185*s, oy+84*s), (ox+298*s, oy+64*s), (px-118, py+24), (px-74, py+12), 62*s, OWL)
    # pitcher body, tilted toward mug: trapezoid leaning right
    jug = [(px-66, py-52), (px+44, py-84), (px+78, py+48), (px-30, py+84)]
    cv.poly(jug, STEELD)
    cv.poly([(x, y-7) for x, y in jug], STEEL)
    # spout lip pointing down-right
    cv.poly([(px+40, py-84), (px+122, py-40), (px+84, py-6), (px+52, py-34)], STEEL)
    cv.poly([(px+40, py-84), (px+122, py-40), (px+98, py-22), (px+54, py-48)], STEELD)
    # milk surface inside lip
    cv.ellipse(px+6, py-74, 56, 15, FOAM)
    # handle arc left
    cv.ellipse_stroke(px-84, py+2, 34, 52, 15, STEELD, 0.55*math.pi, 1.5*math.pi)
    # wingtip feathers gripping handle
    for i in range(3):
        cv.ellipse(px-88+i*4, py-26+i*30, 26, 15, OWL)
    # shine
    cv.line(px-34, py-40, px-14, py+52, 13, C("eef4f6"))

    # milk stream: wobbly curve from spout tip into mug, with droplets
    sx, sy = px + 118, py - 38
    cv.bezier((sx, sy), (sx+38, sy+95), (mx-38, my-120), (mx-6, my-6), 17, C("e8dcc4"))
    cv.bezier((sx, sy), (sx+38, sy+95), (mx-38, my-120), (mx-6, my-6), 11, FOAM)
    for dx, dy, r in ((52, 60, 8), (30, 140, 6), (-52, 105, 7)):
        cv.circle(sx+dx, sy+dy, r, FOAM)
    # splash crown where stream lands
    for dx, dy in ((-26, -14), (0, -24), (26, -14)):
        cv.circle(mx-6+dx, my+dy, 9, FOAM)

    # ================= MUG =================
    mw, mh = 185, 215                    # half width, height below rim
    # saucer
    cv.ellipse(mx, my+mh+26, 235, 40, C("f3e2c2"))
    cv.ellipse(mx, my+mh+20, 235, 40, CREAM)
    cv.ellipse(mx, my+mh+20, 150, 24, C("f3e2c2"))
    # handle right
    cv.ellipse_stroke(mx+mw+38, my+95, 58, 74, 30, MUGD, -1.25, 1.25)
    cv.ellipse_stroke(mx+mw+38, my+95, 58, 74, 20, MUG, -1.25, 1.25)
    # body
    body = [(mx-mw, my), (mx+mw, my), (mx+mw-26, my+mh), (mx-mw+26, my+mh)]
    cv.poly(body, MUGD)
    cv.poly([(x, y-6) for x, y in body], MUG)
    cv.ellipse(mx, my+mh-6, mw-26, 30, MUG)
    # mug decoration: sleepy crescent + dots
    cv.circle(mx-72, my+118, 34, SUN)
    cv.circle(mx-56, my+106, 30, MUG)
    for dx, dy in ((30, 82), (78, 122), (18, 158)):
        cv.circle(mx+dx, my+dy, 8, CREAM)
    # rim + coffee surface (drawn over stream base, heart on top)
    cv.ellipse(mx, my, mw, 64, MUGD)
    cv.ellipse(mx, my-4, mw-6, 60, CREAM)
    cv.ellipse(mx, my-4, mw-20, 52, COFFEE)
    cv.ellipse(mx-40, my-12, 95, 32, COFFEE2)
    # THE crooked heart: one fat lobe, one tiny, bent point, tilted
    hs = P.get('heart', 4.6); hq = P.get('squash', 0.42)
    cv.heart(mx+6, my+2, hs, C("e8dcc4"), rot=-0.24, squash=hq, lopsided=0.34)
    cv.heart(mx+2, my-3, hs, FOAM, rot=-0.24, squash=hq, lopsided=0.34)
    # sparkles draw the eye to the gag
    for spx, spy, ss in ((mx-150, my-52, 15), (mx+158, my-64, 18), (mx+128, my+34, 12)):
        cv.poly([(spx, spy-ss), (spx+ss*0.28, spy-ss*0.28), (spx+ss, spy),
                 (spx+ss*0.28, spy+ss*0.28), (spx, spy+ss), (spx-ss*0.28, spy+ss*0.28),
                 (spx-ss, spy), (spx-ss*0.28, spy-ss*0.28)], SUN)
    # foam blobs / failed swirl beside it
    cv.circle(mx-118, my+8, 13, FOAM); cv.circle(mx+128, my-16, 10, FOAM)
    cv.ellipse_stroke(mx+112, my+12, 22, 9, 6, FOAM, 0.2, 4.6)
    # drip down mug front
    cv.bezier((mx-mw+34, my+16), (mx-mw+26, my+70), (mx-mw+40, my+96), (mx-mw+36, my+128), 13, FOAM)
    cv.circle(mx-mw+36, my+134, 10, FOAM)

    # steam curls rising (one heart-ish)
    cv.bezier((mx+118, my-72), (mx+152, my-132), (mx+84, my-168), (mx+116, my-228), 10, C("ffffff"))

    # coffee beans + spoon on counter
    for bx, by, a in ((150, 880, 0.4), (205, 905, -0.3), (905, 915, 0.7), (855, 885, 0.1)):
        cv.ellipse(bx, by, 22, 15, COFFEE)
        cv.line(bx-14*math.cos(a), by-14*math.sin(a), bx+14*math.cos(a), by+14*math.sin(a), 5, C("4c2c1c"))
    cv.line(255, 940, 360, 905, 11, STEELD)
    cv.ellipse(382, 898, 30, 17, STEEL)

    # soft vignette corners (flat, cheap)
    return cv.png()

def main():
    import os
    path = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(draw())

if __name__ == "__main__":
    main()
