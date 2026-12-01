"""ステージ1ボス「伯爵」（大剣の重装騎士）。

主人公は直接攻撃できない。伯爵を倒す手段は「浮島粉砕」で落ちてくる大岩だけ:
    伯爵が浮島を斬り上げて砕く → 固い床の上に大岩の着弾予告が出る
    → 着弾前に主人公が予告地点に立ち、テレポート（既存の位置交換）で伯爵を予告地点へ送る
    → 大岩が伯爵に直撃して HP が 1 減る。失敗しても次の周期でまた浮島を砕く。

行動（phase）:
    ready       待機。次の行動時刻まで動かない
    chase       追跡。同じ段なら歩き・踏み込み、別の段なら跳躍（上層）・降下（地下）で移る
    hop_wind / hop  段の移動の踏み切りと跳躍（攻撃判定なし）
    sweep_wind / sweep / sweep_rec   薙ぎ払い（構えた時点で向き・段・範囲を固定）
    jump_wind / jump / jump_rec      跳躍斬り（構えた時点で着地の段・位置を固定）
    smash_wind / smash / smash_hold  浮島粉砕（大岩の着弾＋余韻まで保持）
    hurt        大岩の直撃後のひるみ

構えから攻撃判定が出るまでの間に、範囲を画面に示す。範囲は構えた時点のワールド座標で固定し、
主人公が段を移る・跳ぶ・離れることで避けられる。攻撃後は硬直（*_rec）がある。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from bosses.base import Boss
from systems.combat import Attack
from systems.collision import circle_rect_intersect

# 闘技場の立てる面（id, 左端, 右端, 上面y, 一方通行か）。stage_1_v3.json の配置と一致させる
SURFACES = (
    ("W", 3480, 3820, 422, False),
    ("SW", 3820, 3868, 486, False),
    ("C", 3868, 3972, 550, False),
    ("SE", 3972, 4020, 486, False),
    ("E", 4020, 4440, 422, False),
    ("A1", 3620, 3800, 365, True),
    ("A2", 4090, 4270, 365, True),
)


@dataclass(frozen=True)
class IslandDef:
    id: str
    x: float            # 島の中心
    y: float            # 島の中心
    floor_y: float      # 真下の固い床（大岩の着弾面）
    debris: tuple       # 小さな落石の着弾点 ((x, 床y), ...)


# 浮島は安全経路の足場（A1・A2・床）とは別の、当たり判定のない島。
# 大岩は上層の足場の下を避けた固い床（中層 W/E と地下水路の底）に落ちる
ISLANDS = (
    IslandDef("I1", 3552, 176, 422, ((3498, 422), (3606, 422))),
    IslandDef("I2", 3920, 96, 550, ((3846, 486), (3994, 486))),
    IslandDef("I3", 4356, 140, 422, ((4292, 422), (4420, 422))),
)
MARK_HALF = 36          # 大岩の着弾予告の半幅（この中に立って交換すると伯爵が直撃を受ける）
BOULDER_R = 32
DEBRIS_R = 9
ISLAND_REGROW = 6.0

# HP ごとの速さ（HP が減るほど速くなる。構えは最短でも 0.6 秒）
TUNING = {
    3: dict(walk=118, idle=0.7, sweep_wind=0.85, jump_wind=0.8, smash_wind=0.8, boulder=2.8),
    2: dict(walk=134, idle=0.55, sweep_wind=0.75, jump_wind=0.7, smash_wind=0.7, boulder=2.6),
    1: dict(walk=150, idle=0.45, sweep_wind=0.65, jump_wind=0.6, smash_wind=0.65, boulder=2.45),
}
SWEEP_REACH = 204       # 薙ぎ払いの前方の届く距離（本体中心から）
SWEEP_BACK = 34
SWEEP_H = 52            # 足元からの高さ（主人公が跳べば避けられる。上層 y=365 には届かない）
SWEEP_ACTIVE, SWEEP_REC = 0.16, 0.9
JUMP_HALF, JUMP_H = 64, 100
JUMP_FLIGHT, JUMP_ACTIVE, JUMP_REC = 0.62, 0.12, 1.0
HOP_WIND, HOP_FLIGHT = 0.28, 0.55
STEP_SPEED, STEP_TIME = 380.0, 0.24
CHASE_LIMIT = 2.4
HOP_REACH = 260         # 1回の段移りで跳ぶ水平距離の上限（届かなければ歩いて寄る）
SMASH_STRIKE = 0.3      # 斬り上げから島が砕けるまで
SMASH_AFTER = 0.5       # 大岩の着弾後の余韻
HURT_TIME = 1.4
CYCLE = ("sweep", "jump", "smash")


def surface_of(x: float, foot_y: float, tol: float = 2.0, solid_only=False):
    """足元 (x, foot_y) が乗る、またはその直下で最も高い面。"""
    best = None
    for s in SURFACES:
        if solid_only and s[4]:
            continue
        if s[1] <= x < s[2] and s[3] >= foot_y - tol and (best is None or s[3] < best[3]):
            best = s
    return best


def clamp_on(surface, x: float, half: float) -> float:
    lo, hi = surface[1] + half, surface[2] - half
    if lo > hi:
        return (surface[1] + surface[2]) / 2
    return min(max(x, lo), hi)


# ---------------------------------------------------------------------------
# 攻撃判定
# ---------------------------------------------------------------------------
class ZoneAttack(Attack):
    """構えた時点で固定したワールド座標の矩形（薙ぎ払い・跳躍斬りの着地）。"""

    def __init__(self, owner, rect, active, kind, direction=1):
        super().__init__(owner, 1, 0.0, active, target_team="player", hitstop_frames=0)
        self.rect = pygame.FRect(rect)
        self.kind = kind
        self.direction = direction

    def overlaps(self, rect):
        return self.rect.colliderect(rect)

    def draw(self, surface, camera):
        from bosses import count_art
        count_art.draw_zone_strike(surface, camera, self)


class FallingRock(Attack):
    """浮島から落ちる岩。予告（warn）→ 落下（fall）→ 着弾で消える。

    大岩（big=True）は伯爵が位置交換された後なら伯爵にも当たる（自傷）。
    小さな落石は主人公だけに当たる。
    """

    def __init__(self, owner, x, top_y, floor_y, warn, fall, big):
        super().__init__(owner, 1, 0.0, 0.0, target_team="player", hitstop_frames=4 if big else 0)
        self.x, self.top_y, self.floor_y = x, top_y, floor_y
        self.radius = BOULDER_R if big else DEBRIS_R
        self.warn, self.fall, self.big = warn, fall, big
        self.y = top_y
        self.prev_y = top_y
        self.self_harm_armed = False
        self.landed = False

    @property
    def impact_in(self) -> float:
        return max(0.0, self.warn + self.fall - self.timer)

    @property
    def falling(self) -> bool:
        return self.timer > self.warn

    @property
    def is_active(self) -> bool:
        # 着弾したフレームの移動分も判定する（done の攻撃は CombatSystem が次から飛ばす）
        return self.falling

    @property
    def mark_rect(self) -> pygame.FRect:
        half = MARK_HALF if self.big else DEBRIS_R + 6
        return pygame.FRect(self.x - half, self.floor_y - 6, half * 2, 6)

    def advance(self, dt, terrain):
        self.timer += dt
        self.prev_y = self.y
        if not self.falling:
            return
        t = min(1.0, (self.timer - self.warn) / self.fall)
        self.y = self.top_y + (self.floor_y - self.radius - self.top_y) * t * t
        if t >= 1.0:
            self.landed = True
            self.done = True

    def overlaps(self, rect):
        steps = max(1, math.ceil(abs(self.y - self.prev_y) / 6))
        return any(circle_rect_intersect(self.x, self.prev_y + (self.y - self.prev_y) * i / steps,
                                         self.radius, rect) for i in range(steps + 1))

    def on_owner_teleported(self):
        if self.big and not self.done:
            self.self_harm_armed = True

    def extra_targets(self):
        if self.self_harm_armed and getattr(self.owner, "alive", False):
            return (self.owner,)
        return ()

    def draw(self, surface, camera):
        from bosses import count_art
        count_art.draw_rock(surface, camera, self)


# ---------------------------------------------------------------------------
class Stage1Boss(Boss):
    TYPE = "stage1_boss"
    display_name = "伯爵"
    arena_view = (3480, 20)
    entry_barrier = pygame.FRect(3456, -400, 24, 1400)
    exit_barriers = (pygame.FRect(4440, -400, 24, 1400),)
    arena_barriers = (entry_barrier, *exit_barriers)
    BODY = (44, 120)     # 兜〜足元が主人公（40px）の3倍。細身

    def __init__(self, x, foot_y, enemy_id=""):
        super().__init__(x, foot_y, enemy_id, {
            "hp": 3, "body_w": self.BODY[0], "body_h": self.BODY[1], "projectile_self_damage": 1,
            # 本体の接触ダメージなし（大きな体に重なるたびに削られないよう、被弾は剣と落石だけ）
            "contact_damage": 0,
        })
        self.facing = -1
        self.phase = "ready"
        self.phase_start = 0.0
        self.until = 0.0
        self.next_action = 0.0
        self.cycle_index = 0
        self.hurt_until = 0.0
        self.zone: pygame.FRect | None = None      # 構えで固定した攻撃範囲
        self.target_surface = None
        self.flight = None                         # (x0, y0, x1, y1, 開始, 時間, 高さ)
        self.step_until = 0.0
        self.stepped = False
        self.hopped = False
        self.smash_island: IslandDef | None = None
        self.boulder: FallingRock | None = None
        self.islands_broken: dict[str, float] = {}   # id → 砕けた時刻
        self.island_shake: dict[str, float] = {}
        self.events: list = []                       # 描画用の短い演出 (種類, x, y, 時刻)
        self.attempts = 0                            # 浮島粉砕の回数（検証用）
        self.time = 0.0

    # -- 戦闘開始 -----------------------------------------------------------
    def should_engage(self, world):
        return world.player.rect.left >= 3500

    def engage(self, world):
        super().engage(world)
        self.next_action = world.elapsed + max(world.teleport.cooldown_remaining, 0.6)

    @property
    def tune(self):
        return TUNING[max(1, min(3, int(self.hp)))]

    @property
    def flying(self) -> bool:
        return self.flight is not None

    def can_be_teleported(self):
        return self.engaged and not self.flying and super().can_be_teleported()

    # -- 被弾 ---------------------------------------------------------------
    def take_damage(self, amount, source=None):
        if not isinstance(source, FallingRock) or source.owner is not self or not source.self_harm_armed:
            return False
        if self.anim_time < self.hurt_until:
            return False
        self.hurt_until = self.anim_time + HURT_TIME
        return super().take_damage(amount, source)

    def can_be_hit(self):
        return super().can_be_hit() and self.anim_time >= self.hurt_until

    def on_self_hit(self, world):
        for attack in world.combat.attacks:
            if attack.owner is self:
                attack.done = True
        self.boulder = None
        self.zone = None
        self.flight = None
        self.cycle_index = 0
        self._set(world, "hurt", world.elapsed + HURT_TIME)

    def on_teleported(self, world):
        super().on_teleported(world)
        now = world.elapsed
        self.flight = None
        if self.phase in ("smash", "smash_hold", "hurt"):
            return      # 大岩を待つ間・ひるみ中は動かない（予告地点に送られたら直撃を受ける）
        # 構え中に交換されたら攻撃を取りやめ、向き直ってから次の行動へ
        self.zone = None
        self.next_action = max(self.next_action, now + 0.6)
        self._set(world, "ready", now + 0.6)

    # -- 物理 -----------------------------------------------------------------
    def _apply_gravity(self, dt, terrain):
        if self.flying:
            return
        super()._apply_gravity(dt, terrain)

    def _fly(self, world):
        x0, y0, x1, y1, t0, dur, h = self.flight
        t = min(1.0, (world.elapsed - t0) / dur)
        self.x = x0 + (x1 - x0) * t
        self.foot_y = y0 + (y1 - y0) * t - 4 * h * t * (1 - t)
        if t >= 1.0:
            self.flight = None
            self.x, self.foot_y = x1, y1
            self.vy = 0.0
            self.airborne = False
            return True
        return False

    def _launch(self, world, x1, y1, dur, apex):
        h = apex + max(0.0, self.foot_y - y1) * 0.5
        self.flight = (self.x, self.foot_y, x1, y1, world.elapsed, dur, h)
        if abs(x1 - self.x) > 1:
            self.facing = 1 if x1 > self.x else -1

    # -- 補助 -----------------------------------------------------------------
    def _set(self, world, phase, until=0.0):
        self.phase = phase
        self.phase_start = world.elapsed
        self.until = until

    def _player_surface(self, world):
        p = world.player.rect
        return surface_of(p.centerx, p.bottom) or surface_of(p.centerx, -1e9)

    def _my_surface(self):
        return surface_of(self.x, self.foot_y)

    def _sweep_zone(self, direction):
        x0 = self.x - direction * SWEEP_BACK
        x1 = self.x + direction * SWEEP_REACH
        left, right = min(x0, x1), max(x0, x1)
        return pygame.FRect(left, self.foot_y - SWEEP_H, right - left, SWEEP_H)

    # -- AI -------------------------------------------------------------------
    def update(self, dt, world):
        self.time = world.elapsed
        super().update(dt, world)

    def update_ai(self, dt, world):
        now = world.elapsed
        for iid, t in list(self.islands_broken.items()):
            if now - t >= ISLAND_REGROW:
                del self.islands_broken[iid]
        self.events = [e for e in self.events if now - e[3] < 0.6]
        if self.boulder is not None and self.boulder.done:
            if self.boulder.landed:
                self.events.append(("impact", self.boulder.x, self.boulder.floor_y, now))
                world.effects.burst(self.boulder.x, self.boulder.floor_y - 8, (120, 100, 90), 16, 220, 0.5)
            self.boulder = None
        if self.flying:
            landed = self._fly(world)
            if landed:
                self._on_land(world)
            return
        handler = getattr(self, "_ai_" + self.phase)
        handler(dt, world, now)

    def _on_land(self, world):
        now = world.elapsed
        if self.phase == "jump":
            # 着地の瞬間に固定済みの範囲へ判定を出す
            world.combat.spawn(ZoneAttack(self, self.zone, JUMP_ACTIVE, "jump", self.facing))
            world.effects.burst(self.x, self.foot_y - 4, (110, 180, 255), 14, 200, 0.4)
            self._set(world, "jump_rec", now + JUMP_REC)
        elif self.phase == "hop":
            self._set(world, "chase", self.until)

    def _ai_ready(self, dt, world, now):
        if now < self.next_action or self.airborne:
            return
        px = world.player.rect.centerx
        self.facing = 1 if px > self.x else -1
        action = CYCLE[self.cycle_index % len(CYCLE)]
        self.cycle_index += 1
        if action == "smash" and not self._start_smash(world):
            action = "sweep"
        if action == "sweep":
            self.stepped = self.hopped = False
            self._set(world, "chase", now + CHASE_LIMIT)
        elif action == "jump":
            self._start_jump(world)

    def _ai_chase(self, dt, world, now):
        if now >= self.until:
            self._start_jump(world)      # 追いつけない段・端にいても跳躍斬りで届く
            return
        p = world.player.rect
        ps, ms = self._player_surface(world), self._my_surface()
        gap = p.centerx - self.x
        direction = 1 if gap > 0 else -1
        if ps is not None and ms is not None and ps[0] != ms[0]:
            # 別の段: 跳び移れる距離までは歩いて寄り、上層へは跳躍・地下へは降下する
            self.facing = direction
            tx = clamp_on(ps, p.centerx - direction * 96, self.width / 2 + 2)
            if abs(tx - self.x) > HOP_REACH:
                near = clamp_on(ps, self.x, self.width / 2 + 2)
                if abs(near - self.x) > HOP_REACH and self.try_move(direction * self.tune["walk"] * dt,
                                                                    world.terrain):
                    return
                tx = near if abs(near - self.x) <= HOP_REACH else tx
            if not self.hopped:
                self.hopped = True
                self.hop_target = (tx, ps[3])
                self._set(world, "hop_wind", self.until)
                self.hop_at = now + HOP_WIND
            return
        self.facing = direction
        if abs(gap) <= SWEEP_REACH - 24:
            self._start_sweep(world)
            return
        if now < self.step_until:
            if not self.try_move(direction * STEP_SPEED * dt, world.terrain):
                self.step_until = now
            return
        if not self.stepped and abs(gap) <= SWEEP_REACH + 130:
            self.stepped = True          # 地上の踏み込み
            self.step_until = now + STEP_TIME
            return
        self.try_move(direction * self.tune["walk"] * dt, world.terrain)

    def _ai_hop_wind(self, dt, world, now):
        if now >= self.hop_at:
            self._set(world, "hop", self.until)
            self._launch(world, *self.hop_target, HOP_FLIGHT, 70)

    def _ai_hop(self, dt, world, now):
        self._set(world, "chase", self.until)

    def _start_sweep(self, world):
        self.zone = self._sweep_zone(self.facing)
        self._set(world, "sweep_wind", world.elapsed + self.tune["sweep_wind"])

    def _ai_sweep_wind(self, dt, world, now):
        if now + 1e-9 < self.until:
            return
        world.combat.spawn(ZoneAttack(self, self.zone, SWEEP_ACTIVE, "sweep", self.facing))
        self._set(world, "sweep", now + SWEEP_ACTIVE)

    def _ai_sweep(self, dt, world, now):
        if now + 1e-9 >= self.until:
            self._set(world, "sweep_rec", now + SWEEP_REC)

    def _ai_sweep_rec(self, dt, world, now):
        if now + 1e-9 >= self.until:
            self.zone = None
            self.next_action = now + self.tune["idle"]
            self._set(world, "ready")

    def _start_jump(self, world):
        p = world.player.rect
        ps = self._player_surface(world) or self._my_surface()
        tx = clamp_on(ps, p.centerx, self.width / 2 + 2)
        self.target_surface = ps
        self.jump_target = (tx, ps[3])
        self.zone = pygame.FRect(tx - JUMP_HALF, ps[3] - JUMP_H, JUMP_HALF * 2, JUMP_H)
        self.facing = 1 if tx >= self.x else -1
        self._set(world, "jump_wind", world.elapsed + self.tune["jump_wind"])

    def _ai_jump_wind(self, dt, world, now):
        if now + 1e-9 >= self.until:
            self._set(world, "jump")
            self._launch(world, *self.jump_target, JUMP_FLIGHT, 150)

    def _ai_jump(self, dt, world, now):
        pass

    def _ai_jump_rec(self, dt, world, now):
        if now + 1e-9 >= self.until:
            self.zone = None
            self.next_action = now + self.tune["idle"]
            self._set(world, "ready")

    # -- 浮島粉砕 -------------------------------------------------------------
    def intact_islands(self):
        return [i for i in ISLANDS if i.id not in self.islands_broken]

    def _start_smash(self, world) -> bool:
        px = world.player.rect.centerx
        options = [i for i in self.intact_islands() if abs(i.x - self.x) >= 120]
        if not options:
            return False
        # 主人公から近い予告地点（届く距離で狙わせる）
        island = min(options, key=lambda i: (abs(i.x - px), i.x))
        self.smash_island = island
        self.facing = 1 if island.x >= self.x else -1
        self.island_shake[island.id] = world.elapsed
        self.attempts += 1
        self._set(world, "smash_wind", world.elapsed + self.tune["smash_wind"])
        return True

    def _ai_smash_wind(self, dt, world, now):
        if now + 1e-9 >= self.until:
            self.events.append(("wave", self.x, self.foot_y - 120, now))
            self._set(world, "smash", now + SMASH_STRIKE)

    def _ai_smash(self, dt, world, now):
        if now + 1e-9 < self.until:
            return
        isl = self.smash_island
        self.islands_broken[isl.id] = now
        world.effects.burst(isl.x, isl.y, (120, 100, 90), 18, 240, 0.6)
        world.effects.burst(isl.x, isl.y, (110, 180, 255), 10, 180, 0.4)
        warn = self.tune["boulder"] - 0.55
        self.boulder = FallingRock(self, isl.x, isl.y, isl.floor_y, warn, 0.55, big=True)
        world.combat.spawn(self.boulder)
        for k, (dx, fy) in enumerate(isl.debris):
            world.combat.spawn(FallingRock(self, dx, isl.y + 10, fy, 0.75 + 0.3 * k, 0.4, big=False))
        # 主人公の足元にも1つ（固い床にいるときだけ。予告地点の中は除く）
        p = world.player.rect
        ps = surface_of(p.centerx, p.bottom, solid_only=True)
        if ps is not None and abs(p.centerx - isl.x) > MARK_HALF + 40 and abs(p.bottom - ps[3]) < 2:
            world.combat.spawn(FallingRock(self, p.centerx, 30, ps[3], 0.95, 0.4, big=False))
        self._set(world, "smash_hold", now + self.tune["boulder"] + SMASH_AFTER)

    def _ai_smash_hold(self, dt, world, now):
        if now + 1e-9 >= self.until and self.boulder is None:
            self.smash_island = None
            self.next_action = now + self.tune["idle"]
            self._set(world, "ready")

    def _ai_hurt(self, dt, world, now):
        if now + 1e-9 >= self.until:
            self.next_action = now + 0.3
            self._set(world, "ready")

    # -- 描画 -----------------------------------------------------------------
    def draw(self, surface, camera):
        from bosses import count_art
        count_art.draw_boss(surface, camera, self)

    def draw_arena(self, surface, camera):
        """浮島と攻撃予告（本体より奥に描く）。ボス撃破後も浮島は残す。"""
        from bosses import count_art
        count_art.draw_arena(surface, camera, self)
