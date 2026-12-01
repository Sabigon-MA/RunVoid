"""ステージ1ボス「伯爵」のドット素材を生成する（再生成用スクリプト）。

python -B assets/sprites/boss_count/build_count_sprites.py
    count_body.png   … 本体のアニメーション（右向き。左向きはゲーム内で左右反転）
    count_fx.png     … 本体と別のエフェクト（青いオーラ・石片・浮島・大岩・落石・剣圧）
    count_sprites.json … 各コマの矩形・足元の基準点・表示秒数
    count_preview.png … 確認用（3倍、コマ名つき）

元絵は選定案（4案の左から3番目）。ゲーム内では兜の先から足元までを 120px
（主人公 40px の3倍）とし、1px = ゲーム内1px で描く。細身で脚が長い黒い重装甲、
伯爵風の立ち襟と暗赤い裏地、面の縦の青い亀裂、大剣。オーラと石片は本体に焼き込まない。
姿勢は関節座標で定義しているため、コマの追加・修正は POSES を編集して再生成する。
"""
from __future__ import annotations

import json
import math
import os
import random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FRAME_W, FRAME_H = 240, 184
ANCHOR = (120, 176)          # 足元中央（コマ内）

# --- パレット（いびつに欠けた黒い装甲 / 暗赤い裏地 / 青い亀裂 / 大剣） ---------------
OUT = (8, 6, 11)
A0 = (19, 17, 23)
A1 = (35, 32, 41)
A2 = (58, 55, 66)
A3 = (92, 89, 102)
R0 = (52, 9, 15)
R1 = (86, 17, 25)
R2 = (122, 30, 36)
C0 = (34, 96, 235)
C1 = (110, 190, 255)
C2 = (215, 242, 255)
S0 = (44, 45, 53)
S1 = (82, 84, 95)
S2 = (132, 135, 147)
S3 = (176, 180, 190)
ARMOR = {A1, A2, A3}


def rot(v, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return v[0] * c - v[1] * s, v[0] * s + v[1] * c


def add(a, b):
    return a[0] + b[0], a[1] + b[1]


def lerp(a, b, t):
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


class Canvas:
    """足元中央を原点（上が負）とする座標で描く。"""

    def __init__(self):
        self.s = pygame.Surface((FRAME_W, FRAME_H), pygame.SRCALPHA)

    def p(self, pt):
        return round(ANCHOR[0] + pt[0]), round(ANCHOR[1] + pt[1])

    def poly(self, pts, col):
        pygame.draw.polygon(self.s, col, [self.p(q) for q in pts])

    def line(self, a, b, col, w=1):
        pygame.draw.line(self.s, col, self.p(a), self.p(b), w)

    def px(self, pt, col):
        x, y = self.p(pt)
        if 0 <= x < FRAME_W and 0 <= y < FRAME_H:
            self.s.set_at((x, y), col)

    def limb(self, a, b, wa, wb, col, rim=None, rim_side=1):
        """a→b の先細りの四角形（装甲の板）。rim を与えると片側の縁を明るくする。"""
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / n, dx / n
        pts = [(a[0] + nx * wa / 2, a[1] + ny * wa / 2), (b[0] + nx * wb / 2, b[1] + ny * wb / 2),
               (b[0] - nx * wb / 2, b[1] - ny * wb / 2), (a[0] - nx * wa / 2, a[1] - ny * wa / 2)]
        self.poly(pts, col)
        if rim:
            s = rim_side
            self.line((a[0] + s * nx * (wa / 2 - 1), a[1] + s * ny * (wa / 2 - 1)),
                      (b[0] + s * nx * (wb / 2 - 1), b[1] + s * ny * (wb / 2 - 1)), rim)
        return pts


# ---------------------------------------------------------------------------
# 部位
# ---------------------------------------------------------------------------
def draw_cape(c: Canvas, P, back=True):
    """立ち襟から垂れる外套。外は黒、内側は暗赤い裏地。wind>0 で後ろへなびく。"""
    sh = P["chest"]
    wind = P.get("wind", 0.0)
    lift = P.get("cape_lift", 0.0)
    hem_y = -6 + lift
    left = add(sh, (-12, 2))
    right = add(sh, (8, 2))
    tail = -30 - 26 * wind
    pts_outer = [left, add(sh, (-20 - 6 * wind, 18)), (tail + sh[0] * 0.3, hem_y - 10 * wind)]
    # ぎざぎざの裾
    hem = []
    x0, x1 = tail + sh[0] * 0.3, 10 + sh[0] * 0.5
    teeth = 7
    for i in range(teeth + 1):
        t = i / teeth
        x = x0 + (x1 - x0) * t
        y = hem_y - 10 * wind * (1 - t) + (6 if i % 2 else 0) - 3 * math.sin(P.get("sway", 0) + i)
        hem.append((x, y))
    pts = pts_outer + hem + [add(P["hip"], (8, 4)), right]
    if back:
        c.poly(pts, A0)
        # 裏地（外套の内側が脚の間・後ろ側に見える）
        inner = [add(sh, (-8, 8)), add(sh, (-14 - 4 * wind, 22))] + \
                [(x + 4, y - 4) for x, y in hem[1:-2]] + [add(P["hip"], (2, 6))]
        c.poly(inner, R1)
        for x, y in hem[1:-2:2]:
            c.line((x + 4, y - 5), (x + 2, y - 18), R0)
        c.line(add(sh, (-14 - 4 * wind, 22)), (hem[1][0] + 3, hem[1][1] - 6), R2)


def draw_leg(c: Canvas, hip, knee, foot, shade, front):
    base = A1 if front else A0
    rim = A2 if front else A1
    c.limb(hip, knee, 11, 8, base, rim, -1)
    c.limb(knee, foot, 8, 6, base, rim, -1)
    # 膝当て（とがった板）
    d = (knee[0] - hip[0], knee[1] - hip[1])
    fwd = 1 if foot[0] >= hip[0] - 4 else -1
    c.poly([add(knee, (-4, -5)), add(knee, (5 * fwd + 2, -2)), add(knee, (3 * fwd, 5)), add(knee, (-3, 3))],
           A2 if front else A1)
    c.px(add(knee, (2 * fwd, -2)), A3 if front else A2)
    # 脛の縦の筋
    c.line(lerp(knee, foot, 0.2), lerp(knee, foot, 0.8), A0 if front else OUT)
    # 尖った鉄靴
    toe = add(foot, (10, 0))
    c.poly([add(foot, (-5, -6)), add(foot, (3, -6)), toe, add(foot, (-5, 0))], A1 if front else A0)
    c.line(add(foot, (-4, -5)), add(foot, (4, -5)), rim)
    _ = d, shade


def draw_torso(c: Canvas, P):
    hip, ch = P["hip"], P["chest"]
    lean = ch[0] - hip[0]
    # 腰垂れ（ぎざぎざの草摺）
    c.poly([add(hip, (-10, -4)), add(hip, (10, -4)), add(hip, (12, 10)), add(hip, (6, 6)),
            add(hip, (2, 14)), add(hip, (-3, 7)), add(hip, (-8, 12)), add(hip, (-11, 4))], A0)
    c.line(add(hip, (-9, 0)), add(hip, (9, 0)), A2)
    # 胴（細い腰から広い胸へ）
    pts = [add(hip, (-7, -2)), add(hip, (7, -2)), add(ch, (12, 4)), add(ch, (10, -4)),
           add(ch, (-10, -4)), add(ch, (-12, 4))]
    c.poly(pts, A1)
    # 肋のような段の板
    for i in range(1, 5):
        t = i / 5
        a = lerp(add(hip, (-6, -2)), add(ch, (-10, 3)), t)
        b = lerp(add(hip, (6, -2)), add(ch, (10, 3)), t)
        c.line(a, b, A0)
        c.line(add(a, (2, -1)), add(b, (-1, -1)), A2)
    # 正中の稜線
    c.line(add(hip, (1, -3)), add(ch, (1, 2)), A3)
    # 胸の留め具（暗い金具に小さな赤）
    clasp = add(ch, (2, -1))
    c.poly([add(clasp, (0, -3)), add(clasp, (3, 0)), add(clasp, (0, 3)), add(clasp, (-3, 0))], A3)
    c.px(clasp, R2)
    _ = lean


def draw_pauldron(c: Canvas, at, front):
    col = A2 if front else A1
    # いびつに欠けた肩当て（角が上へ反る）
    pts = [add(at, (-9, 2)), add(at, (-8, -5)), add(at, (-3, -8)), add(at, (1, -12)), add(at, (4, -7)),
           add(at, (10, -6)), add(at, (11, 1)), add(at, (7, 6)), add(at, (2, 3)), add(at, (-4, 7))]
    c.poly(pts, A1 if front else A0)
    c.line(add(at, (-7, -4)), add(at, (8, -5)), col)
    c.line(add(at, (-6, 1)), add(at, (8, 0)), A0)
    c.px(add(at, (1, -10)), A3 if front else A2)


def draw_head(c: Canvas, P):
    h = P["head"]           # 面の中心
    tilt = P.get("head_tilt", 0)
    def r(v):
        return add(h, rot(v, tilt))
    # 縦長の兜（先が尖る）
    helm = [r((-5, 8)), r((-6, -2)), r((-4, -9)), r((0, -15)), r((4, -9)), r((6, -2)), r((5, 8)), r((0, 10))]
    c.poly(helm, A1)
    c.line(r((-4, -8)), r((0, -14)), A3)
    c.line(r((3, -8)), r((5, 4)), A2)
    # 面頬の溝
    c.line(r((-4, 1)), r((5, 1)), A0)
    # 縦の青い亀裂（面の中央を上下に走る。1px ずつ折れる）
    crack = [(0, -13), (1, -10), (0, -7), (1, -4), (1, -1), (0, 2), (1, 5), (0, 8)]
    for a, b in zip(crack, crack[1:]):
        c.line(r(a), r(b), C0)
    for q in crack[1:-1:2]:
        c.px(r(q), C1)
    c.px(r((1, -3)), C2)
    # 目の光（亀裂の両脇）
    c.px(r((-2, -1)), C1)
    c.px(r((3, -1)), C1)


def draw_collar(c: Canvas, P, part):
    """伯爵風の立ち襟。back=頭の後ろの高い襟、front=前の折り返し。"""
    ch, h = P["chest"], P["head"]
    if part == "back":
        # 頭の左右より高くそびえる襟（外は黒、内は暗赤）
        L = [add(ch, (-6, -2)), add(h, (-15, -7)), add(h, (-12, -14)), add(h, (-7, -3)), add(ch, (-2, -4))]
        R = [add(ch, (6, -2)), add(h, (14, -6)), add(h, (11, -13)), add(h, (7, -3)), add(ch, (2, -4))]
        c.poly(L, A0)
        c.poly(R, A0)
        c.poly([add(h, (-12, -11)), add(h, (-8, -4)), add(ch, (-4, -4)), add(h, (-13, -6))], R1)
        c.poly([add(h, (11, -10)), add(h, (7, -4)), add(ch, (3, -4)), add(h, (12, -5))], R1)
        c.line(add(h, (-12, -13)), add(h, (-14, -7)), A2)
        c.line(add(h, (11, -12)), add(h, (13, -6)), A2)
    else:
        c.poly([add(ch, (-8, -4)), add(ch, (-2, -6)), add(ch, (0, 2)), add(ch, (-6, 0))], R0)
        c.poly([add(ch, (8, -4)), add(ch, (3, -6)), add(ch, (1, 2)), add(ch, (6, 0))], R0)


def draw_arm(c: Canvas, shoulder, elbow, hand, front):
    base = A1 if front else A0
    rim = A2 if front else A1
    c.limb(shoulder, elbow, 8, 7, base, rim, -1)
    c.limb(elbow, hand, 7, 6, base, rim, -1)
    c.poly([add(elbow, (-3, -3)), add(elbow, (4, -2)), add(elbow, (2, 4)), add(elbow, (-3, 3))], rim)
    # 籠手
    c.poly([add(hand, (-4, -4)), add(hand, (4, -4)), add(hand, (4, 3)), add(hand, (-4, 3))], base)
    c.line(add(hand, (-3, -3)), add(hand, (3, -3)), rim)


def draw_sword(c: Canvas, grip, angle, glow=0):
    """大剣。grip は握りの中心、angle は切っ先の向き（0=前、90=真下）。"""
    d = rot((1, 0), angle)
    n = (-d[1], d[0])
    def at(t, s=0.0):
        return grip[0] + d[0] * t + n[0] * s, grip[1] + d[1] * t + n[1] * s
    # 柄頭・柄
    c.limb(at(-12), at(4), 3, 3, S0)
    c.poly([at(-15, -2), at(-12, -3), at(-10, 0), at(-12, 3), at(-15, 2)], S1)
    # 鍔（片側が欠けた十字）
    c.limb(at(6, -12), at(6, 11), 4, 4, S1)
    c.line(at(5, -11), at(5, 10), S2)
    # 刃（幅広、先端は尖る。片刃が欠ける）
    L = 76
    blade = [at(8, -5), at(8 + L * 0.4, -5), at(8 + L * 0.42, -3), at(8 + L * 0.47, -5),
             at(8 + L * 0.85, -4), at(8 + L, 0), at(8 + L * 0.85, 5), at(8 + L * 0.6, 5),
             at(8 + L * 0.56, 3), at(8 + L * 0.52, 5), at(8, 5)]
    c.poly(blade, S1)
    c.line(at(9, -4), at(8 + L * 0.84, -3), S3)
    c.line(at(9, 4), at(8 + L * 0.84, 4), S0)
    c.line(at(9, 1), at(8 + L * 0.9, 1), S2)
    # 刃の中の青い亀裂（細かく折れながら切っ先へ）
    pts = [at(10, 0)]
    for i in range(1, 10):
        pts.append(at(10 + (L - 12) * i / 9, (1 if i % 2 else -1) * (1 if i % 3 else 0)))
    for a, b in zip(pts, pts[1:]):
        c.line(a, b, C0)
    for q in pts[2::3]:
        c.px(q, C2 if glow else C1)
    if glow:
        for q in pts[1::2]:
            c.px(add(q, n), C1)


# ---------------------------------------------------------------------------
# 姿勢（右向き）。座標は足元中央が原点、上が負。
# ---------------------------------------------------------------------------
def pose(hip=(0, -60), chest=None, head=None, legs=None, arms=None, sword=None, **kw):
    chest = chest or (hip[0] + 1, hip[1] - 34)
    head = head or (chest[0] + 1, chest[1] - 11)
    P = dict(hip=hip, chest=chest, head=head, legs=legs, arms=arms, sword=sword)
    P.update(kw)
    return P


def stand_legs(hip, spread=7, bend=0):
    return (((hip[0] + 3, hip[1] + 2), (hip[0] + 6 + bend, hip[1] + 32), (spread + 2, 0)),
            ((hip[0] - 3, hip[1] + 2), (hip[0] - 5 - bend, hip[1] + 32), (-spread, 0)))


def build_poses():
    P = {}
    # 待機: 大剣を前に突き立て、両手を柄頭に重ねる
    for i in range(4):
        b = math.sin(i / 4 * 2 * math.pi)
        hip = (0, -60 + round(b * 0.6))
        ch = (1, -94 + round(b))
        grip = (15, -80 + round(b))
        P[f"idle_{i}"] = pose(hip, ch, legs=stand_legs(hip),
                              arms=((add(ch, (-7, 2)), (2, -78 + b), add(grip, (-1, -9))),
                                    (add(ch, (8, 2)), (20, -84 + b), add(grip, (1, -10)))),
                              sword=(grip, 90, 0), wind=0.1 + 0.08 * b, sway=i * 1.5)
    # 追跡（歩き）: 大剣を後ろへ引きずる
    for i in range(6):
        ph = i / 6 * 2 * math.pi
        s = math.sin(ph)
        hip = (2, -59 + round(abs(math.cos(ph)) * -1.5))
        ch = (6, -92)
        f1 = (hip[0] + 16 * s, 0 if s < 0.6 else -2)
        f2 = (hip[0] - 16 * s, 0 if -s < 0.6 else -2)
        k1 = (hip[0] + 8 * s + 5, hip[1] + 31)
        k2 = (hip[0] - 8 * s + 5, hip[1] + 31)
        hand = (hip[0] - 6, -48)
        P[f"walk_{i}"] = pose(hip, ch, legs=((add(hip, (3, 2)), k1, f1), (add(hip, (-3, 2)), k2, f2)),
                              arms=((add(ch, (-7, 2)), (-6, -70), add(hand, (-2, 0))),
                                    (add(ch, (8, 2)), (6, -66), hand)),
                              sword=(hand, 158, 0), wind=0.5, sway=i)
    # 踏み込み
    for i, ext in enumerate((0.0, 1.0)):
        hip = (4 + 8 * ext, -52)
        ch = (14 + 10 * ext, -84)
        grip = (-6, -50)
        P[f"step_{i}"] = pose(hip, ch, legs=((add(hip, (3, 2)), (hip[0] + 20, -28), (30 + 6 * ext, 0)),
                                             (add(hip, (-3, 2)), (hip[0] - 14, -24), (-28 - 4 * ext, 0))),
                              arms=((add(ch, (-7, 2)), (2, -64), add(grip, (2, 0))),
                                    (add(ch, (8, 2)), (8, -60), grip)),
                              sword=(grip, 172, 0), wind=0.9, head_tilt=8)
    # 薙ぎ払い: 構え（剣を後ろ下へ引く）→ 振り抜き → 硬直
    for i, k in enumerate((0.0, 1.0)):
        hip = (-2, -52 + 2 * k)
        ch = (-8 - 4 * k, -84 + 2 * k)
        grip = (-22 - 4 * k, -50)
        P[f"sweep_wind_{i}"] = pose(hip, ch, legs=((add(hip, (3, 2)), (18, -26), (26, 0)),
                                                   (add(hip, (-3, 2)), (-10, -28), (-18, 0))),
                                    arms=((add(ch, (-7, 2)), (-18, -66), add(grip, (2, -1))),
                                          (add(ch, (8, 2)), (-4, -60), grip)),
                                    sword=(grip, 176 - 8 * k, 1), wind=0.3, head_tilt=-4)
    for i, (gx, ang) in enumerate(((22, 10), (34, 4))):
        hip = (10, -50)
        ch = (20, -82)
        grip = (gx, -46)
        P[f"sweep_hit_{i}"] = pose(hip, ch, legs=((add(hip, (3, 2)), (34, -24), (44, 0)),
                                                  (add(hip, (-3, 2)), (-6, -24), (-24, 0))),
                                   arms=((add(ch, (-7, 2)), (12, -64), add(grip, (-3, 0))),
                                         (add(ch, (8, 2)), (gx - 2, -62), grip)),
                                   sword=(grip, ang, 1), wind=1.0, head_tilt=10)
    hip = (8, -48)
    ch = (18, -78)
    grip = (30, -38)
    P["sweep_rec_0"] = pose(hip, ch, legs=((add(hip, (3, 2)), (30, -22), (40, 0)),
                                           (add(hip, (-3, 2)), (-6, -22), (-24, 0))),
                            arms=((add(ch, (-7, 2)), (12, -58), add(grip, (-3, 0))),
                                  (add(ch, (8, 2)), (26, -56), grip)),
                            sword=(grip, 28, 0), wind=0.4, head_tilt=14)
    # 跳躍斬り: しゃがみ → 上昇（剣を頭上へ）→ 振り下ろし×2 → 着地
    hip = (0, -42)
    ch = (6, -74)
    grip = (-8, -84)
    P["jump_crouch"] = pose(hip, ch, legs=((add(hip, (3, 2)), (20, -20), (18, 0)),
                                           (add(hip, (-3, 2)), (-12, -22), (-14, 0))),
                            arms=((add(ch, (-7, 2)), (-10, -80), add(grip, (2, 2))),
                                  (add(ch, (8, 2)), (2, -86), grip)),
                            sword=(grip, -150, 1), wind=0.2, head_tilt=6)
    hip = (0, -76)
    ch = (2, -108)
    grip = (-2, -136)
    P["jump_rise"] = pose(hip, ch, legs=((add(hip, (3, 2)), (14, -52), (8, -32)),
                                         (add(hip, (-3, 2)), (-6, -50), (-14, -36))),
                          arms=((add(ch, (-7, 2)), (-8, -126), add(grip, (2, 2))),
                                (add(ch, (8, 2)), (6, -128), grip)),
                          sword=(grip, -105, 1), wind=-0.4, cape_lift=-26, head_tilt=-6)
    for i, (ang, gx, gy) in enumerate(((-20, 20, -118), (70, 30, -84))):
        hip = (0, -70)
        ch = (6, -102)
        grip = (gx, gy)
        P[f"jump_slam_{i}"] = pose(hip, ch, legs=((add(hip, (3, 2)), (12, -40), (14, -12)),
                                                  (add(hip, (-3, 2)), (-8, -40), (-14, -14))),
                                   arms=((add(ch, (-7, 2)), lerp(ch, grip, 0.5), add(grip, (-2, 1))),
                                         (add(ch, (8, 2)), lerp(add(ch, (8, 0)), grip, 0.55), grip)),
                                   sword=(grip, ang, 1), wind=-0.6, cape_lift=-30, head_tilt=10)
    hip = (2, -40)
    ch = (12, -70)
    grip = (30, -30)
    P["jump_land"] = pose(hip, ch, legs=((add(hip, (3, 2)), (26, -20), (26, 0)),
                                         (add(hip, (-3, 2)), (-12, -16), (-20, 0))),
                          arms=((add(ch, (-7, 2)), (16, -46), add(grip, (-2, -1))),
                                (add(ch, (8, 2)), (26, -48), grip)),
                          sword=(grip, 84, 1), wind=0.2, head_tilt=14)
    # 浮島粉砕: 振りかぶり → 真上へ斬り上げ → 見上げて保持
    for i, k in enumerate((0.0, 1.0)):
        hip = (-2, -58)
        ch = (-6 - 3 * k, -90)
        grip = (-18 - 2 * k, -62 + 6 * k)
        P[f"smash_wind_{i}"] = pose(hip, ch, legs=((add(hip, (3, 2)), (14, -28), (18, 0)),
                                                   (add(hip, (-3, 2)), (-10, -30), (-16, 0))),
                                    arms=((add(ch, (-7, 2)), (-14, -72), add(grip, (2, -1))),
                                          (add(ch, (8, 2)), (-4, -70), grip)),
                                    sword=(grip, 120 + 20 * k, 1), wind=0.2, head_tilt=-10)
    for i, (ang, gy) in enumerate(((-70, -128), (-88, -136))):
        hip = (2, -62)
        ch = (4, -96)
        grip = (8 - 2 * i, gy)
        P[f"smash_hit_{i}"] = pose(hip, ch, legs=((add(hip, (3, 2)), (14, -32), (20, 0)),
                                                  (add(hip, (-3, 2)), (-6, -30), (-16, 0))),
                                   arms=((add(ch, (-7, 2)), (0, -116), add(grip, (-2, 2))),
                                         (add(ch, (8, 2)), (10, -118), grip)),
                                   sword=(grip, ang, 1), wind=0.6, head_tilt=-14)
    hip = (0, -60)
    ch = (0, -94)
    grip = (10, -80)
    P["smash_hold"] = pose(hip, ch, legs=stand_legs(hip, 10),
                           arms=((add(ch, (-7, 2)), (2, -78), add(grip, (-3, 2))),
                                 (add(ch, (8, 2)), (12, -84), grip)),
                           sword=(grip, -120, 0), wind=0.15, head_tilt=-12)
    # 被弾（のけぞり）
    hip = (-4, -58)
    ch = (-12, -88)
    grip = (14, -44)
    P["hurt"] = pose(hip, ch, legs=((add(hip, (3, 2)), (8, -30), (14, 0)),
                                    (add(hip, (-3, 2)), (-14, -30), (-18, 0))),
                     arms=((add(ch, (-7, 2)), (-22, -70), (-26, -58)),
                           (add(ch, (8, 2)), (6, -62), grip)),
                     sword=(grip, 70, 0), wind=0.0, head_tilt=-22)
    return P


def render(P) -> pygame.Surface:
    c = Canvas()
    draw_cape(c, P, back=True)
    (s1, e1, h1), (s2, e2, h2) = P["arms"]
    legs = P["legs"]
    # 奥の腕・脚
    draw_arm(c, s1, e1, h1, front=False)
    draw_leg(c, *legs[1], shade=1, front=False)
    draw_collar(c, P, "back")
    draw_torso(c, P)
    draw_leg(c, *legs[0], shade=0, front=True)
    draw_pauldron(c, add(P["chest"], (-8, 0)), front=False)
    draw_head(c, P)
    draw_collar(c, P, "front")
    grip, ang, glow = P["sword"]
    draw_sword(c, grip, ang, glow)
    draw_arm(c, s2, e2, h2, front=True)
    draw_pauldron(c, add(P["chest"], (9, 1)), front=True)
    return finish(c.s, seed=hash_pose(P))


def hash_pose(P) -> int:
    return int(sum(abs(v) * (i + 1) for i, v in enumerate(P["hip"] + P["chest"])) * 31) % 100000


def finish(s: pygame.Surface, seed: int) -> pygame.Surface:
    """装甲の縁を欠けさせ、細かな傷を入れ、1px の暗い輪郭で締める。"""
    rng = random.Random(seed)
    w, h = s.get_size()
    opaque = lambda x, y: 0 <= x < w and 0 <= y < h and s.get_at((x, y)).a > 0  # noqa: E731
    chips = []
    for y in range(h):
        for x in range(w):
            col = s.get_at((x, y))
            if col.a == 0 or col[:3] not in ARMOR and col[:3] not in (A0,):
                continue
            edge = not (opaque(x - 1, y) and opaque(x + 1, y) and opaque(x, y - 1) and opaque(x, y + 1))
            if edge and rng.random() < 0.16:
                chips.append((x, y))
            elif not edge and col[:3] == A1 and rng.random() < 0.05:
                s.set_at((x, y), (*(A0 if rng.random() < 0.6 else A2), 255))
    for x, y in chips:
        s.set_at((x, y), (0, 0, 0, 0))
    out = s.copy()
    for y in range(h):
        for x in range(w):
            if s.get_at((x, y)).a:
                continue
            if any(opaque(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                out.set_at((x, y), (*OUT, 255))
    return out


ANIMS = {
    "idle": (["idle_0", "idle_1", "idle_2", "idle_3"], 0.18),
    "walk": ([f"walk_{i}" for i in range(6)], 0.11),
    "step": (["step_0", "step_1"], 0.1),
    "sweep_wind": (["sweep_wind_0", "sweep_wind_1"], 0.2),
    "sweep_hit": (["sweep_hit_0", "sweep_hit_1"], 0.07),
    "sweep_rec": (["sweep_rec_0"], 0.2),
    "jump_crouch": (["jump_crouch"], 0.2),
    "jump_rise": (["jump_rise"], 0.2),
    "jump_slam": (["jump_slam_0", "jump_slam_1"], 0.08),
    "jump_land": (["jump_land"], 0.2),
    "smash_wind": (["smash_wind_0", "smash_wind_1"], 0.22),
    "smash_hit": (["smash_hit_0", "smash_hit_1"], 0.08),
    "smash_hold": (["smash_hold"], 0.2),
    "hurt": (["hurt"], 0.2),
}


# ---------------------------------------------------------------------------
# エフェクト（本体と別の素材）
# ---------------------------------------------------------------------------
def fx_aura(i: int) -> pygame.Surface:
    """青いオーラ（本体の外周に重ねる炎の揺らぎ）。96x140、足元中央 (48,132)。"""
    s = pygame.Surface((96, 140), pygame.SRCALPHA)
    rng = random.Random(100 + i)
    for k in range(26):
        x = 48 + rng.choice((-1, 1)) * rng.randint(14, 30)
        base = rng.randint(30, 130)
        height = rng.randint(8, 20)
        for t in range(height):
            yy = base - t
            xx = x + round(math.sin((t + i * 3 + k) * 0.7) * 2)
            col = C1 if t > height * 0.6 else C0
            if 0 <= yy < 140:
                s.set_at((xx, yy), (*col, 200 - t * 6))
                if t < height * 0.5:
                    s.set_at((xx + 1, yy), (*C0, 140))
    return s


def fx_rock(size: int, seed: int, cracked=False) -> pygame.Surface:
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    rng = random.Random(seed)
    n = 9
    pts = []
    for i in range(n):
        a = i / n * 2 * math.pi
        r = size / 2 - 1 - rng.random() * size * 0.14
        pts.append((size / 2 + math.cos(a) * r, size / 2 + math.sin(a) * r))
    pygame.draw.polygon(s, (74, 62, 58), pts)
    pygame.draw.polygon(s, (104, 90, 80), [(x, y) for x, y in pts if y < size / 2] + [(size / 2, size / 2)])
    for _ in range(size // 3):
        x, y = rng.randrange(size), rng.randrange(size)
        if s.get_at((x, y)).a:
            s.set_at((x, y), (52, 42, 40, 255))
    if cracked:
        x, y = size / 2, 2
        while y < size - 3:
            nx, ny = x + rng.choice((-2, -1, 1, 2)), y + 3
            pygame.draw.line(s, C0, (x, y), (nx, ny))
            x, y = nx, ny
    return outline(s)


def fx_island(cracked: bool) -> pygame.Surface:
    """浮島（崩れた城壁の塊）。112x60。"""
    s = pygame.Surface((112, 60), pygame.SRCALPHA)
    rng = random.Random(7)
    top = [(4, 18), (20, 14), (40, 15), (60, 12), (84, 15), (108, 18)]
    under = [(98, 26), (86, 36), (74, 40), (64, 54), (56, 46), (44, 50), (34, 38), (18, 30)]
    pygame.draw.polygon(s, (66, 50, 46), top + under)
    # 石積みの上面と縁
    pygame.draw.polygon(s, (118, 92, 70), top + [(108, 22), (4, 22)])
    for x in range(8, 104, 12):
        pygame.draw.line(s, (80, 60, 50), (x, 15 + (x % 3)), (x, 22))
    pygame.draw.line(s, (150, 120, 86), (6, 17), (106, 17))
    for _ in range(80):
        x, y = rng.randrange(112), rng.randrange(24, 56)
        if s.get_at((x, y)).a:
            s.set_at((x, y), (48, 36, 34, 255))
    # 吊り下がる結晶片（浮かせている青）
    for x, y in ((40, 50), (66, 52)):
        pygame.draw.polygon(s, C0, [(x, y - 4), (x + 3, y), (x, y + 6), (x - 3, y)])
        s.set_at((x, y), C1)
    if cracked:
        for x0 in (30, 58, 82):
            x, y = x0, 14
            while y < 46:
                nx, ny = x + rng.choice((-3, -2, 2, 3)), y + 5
                pygame.draw.line(s, C1, (x, y), (nx, ny))
                pygame.draw.line(s, C0, (x + 1, y), (nx + 1, ny))
                x, y = nx, ny
    return outline(s)


def fx_wave(i: int) -> pygame.Surface:
    """剣圧の三日月（斬り上げ・薙ぎ払いの軌跡）。64x64、右向き。"""
    s = pygame.Surface((64, 64), pygame.SRCALPHA)
    r0 = 26 + i * 3
    for a in range(-70, 71, 2):
        rad = math.radians(a)
        for k, col in ((0, C2), (2, C1), (4, C0)):
            x = 8 + math.cos(rad) * (r0 - k)
            y = 32 + math.sin(rad) * (r0 - k) * 0.9
            thick = 1 if abs(a) > 50 else 2
            pygame.draw.circle(s, (*col, 230 - k * 30), (round(x), round(y)), thick)
    return s


def outline(s: pygame.Surface) -> pygame.Surface:
    w, h = s.get_size()
    out = s.copy()
    for y in range(h):
        for x in range(w):
            if s.get_at((x, y)).a:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                xx, yy = x + dx, y + dy
                if 0 <= xx < w and 0 <= yy < h and s.get_at((xx, yy)).a > 128:
                    out.set_at((x, y), (*OUT, 255))
                    break
    return out


def pack(items, columns, cell_w, cell_h):
    rows = (len(items) + columns - 1) // columns
    sheet = pygame.Surface((columns * cell_w, rows * cell_h), pygame.SRCALPHA)
    rects = {}
    for i, (name, surf) in enumerate(items):
        x, y = (i % columns) * cell_w, (i // columns) * cell_h
        sheet.blit(surf, (x, y))
        rects[name] = [x, y, surf.get_width(), surf.get_height()]
    return sheet, rects


def main():
    pygame.init()
    poses = build_poses()
    frames = [(name, render(P)) for name, P in poses.items()]
    body, body_rects = pack(frames, 6, FRAME_W, FRAME_H)
    fx = []
    fx += [(f"aura_{i}", fx_aura(i)) for i in range(4)]
    fx += [(f"shard_{i}", fx_rock(8 + (i % 3) * 3, 40 + i)) for i in range(6)]
    fx += [("island", fx_island(False)), ("island_cracked", fx_island(True))]
    fx += [("boulder", fx_rock(68, 9, cracked=True)), ("debris", fx_rock(22, 5))]
    fx += [(f"wave_{i}", fx_wave(i)) for i in range(3)]
    fx_sheet, fx_rects = pack(fx, 6, 112, 140)
    pygame.image.save(body, os.path.join(HERE, "count_body.png"))
    pygame.image.save(fx_sheet, os.path.join(HERE, "count_fx.png"))
    meta = {
        "note": "ステージ1ボス「伯爵」。本体は右向き、anchor は足元中央（コマ内座標）。兜〜足元 120px。",
        "body": {"image": "count_body.png", "anchor": list(ANCHOR), "frames": body_rects,
                 "anims": {k: {"frames": v[0], "frame_time": v[1]} for k, v in ANIMS.items()}},
        "fx": {"image": "count_fx.png", "frames": fx_rects,
               "anchors": {"aura": [48, 132]}},
    }
    with open(os.path.join(HERE, "count_sprites.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    # 確認用プレビュー（3倍）
    names = [n for n, _ in frames]
    cols = 7
    scale = 3
    pw, ph = 150, 140
    rows = (len(names) + cols - 1) // cols
    prev = pygame.Surface((cols * pw * scale // 2, rows * ph * scale // 2 + 20))
    prev.fill((70, 62, 66))
    font = pygame.font.SysFont("consolas", 14)
    for i, (name, surf) in enumerate(frames):
        crop = surf.subsurface(pygame.Rect(ANCHOR[0] - 75, ANCHOR[1] - 132, pw, ph - 4))
        big = pygame.transform.scale_by(crop, scale / 2)
        x, y = (i % cols) * pw * scale // 2, (i // cols) * ph * scale // 2
        prev.blit(big, (x, y))
        prev.blit(font.render(name, True, (230, 230, 230)), (x + 4, y + 4))
    pygame.image.save(prev, os.path.join(HERE, "count_preview.png"))
    print(len(frames), "frames,", len(fx), "fx")


if __name__ == "__main__":
    main()
