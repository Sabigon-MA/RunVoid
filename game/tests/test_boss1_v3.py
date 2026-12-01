"""Stage 1 encounter regressions using the game physics and mouse input."""
import unittest

from stages import load_stage
from systems.input import InputState
from systems.teleport import FAIL_BLOCKED
from systems.world import CLEAR, DEAD, PLAYING, World
from tests import stage1_bot
from tests.count_bot import CountBot
from test_stage1_v3 import ROUTES


STAGE = load_stage("stage_1_v3.json")
DT = stage1_bot.DT


def step(world, inp):
    if world.update(DT, inp):
        inp.clear_edges()


def wait_for(world, condition, seconds=12):
    inp = InputState()
    for _ in range(round(seconds / DT)):
        if condition():
            return
        if world.state != PLAYING:
            break
        step(world, inp)
    raise AssertionError((world.state, world.death_cause, world.elapsed, world.player.rect,
                          world.arena_boss.phase, world.arena_boss.hp))


def click_boss(world):
    inp = InputState()
    stage1_bot.click(world, inp, world.arena_boss)
    step(world, inp)
    return world.teleport.last_result


def from_cp2():
    return World(STAGE, with_graphics=False, from_checkpoint=STAGE.checkpoints[-1])


def enter(world):
    inp = InputState()
    inp.simulate_press("right")
    while not world.arena_locked and world.state == PLAYING:
        step(world, inp)
    assert world.arena_locked


def fight(world, **kwargs):
    """伯爵を実際の入力で倒す（大岩の予告地点に立ち、伯爵と位置を交換する）。"""
    boss = world.arena_boss
    bot = CountBot(world, **kwargs)
    bot.run(lambda: not boss.alive, seconds=120)
    assert boss.death_cause == "attack", (world.state, world.death_cause, boss.hp, bot.swaps)
    assert bot.swaps == 3, bot.swaps
    world.fight_bot = bot
    return world.elapsed


def evacuate(world, route, jitter=0, on_frame=None):
    # 撃破演出（1.6秒）の間に中層へ戻ってから、従来の3経路の入力で脱出する
    p = world.player
    CountBot(world).leave_arena_floor(lambda: world.escape_open and p.on_ground and p.rect.bottom == 422
                                      and abs(p.rect.centerx - 4300) <= 6)
    wait_for(world, lambda: world.escape_open)
    p = world.player
    inp = InputState()
    start = world.elapsed
    min_gap = world.wall_distance
    landed = set()
    used = set()
    release_at = None
    jumps = {
        "mid": [(4780, 422), (5050, 422), (5300, 422)],
        "upper": [(4390 + jitter, 422), (4600 + jitter, 320),
                  (4910 + jitter, 222), (5260 + jitter, 222), (4780, 422),
                  (5050, 422), (5300, 422)],
        "lower": [(5070, 742), (5125, 636), (5185, 530), (5300, 422)],
    }[route]
    for _ in range(round(10 / DT)):
        if world.state != PLAYING:
            break
        if p.on_ground:
            landed.update(y for y in (222, 320, 422, 530, 636, 742)
                          if abs(p.rect.bottom - y) < 1)
            inp.simulate_release("jump")
            for i, (x, y) in enumerate(jumps):
                if i not in used and x <= p.rect.right <= x + 75 and abs(p.rect.bottom - y) < 1:
                    inp.simulate_press("jump")
                    if route == "mid" or (route == "upper" and i >= 4):
                        release_at = world.elapsed + 0.25
                    used.add(i)
                    break
        if release_at is not None and world.elapsed >= release_at:
            inp.simulate_release("jump")
            release_at = None
        if route == "lower" and 2 in used and 3 not in used and not p.on_ground and p.rect.left > 5240:
            inp.simulate_release("right")
        else:
            inp.simulate_press("right")
        step(world, inp)
        if on_frame is not None:
            on_frame(world)
        min_gap = min(min_gap, world.wall_distance)
    return world.elapsed - start, min_gap, landed


class EncounterTests(unittest.TestCase):
    def test_all_run_routes_join_arena(self):
        for route, kwargs in ROUTES.items():
            for dash in (False, True):
                with self.subTest(route=route, dash=dash):
                    result = stage1_bot.play(STAGE, policy="required", dash=dash, gate_delay=1,
                                             stop_at_run_goal=False, stop_at_arena=True, **kwargs)
                    w = result.world
                    self.assertTrue(result.reached_run_goal)
                    self.assertEqual(w.state, PLAYING)
                    self.assertEqual(w.latest_checkpoint.id, "CP2")
                    self.assertTrue(w.arena_locked)
                    self.assertEqual((w.camera.x, w.camera.y), (3480, 20))
                    self.assertGreater(w.teleport.cooldown_remaining, 0)
                    while not w.teleport.ready:
                        step(w, InputState())
                        if not w.teleport.ready:
                            self.assertEqual(w.arena_boss.phase, "ready")
                    fight(w)

    def test_cp2_restart_runs_full_fight_and_defeat_transition(self):
        w = from_cp2()
        self.assertEqual(w.player.rect.topleft, (3420, 382))
        self.assertEqual(w.wall.front_x, 2620)
        self.assertFalse(w.arena_locked)
        self.assertEqual(w.arena_boss.hp, 3)
        enter(w)
        stopped_at = w.wall.front_x
        fight(w)
        self.assertEqual(w.arena_boss.death_cause, "attack")
        self.assertEqual(w.hitstop_frames, 4)
        self.assertEqual(w.defeat_remaining, 1.6)
        self.assertFalse(w.combat.attacks)
        self.assertTrue(w.wall.paused)
        self.assertEqual(w.wall.front_x, stopped_at)
        self.assertEqual((w.camera.x, w.camera.y), (3480, 20))
        wait_for(w, lambda: w.escape_open)
        self.assertEqual(w.wall.front_x, max(stopped_at, w.player.rect.left - 640))
        self.assertEqual(w.wall.speed, 300)
        self.assertEqual(w.camera.anchor_y, w.player.rect.bottom)
        self.assertEqual(w.state, PLAYING)
        self.assertFalse(w.terrain.point_in_solid(4450, 200))
        self.assertFalse(w.terrain.point_in_solid(3460, 200))
        w.player.rect.right = 5761
        step(w, InputState())
        self.assertEqual(w.state, CLEAR)

    def test_barriers_and_invalid_clear(self):
        w = from_cp2()
        self.assertFalse(w.terrain.point_in_solid(3460, 200))
        self.assertTrue(w.terrain.point_in_solid(4450, 200))
        self.assertFalse(w.allows_teleport(w.arena_boss))
        enter(w)
        self.assertTrue(w.terrain.point_in_solid(3460, -180))
        self.assertTrue(w.terrain.point_in_solid(4450, 850))
        for a, b in [((3440, 300), (3490, 300)), ((4420, 300), (4480, 300))]:
            self.assertFalse(w.teleport.path_clear(w.terrain, a, b))
        bolt = w.arena_boss.fire(w, 4425, 300, 1, 0)
        bolt.advance(0.2, w.terrain)
        self.assertTrue(bolt.done)
        self.assertLess(bolt.x, 4464)
        self.assertTrue(all(not w.allows_teleport(e) for e in w.enemies if e is not w.arena_boss))
        w.kill_enemy(w.arena_boss, "fall")
        w.player.rect.right = 5761
        step(w, InputState())
        self.assertEqual(w.state, PLAYING)
        self.assertTrue(w.arena_locked)

    def test_airborne_checkpoint_and_blocked_swap(self):
        w = from_cp2()
        w.player.rect.topleft = (3421, 250)
        step(w, InputState())
        self.assertEqual(w.latest_checkpoint.id, "CP2")
        enter(w)
        self.assertEqual(click_boss(w).reason, FAIL_BLOCKED)
        self.assertTrue(w.teleport.ready)

    def test_escape_three_routes(self):
        for route, jitter, required in (("mid", 0, {422}), ("upper", 0, {320, 222}),
                                        ("upper", -20, {320, 222}), ("upper", 20, {320, 222}),
                                        ("lower", 0, {742, 636, 530})):
            with self.subTest(route=route, jitter=jitter):
                w = from_cp2()
                enter(w)
                fight(w)
                duration, min_gap, landed = evacuate(w, route, jitter)
                self.assertEqual(w.state, CLEAR, (duration, min_gap, landed, w.player.rect))
                self.assertGreater(min_gap, 0)
                self.assertTrue(required <= landed, landed)

    def test_missed_upper_takeoff_recovers_on_middle_floor(self):
        w = from_cp2()
        enter(w)
        fight(w)
        _, _, landed = evacuate(w, "upper", jitter=55)
        self.assertEqual(landed, {422})
        self.assertEqual(w.state, CLEAR)

    def test_waterway_step_blocks_some_sloped_shots(self):
        w = from_cp2()
        enter(w)
        b = w.arena_boss
        b.place_foot(4100, 422)
        w.player.place_foot(3930, 550)
        shot = b.fire_at_player(w, speed=180)
        shot.advance(1.5, w.terrain)
        self.assertTrue(shot.done)
        self.assertGreater(shot.x, 4020)

    def test_escape_fall_retries_latest_checkpoint(self):
        w = from_cp2()
        enter(w)
        fight(w)
        wait_for(w, lambda: w.escape_open)
        w.player.place_foot(5360, 422)
        wait_for(w, lambda: w.state == DEAD)
        self.assertEqual(w.death_cause, "fall")
        replay = World(STAGE, with_graphics=False, from_checkpoint=w.latest_checkpoint)
        self.assertEqual(replay.player.rect.topleft, (3420, 382))
        self.assertEqual(replay.wall.front_x, 2620)
        self.assertEqual(replay.arena_boss.foot_center, (4360, 422))
        self.assertEqual(replay.arena_boss.hp, 3)
        self.assertFalse(replay.escape_open)
        self.assertTrue(replay.teleport.ready)


# ---------------------------------------------------------------------------
# 伯爵（大剣・浮島粉砕・大岩への転送）
# ---------------------------------------------------------------------------
from bosses.stage1 import ISLANDS, MARK_HALF, SURFACES, FallingRock, surface_of  # noqa: E402
from systems.teleport import FAIL_INVALID  # noqa: E402


def arena(player, boss, cycle=0, hp=3):
    """闘技場に入り、主人公と伯爵を指定の位置に置いて、すぐ次の行動を始めさせる。"""
    w = from_cp2()
    enter(w)
    b = w.arena_boss
    b.hp = hp
    w.player.place_foot(*player)
    w.player.cancel_motion()
    b.place_foot(*boss)
    b.cycle_index = cycle
    b.next_action = w.elapsed
    while not w.teleport.ready:
        w.teleport.update(DT)
    step(w, InputState())
    return w, b


class CountTests(unittest.TestCase):
    def test_body_is_three_times_protagonist_and_sprites_cover_all_phases(self):
        import json
        import os
        import pygame
        from bosses import count_art
        w, b = arena((3600, 422), (4300, 422))
        self.assertEqual(b.body_rect.height, 3 * w.player.rect.height)
        self.assertLess(b.body_rect.width, b.body_rect.height / 2.5)   # 細身
        with open(os.path.join(count_art.ASSET_DIR, "count_sprites.json"), encoding="utf-8") as f:
            meta = json.load(f)
        sheet = pygame.image.load(os.path.join(count_art.ASSET_DIR, "count_body.png"))
        ax, ay = meta["body"]["anchor"]
        x, y, fw, fh = meta["body"]["frames"]["idle_0"]
        sub = sheet.subsurface((x, y, fw, fh))
        top = min(yy for yy in range(fh) for xx in range(fw) if sub.get_at((xx, yy)).a)
        self.assertEqual(ay - top, 121)     # 兜の先 120px + 1px の輪郭
        for phase in ("ready", "chase", "hop_wind", "sweep_wind", "sweep", "sweep_rec", "jump_wind",
                      "jump_rec", "smash_wind", "smash", "smash_hold", "hurt"):
            b.phase = phase
            anim, _, _ = count_art.pose_of(b)
            self.assertIn(anim, meta["body"]["anims"])
        for name in ("aura_0", "shard_0", "island", "island_cracked", "boulder", "debris", "wave_0"):
            self.assertIn(name, meta["fx"]["frames"])

    def test_sweep_locks_direction_and_layer_and_jump_dodges(self):
        for dodge in (False, True):
            with self.subTest(dodge=dodge):
                w, b = arena((4200, 422), (4330, 422), cycle=0)
                wait_for(w, lambda: b.phase == "sweep_wind")
                zone, facing = b.zone.copy(), b.facing
                self.assertEqual(zone.bottom, 422)
                self.assertLessEqual(zone.height, 52)
                self.assertGreaterEqual(b.until - w.elapsed, 0.6)    # 上下へ避ける時間
                bot = CountBot(w, dodge=dodge, swap=False)
                hp = w.player.hp
                bot.run(lambda: b.phase == "sweep_rec", 3)
                self.assertEqual((b.zone, b.facing), (zone, facing))
                self.assertEqual(w.player.hp, hp - (0 if dodge else 1))
                self.assertGreaterEqual(b.until - w.elapsed, 0.8)    # 攻撃後の硬直

    def test_sweep_direction_fixed_when_player_moves_behind(self):
        w, b = arena((4200, 422), (4330, 422), cycle=0)
        wait_for(w, lambda: b.phase == "sweep_wind")
        zone = b.zone.copy()
        w.player.place_foot(4420, 422)      # 構えの後で背後へ回る
        hp = w.player.hp
        wait_for(w, lambda: b.phase == "sweep_rec")
        self.assertEqual(b.zone, zone)
        self.assertEqual(w.player.hp, hp)

    def test_sweep_does_not_reach_upper_platform(self):
        w, b = arena((4180, 365), (4150, 422), cycle=0)
        b._start_sweep(w)
        self.assertFalse(b.zone.colliderect(w.player.rect))

    def test_jump_slash_locks_target_layer_and_can_be_dodged(self):
        for dodge in (False, True):
            with self.subTest(dodge=dodge):
                w, b = arena((3700, 365), (4300, 422), cycle=1)
                wait_for(w, lambda: b.phase == "jump_wind")
                zone = b.zone.copy()
                self.assertEqual(zone.bottom, 365)
                self.assertGreaterEqual(b.until - w.elapsed, 0.6)
                hp = w.player.hp
                CountBot(w, dodge=dodge, swap=False).run(lambda: b.phase == "jump_rec", 4)
                self.assertEqual(b.zone, zone)
                self.assertEqual(b.foot_y, 365)                  # 上層へ跳んで追う
                self.assertEqual(w.player.hp, hp - (0 if dodge else 1))

    def test_no_permanently_safe_spot(self):
        spots = {"A1": (3700, 365), "A2": (4180, 365), "channel": (3920, 550), "step": (3844, 486),
                 "left_edge": (3492, 422), "right_edge": (4428, 422)}
        for name, spot in spots.items():
            with self.subTest(spot=name):
                w, b = arena(spot, (4000 if spot[0] < 3900 else 3600, 422), cycle=0)
                hp = w.player.hp
                wait_for(w, lambda: w.player.hp < hp, 16)

    def test_boss_descends_and_climbs_while_chasing(self):
        w, b = arena((3920, 550), (4300, 422), cycle=0)
        wait_for(w, lambda: b.phase in ("sweep_wind", "jump_wind"), 6)
        self.assertGreaterEqual(b.foot_y, 486)               # 地下（段か底）へ降りた
        w, b = arena((3560, 422), (3920, 550), cycle=0)
        wait_for(w, lambda: b.phase == "sweep_wind", 6)
        self.assertEqual(b.foot_y, 422)                      # 地下から中層へ上がった

    def test_islands_and_marks_avoid_route_platforms(self):
        w, b = arena((3600, 422), (4300, 422))
        upper = [s for s in SURFACES if s[4]]
        for isl in ISLANDS:
            self.assertFalse(w.terrain.point_in_solid(isl.x, isl.y))
            self.assertFalse(any(s[1] - MARK_HALF < isl.x < s[2] + MARK_HALF and s[3] < isl.floor_y
                                 for s in upper), isl.id)
            floor = surface_of(isl.x, isl.floor_y, solid_only=True)
            self.assertEqual(floor[3], isl.floor_y)
            self.assertTrue(w.terrain.point_in_solid(isl.x, isl.floor_y + 2))
            for dx, fy in isl.debris:
                self.assertTrue(w.terrain.point_in_solid(dx, fy + 2))
            # 予告地点は伯爵が立てる広さ（交換で置ける）
            self.assertFalse(w.terrain.overlaps_solid(b.rect_at_foot(isl.x, isl.floor_y)))

    def test_swap_on_mark_hits_and_failure_retries_next_cycle(self):
        w, b = arena((3600, 422), (4300, 422), cycle=2)
        bot = CountBot(w, late=9.0)            # 予告地点に着いても交換しない
        wait_for(w, lambda: b.boulder is not None, 4)
        first = b.boulder
        bot.run(lambda: first.done, 5)
        self.assertTrue(first.landed)
        self.assertEqual(b.hp, 3)
        self.assertEqual(bot.swaps, 0)
        self.assertLess(w.player.hp, 5)        # 予告地点に居続けると主人公が大岩を受ける
        bot.late = 0.0
        attempts = b.attempts
        bot.run(lambda: b.hp < 3, 25)
        self.assertEqual(b.hp, 2)
        self.assertEqual(bot.swaps, 1)
        self.assertEqual(b.attempts, attempts + 1)
        self.assertEqual(b.phase, "hurt")
        self.assertFalse([a for a in w.combat.attacks if a.owner is b])

    def test_swap_off_mark_misses(self):
        w, b = arena((3700, 422), (4300, 422), cycle=2)
        wait_for(w, lambda: b.boulder is not None, 4)
        boulder = b.boulder
        self.assertGreater(abs(w.player.rect.centerx - boulder.x), MARK_HALF + 60)
        self.assertTrue(click_boss(w).ok)
        self.assertTrue(boulder.self_harm_armed)
        wait_for(w, lambda: boulder.done, 4)
        self.assertEqual(b.hp, 3)

    def test_unswapped_boss_ignores_its_boulder(self):
        w, b = arena((3600, 422), (4356, 422))
        b.next_action = w.elapsed + 30
        rock = FallingRock(b, b.x, 140, 422, 0.0, 0.3, big=True)
        w.combat.spawn(rock)
        wait_for(w, lambda: rock.done, 2)
        self.assertEqual(b.hp, 3)

    def test_cannot_swap_mid_flight(self):
        w, b = arena((3700, 365), (4300, 422), cycle=1)
        wait_for(w, lambda: b.flying, 3)
        result = click_boss(w)     # 飛行中は交換対象にならない（照準も付かない）
        self.assertTrue(result is None or result.reason == FAIL_INVALID)
        self.assertIsNone(w.hover_target)
        self.assertTrue(w.teleport.ready)

    def test_death_in_arena_restarts_from_cp2_with_fresh_count(self):
        w, b = arena((3492, 422), (3700, 422), cycle=1)
        w.player.hp = 1
        wait_for(w, lambda: w.state == DEAD, 16)
        self.assertEqual(w.latest_checkpoint.id, "CP2")
        replay = World(STAGE, with_graphics=False, from_checkpoint=w.latest_checkpoint)
        rb = replay.arena_boss
        self.assertEqual((rb.hp, rb.phase, rb.foot_center), (3, "ready", (4360, 422)))
        self.assertFalse(rb.islands_broken)
        self.assertFalse(replay.arena_locked)
        enter(replay)
        fight(replay)
        self.assertEqual(replay.arena_boss.death_cause, "attack")
