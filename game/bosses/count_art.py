"""伯爵の描画（ドット素材の読み込み・アニメーション・攻撃予告・浮島・落石）。見た目のみ。

素材は assets/sprites/boss_count/（build_count_sprites.py で再生成）。
本体のシートは右向きで、左向きは左右反転して使う。オーラと石片は本体と別のエフェクト。
"""
from __future__ import annotations

import json
import math
import os

import pygame

import config

ASSET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "assets", "sprites", "boss_count")
_cache: dict = {}
DANGER = (235, 70, 50)
DANGER_HI = (255, 190, 120)


def _sheet():
    if "meta" not in _cache:
        with open(os.path.join(ASSET_DIR, "count_sprites.json"), encoding="utf-8") as f:
            meta = json.load(f)
        body = pygame.image.load(os.path.join(ASSET_DIR, meta["body"]["image"]))
        fx = pygame.image.load(os.path.join(ASSET_DIR, meta["fx"]["image"]))
        if pygame.display.get_surface() is not None:
            body, fx = body.convert_alpha(), fx.convert_alpha()
        _cache.update(meta=meta, body=body, fx=fx, frames={}, fxf={})
    return _cache


def body_frame(name: str, flip: bool) -> pygame.Surface:
    c = _sheet()
    key = (name, flip)
    if key not in c["frames"]:
        img = c["body"].subsurface(pygame.Rect(c["meta"]["body"]["frames"][name])).copy()
        c["frames"][key] = pygame.transform.flip(img, True, False) if flip else img
    return c["frames"][key]


def fx_frame(name: str, flip: bool = False) -> pygame.Surface:
    c = _sheet()
    key = (name, flip)
    if key not in c["fxf"]:
        img = c["fx"].subsurface(pygame.Rect(c["meta"]["fx"]["frames"][name])).copy()
        c["fxf"][key] = pygame.transform.flip(img, True, False) if flip else img
    return c["fxf"][key]


def anim_frame(anim: str, t: float, loop: bool) -> str:
    a = _sheet()["meta"]["body"]["anims"][anim]
    frames, ft = a["frames"], a["frame_time"]
    i = int(max(0.0, t) / ft)
    return frames[i % len(frames)] if loop else frames[min(i, len(frames) - 1)]


def pose_of(boss) -> tuple[str, float, bool]:
    """(アニメ名, 経過秒, ループするか)"""
    t = boss.time - boss.phase_start
    ph = boss.phase
    if ph == "chase":
        if boss.time < boss.step_until:
            return "step", t, True
        return "walk", t, True
    if ph == "hop_wind" or ph == "jump_wind":
        return "jump_crouch", t, False
    if ph in ("hop", "jump") and boss.flight is not None:
        x0, y0, x1, y1, t0, dur, h = boss.flight
        k = (boss.time - t0) / dur
        if ph == "hop" or k < 0.45:
            return "jump_rise", t, False
        return "jump_slam", (k - 0.45) / 0.55 * 0.16, False
    table = {"sweep_wind": "sweep_wind", "sweep": "sweep_hit", "sweep_rec": "sweep_rec",
             "jump_rec": "jump_land", "smash_wind": "smash_wind", "smash": "smash_hit",
             "smash_hold": "smash_hold", "hurt": "hurt"}
    if ph in table:
        return table[ph], t, False
    return "idle", boss.time, True


def draw_boss(surface, camera, boss) -> None:
    meta = _sheet()["meta"]
    ax, ay = meta["body"]["anchor"]
    flip = boss.facing < 0
    anim, t, loop = pose_of(boss)
    img = body_frame(anim_frame(anim, t, loop), flip)
    sx = round(boss.x - camera.x)
    sy = round(boss.foot_y - camera.y)
    # 青いオーラ（本体の後ろ）
    aura = fx_frame(f"aura_{int(boss.time * 8) % 4}", flip)
    a = aura.copy()
    a.set_alpha(150 + int(60 * math.sin(boss.time * 5)))
    surface.blit(a, (sx - 48, sy - 132), special_flags=pygame.BLEND_RGBA_ADD)
    _draw_orbit(surface, boss, sx, sy, front=False)
    if boss.phase == "hurt" and int(boss.time * 20) % 2 == 0:
        flash = img.copy()
        flash.fill((90, 120, 160, 0), special_flags=pygame.BLEND_RGBA_ADD)
        img = flash
    fx = ax if not flip else img.get_width() - ax
    surface.blit(img, (sx - fx, sy - ay))
    _draw_orbit(surface, boss, sx, sy, front=True)


def _draw_orbit(surface, boss, sx, sy, front: bool) -> None:
    """本体の周りを回る石片（本体と別のエフェクト）。"""
    for i in range(4):
        ang = boss.time * 1.6 + i * math.pi / 2
        z = math.sin(ang)
        if (z >= 0) != front:
            continue
        x = sx + math.cos(ang) * 34
        y = sy - 78 + math.sin(ang * 0.5 + i) * 18 + z * 6
        img = fx_frame(f"shard_{i % 6}")
        surface.blit(img, (round(x - img.get_width() / 2), round(y - img.get_height() / 2)))


def _alpha_rect(surface, rect, color, alpha, border=0, bcolor=None):
    r = pygame.Rect(round(rect.x), round(rect.y), round(rect.w), round(rect.h))
    s = pygame.Surface(r.size, pygame.SRCALPHA)
    s.fill((*color, alpha))
    surface.blit(s, r.topleft)
    if border:
        pygame.draw.rect(surface, bcolor or color, r, border)


def draw_arena(surface, camera, boss) -> None:
    now = boss.time
    from bosses.stage1 import ISLANDS, ISLAND_REGROW
    for isl in ISLANDS:
        broken = boss.islands_broken.get(isl.id)
        img = fx_frame("island")
        ox = oy = 0
        if broken is not None:
            grow = (now - broken) - (ISLAND_REGROW - 1.0)
            if grow <= 0:
                continue
            img = img.copy()
            img.set_alpha(int(255 * min(1.0, grow)))
        elif boss.smash_island is isl and boss.phase in ("smash_wind", "smash"):
            img = fx_frame("island_cracked")
            ox = round(math.sin(now * 60) * 2)
            oy = round(math.cos(now * 47))
        bob = round(math.sin(now * 1.3 + isl.x) * 2)
        surface.blit(img, (round(isl.x - camera.x - 56 + ox), round(isl.y - camera.y - 22 + bob + oy)))
    if not boss.alive:
        return
    ph = boss.phase
    if ph in ("sweep_wind", "jump_wind", "jump") and boss.zone is not None:
        total = max(1e-6, boss.until - boss.phase_start) if ph != "jump" else 1.0
        k = 1.0 if ph == "jump" else min(1.0, (now - boss.phase_start) / total)
        z = boss.zone.move(-camera.x, -camera.y)
        pulse = 0.5 + 0.5 * math.sin(now * 18)
        _alpha_rect(surface, z, DANGER, int(40 + 70 * k + 30 * pulse))
        pygame.draw.rect(surface, DANGER_HI, pygame.Rect(round(z.x), round(z.y), round(z.w), round(z.h)), 2)
        # 構えの進み具合（範囲の上端を左右から埋める）
        fill = round(z.w * k)
        pygame.draw.line(surface, (255, 240, 210), (round(z.centerx - fill / 2), round(z.top)),
                         (round(z.centerx + fill / 2), round(z.top)), 3)
        if ph == "sweep_wind":
            d = boss.facing
            for i in range(3):
                cx = z.centerx + d * (i - 1) * 40
                cy = z.centery
                pts = [(cx - d * 6, cy - 8), (cx + d * 6, cy), (cx - d * 6, cy + 8)]
                pygame.draw.lines(surface, DANGER_HI, False, pts, 3)
        else:
            for i in range(3):
                cx = z.centerx + (i - 1) * 36
                cy = z.top + 30 + (now * 60 % 20)
                pygame.draw.lines(surface, DANGER_HI, False, [(cx - 8, cy - 6), (cx, cy + 2), (cx + 8, cy - 6)], 3)
    if ph == "smash_wind" and boss.smash_island is not None:
        isl = boss.smash_island
        a = (boss.x - camera.x + boss.facing * 6, boss.foot_y - 120 - camera.y)
        b = (isl.x - camera.x, isl.y - camera.y + 16)
        n = 14
        for i in range(0, n, 2):
            p0 = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            p1 = (a[0] + (b[0] - a[0]) * (i + 1) / n, a[1] + (b[1] - a[1]) * (i + 1) / n)
            pygame.draw.line(surface, (120, 190, 255), p0, p1, 2)
    for kind, x, y, t0 in boss.events:
        age = now - t0
        if kind == "wave" and boss.smash_island is not None:
            isl = boss.smash_island
            k = min(1.0, age / 0.3)
            wx = x + (isl.x - x) * k
            wy = y + (isl.y - y) * k
            img = pygame.transform.rotate(fx_frame(f"wave_{int(age * 10) % 3}"), 90)
            surface.blit(img, (round(wx - camera.x - 32), round(wy - camera.y - 32)),
                         special_flags=pygame.BLEND_RGBA_ADD)
        elif kind == "impact":
            r = 20 + age * 160
            pygame.draw.circle(surface, (200, 170, 140), (round(x - camera.x), round(y - camera.y)),
                               round(r), 2)


def draw_rock(surface, camera, rock) -> None:
    sx = rock.x - camera.x
    if not rock.falling:
        # 着弾予告: 床の印・残り時間・落下線
        k = 1.0 - rock.impact_in / max(1e-6, rock.warn + rock.fall)
        m = rock.mark_rect.move(-camera.x, -camera.y)
        pulse = 0.5 + 0.5 * math.sin(rock.timer * (10 + 14 * k))
        if rock.big:
            hint = pygame.FRect(sx - 22, rock.floor_y - 120 - camera.y, 44, 120)
            _alpha_rect(surface, hint, config.COLORS["teleport"], int(28 + 30 * pulse), 1,
                        config.COLORS["teleport"])
            _alpha_rect(surface, pygame.FRect(m.x, m.y - 14, m.w, 20), DANGER, int(60 + 80 * pulse))
            pygame.draw.rect(surface, DANGER_HI, pygame.Rect(round(m.x), round(m.y - 14), round(m.w), 20), 2)
            # 残り時間の帯（減っていく）
            w = round(m.w * (1 - k))
            pygame.draw.rect(surface, (255, 240, 210), (round(m.centerx - w / 2), round(m.bottom + 2), w, 3))
            for i in range(0, int(rock.floor_y - rock.top_y), 16):
                y = rock.top_y + i - camera.y
                pygame.draw.line(surface, (*DANGER, ), (sx, y), (sx, y + 7), 1)
        else:
            _alpha_rect(surface, pygame.FRect(m.x, m.y - 4, m.w, 8), DANGER, int(70 + 90 * pulse), 1,
                        DANGER_HI)
        shake = round(math.sin(rock.timer * 70) * (1 + 2 * k))
        img = fx_frame("boulder" if rock.big else "debris")
        if rock.big:
            surface.blit(img, (round(sx - img.get_width() / 2 + shake), round(rock.top_y - camera.y - 30)))
        return
    img = fx_frame("boulder" if rock.big else "debris")
    surface.blit(img, (round(sx - img.get_width() / 2), round(rock.y - camera.y - img.get_height() / 2)))


def draw_zone_strike(surface, camera, attack) -> None:
    z = attack.rect.move(-camera.x, -camera.y)
    k = min(1.0, attack.timer / max(1e-6, attack.active))
    if attack.kind == "sweep":
        d = attack.direction
        img = fx_frame(f"wave_{min(2, int(k * 3))}", flip=d < 0)
        img = pygame.transform.scale(img, (round(z.w), round(z.h * 1.6)))
        surface.blit(img, (round(z.x), round(z.bottom - z.h * 1.4)), special_flags=pygame.BLEND_RGBA_ADD)
        _alpha_rect(surface, z, (120, 190, 255), int(90 * (1 - k)))
    else:
        for i in range(-3, 4):
            x = z.centerx + i * z.w / 7
            h = z.h * (0.6 + 0.4 * (1 - abs(i) / 3)) * (1 - k * 0.5)
            pygame.draw.line(surface, (140, 200, 255), (x, z.bottom), (x + i * 3, z.bottom - h), 2)
        pygame.draw.line(surface, (220, 240, 255), (z.left, z.bottom - 2), (z.right, z.bottom - 2), 3)
