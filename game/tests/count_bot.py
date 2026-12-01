"""伯爵戦の自動操作ボット（テスト用の共通部品。unittest の探索対象ではない）。

実際の入力（左右・ジャンプ・下・クリック）だけで操作する:
    - 大岩の予告が出たら予告地点へ移動する（同じ段なら歩く、上層からは S+Space で降りる、
      地下へは床の切れ目から落ちる、地下からは段を跳んで上がる、水路は跳び越える）
    - 予告地点の中で接地し、テレポートが使えれば伯爵をクリックして位置を交換する
    - 予告がない間は、薙ぎ払いの範囲に入っていれば振り抜き直前に跳び、
      跳躍斬りの範囲に入っていれば範囲の外へ走る
"""
from __future__ import annotations

from bosses.stage1 import BOULDER_R, MARK_HALF, surface_of
from systems.input import InputState
from systems.world import PLAYING
from tests import stage1_bot

DT = stage1_bot.DT


class CountBot:
    def __init__(self, world, swap=True, dodge=True, late=0.0):
        self.w = world
        self.inp = InputState()
        self.swap = swap
        self.dodge = dodge
        self.late = late          # 予告地点に着いてから交換を遅らせる秒数（失敗の再現用）
        self.jump_held_until = 0.0
        self.clicked = False
        self.swaps = 0
        self.damage_taken = 0
        self.on_mark_since = None

    # -- 入力の補助 -----------------------------------------------------------
    def _dir(self, d):
        self.inp.simulate_release("left")
        self.inp.simulate_release("right")
        if d > 0:
            self.inp.simulate_press("right")
        elif d < 0:
            self.inp.simulate_press("left")

    def _jump(self, hold=0.3):
        p = self.w.player
        if self.inp.held("jump"):
            self.inp.simulate_release("jump")
            return
        if p.on_ground or p.jumps_used < p.stats["max_jumps"]:
            self.inp.simulate_press("jump")
            self.jump_held_until = self.w.elapsed + hold

    # -- 移動 -----------------------------------------------------------------
    def go_to(self, tx, ty):
        w, p = self.w, self.w.player
        r = p.rect
        ps = surface_of(r.centerx, r.bottom) if p.on_ground else None
        ts = surface_of(tx, ty)
        dx = tx - r.centerx
        self.inp.simulate_release("down")
        if not p.on_ground:
            self._dir(1 if dx > 4 else -1 if dx < -4 else 0)
            # 目標より低いまま落ち始めたら二段ジャンプ
            if p.vy > 0 and r.bottom > ty - 8 and ty < 500 and ts[3] < r.bottom + 30:
                self._jump(0.25)
            return
        if ps is None or ts is None:
            self._dir(1 if dx > 0 else -1)
            return
        if ps[0] == ts[0]:
            if abs(dx) <= 6:
                self._dir(0)
            else:
                self._dir(1 if dx > 0 else -1)
            return
        if ps[4]:      # 上層の一方通行足場から降りる
            self._dir(0)
            self.inp.simulate_press("down")
            if not self.inp.held("jump"):
                self.inp.simulate_press("jump")
            else:
                self.inp.simulate_release("jump")
            return
        self._dir(1 if dx > 0 else -1)
        if ts[3] < ps[3] - 1:
            # 上の段へ: 段の壁の近く、または水路の向こうへ跳ぶ
            self._jump(0.35)
        elif ts[3] == ps[3] and ps[0] in ("W", "E"):
            # 水路を跳び越える（端から跳ぶ）
            edge = ps[2] if dx > 0 else ps[1]
            if abs(edge - r.centerx) < 26:
                self._jump(0.35)

    # -- 1ステップ ------------------------------------------------------------
    def tick(self):
        w = self.w
        b = w.arena_boss
        inp = self.inp
        if self.jump_held_until and w.elapsed >= self.jump_held_until:
            inp.simulate_release("jump")
            self.jump_held_until = 0.0
        if self.clicked:
            stage1_bot.release_click(inp)
            self.clicked = False
        hp = w.player.hp
        boulder = getattr(b, "boulder", None) if b.alive else None
        boss_on_mark = boulder is not None and abs(b.x - boulder.x) <= MARK_HALF and b.foot_y == boulder.floor_y
        if boulder is not None and not boulder.falling and self.swap and not boss_on_mark:
            p = w.player
            self.go_to(boulder.x, boulder.floor_y)
            on_mark = (p.on_ground and abs(p.rect.centerx - boulder.x) <= MARK_HALF - 8
                       and abs(p.rect.bottom - boulder.floor_y) < 1)
            if on_mark:
                self._dir(0)
                if self.on_mark_since is None:
                    self.on_mark_since = w.elapsed
            if (on_mark and w.teleport.ready and b.can_be_teleported()
                    and w.elapsed - self.on_mark_since >= self.late):
                stage1_bot.click(w, inp, b)
                self.clicked = True
        else:
            self.on_mark_since = None
            if boss_on_mark and abs(w.player.rect.centerx - boulder.x) < MARK_HALF + BOULDER_R:
                # 伯爵を送ったら大岩の下から離れる
                self._dir(1 if w.player.rect.centerx >= boulder.x else -1)
            else:
                self._dodge(b)
        if w.update(DT, inp):
            inp.clear_edges()
        if self.clicked and w.teleport.last_result is not None and w.teleport.last_result.ok:
            self.swaps += 1
            w.teleport.last_result = None
        self.damage_taken += max(0, hp - w.player.hp)

    def _dodge(self, b):
        w, p = self.w, self.w.player
        if not self.dodge or not b.alive or b.zone is None:
            self._dir(0)
            return
        z = b.zone
        if not z.inflate(8, 0).colliderect(p.rect):
            self._dir(0)
            return
        if b.phase == "sweep_wind":
            self._dir(0)
            if b.until - w.elapsed < 0.14 and p.on_ground:
                self._jump(0.3)
        elif b.phase in ("jump_wind", "jump"):
            # 範囲の外へ（同じ面の広い側へ）
            s = surface_of(p.rect.centerx, p.rect.bottom)
            left_room = z.left - (s[1] if s else z.left)
            right_room = (s[2] if s else z.right) - z.right
            self._dir(-1 if left_room > right_room else 1)

    def leave_arena_floor(self, until, seconds=3):
        """撃破演出の間に中層の東側（x=4300）へ戻る（地下や上層で倒した場合の脱出準備）。"""
        for _ in range(round(seconds / DT)):
            if until() or self.w.state != PLAYING:
                return
            if self.jump_held_until and self.w.elapsed >= self.jump_held_until:
                self.inp.simulate_release("jump")
                self.jump_held_until = 0.0
            self.go_to(4300, 422)
            if self.w.update(DT, self.inp):
                self.inp.clear_edges()

    def run(self, until, seconds=120):
        for _ in range(round(seconds / DT)):
            if until() or self.w.state != PLAYING:
                return
            self.tick()
