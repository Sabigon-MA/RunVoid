"""伯爵戦の確認画像（実機の SDL ドライバーで描画）。

python -B stages/boss1_design/capture_count.py
    count/arena_*.png   … 各攻撃の予告・攻撃・浮島粉砕・直撃の1枚絵（960x540、HUD つき）
    count/seq_*.png     … 攻撃ごとの連続画像（0.1〜0.2秒刻み、縮小して横に並べる）
    count/sprites_x3.png … 本体のコマ一覧（3倍）
"""
from pathlib import Path
import sys

import pygame

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
sys.path[:0] = [str(GAME), str(GAME / "tests")]

from systems.input import InputState  # noqa: E402
from systems.world import World  # noqa: E402
from test_boss1_v3 import STAGE, enter, step, wait_for  # noqa: E402
from ui.hud import HUD  # noqa: E402

OUT = HERE / "count"


def setup(player=None, boss=None, hp=3):
    w = World(STAGE, from_checkpoint=STAGE.checkpoints[-1])
    enter(w)
    b = w.arena_boss
    b.hp = hp
    if player:
        w.player.place_foot(*player)
        w.player.cancel_motion()
    if boss:
        b.place_foot(*boss)
    b.next_action = w.elapsed
    return w


def render(surface, hud, world):
    pygame.event.pump()
    world.draw(surface)
    hud.draw(surface, world)
    pygame.display.flip()
    return surface.copy()


def run_until(w, cond, seconds=15):
    inp = InputState()
    for _ in range(round(seconds * 60)):
        if cond():
            return
        step(w, inp)
    raise AssertionError(("timeout", w.arena_boss.phase))


def sequence(surface, hud, w, start_cond, n, dt_frames, name, crop=None):
    run_until(w, start_cond)
    shots = []
    inp = InputState()
    for i in range(n):
        shots.append(render(surface, hud, w))
        for _ in range(dt_frames):
            step(w, inp)
    crop = crop or pygame.Rect(0, 0, 960, 540)
    scale = 0.5
    cw, ch = int(crop.w * scale), int(crop.h * scale)
    sheet = pygame.Surface((cw * n, ch))
    for i, s in enumerate(shots):
        sheet.blit(pygame.transform.scale(s.subsurface(crop), (cw, ch)), (i * cw, 0))
        pygame.draw.line(sheet, (0, 0, 0), (i * cw, 0), (i * cw, ch), 2)
    pygame.image.save(sheet, str(OUT / f"seq_{name}.png"))
    return shots


def main():
    OUT.mkdir(exist_ok=True)
    pygame.init()
    surface = pygame.display.set_mode(STAGE.resolution, pygame.SCALED)
    pygame.display.set_caption("RunVoid 伯爵 QA")
    print("SDL video driver:", pygame.display.get_driver())
    hud = HUD()

    # 薙ぎ払い（構え→振り抜き→硬直）
    w = setup(player=(4100, 422), boss=(4330, 422))
    w.arena_boss.cycle_index = 0
    shots = sequence(surface, hud, w, lambda: w.arena_boss.phase == "sweep_wind", 6, 9, "sweep")
    pygame.image.save(shots[2], str(OUT / "arena_sweep_warning.png"))
    pygame.image.save(shots[5], str(OUT / "arena_sweep_hit.png"))

    # 跳躍斬り（上層の主人公へ）
    w = setup(player=(3700, 365), boss=(4300, 422))
    w.arena_boss.cycle_index = 1
    shots = sequence(surface, hud, w, lambda: w.arena_boss.phase == "jump_wind", 8, 10, "jump")
    pygame.image.save(shots[2], str(OUT / "arena_jump_warning.png"))
    pygame.image.save(shots[5], str(OUT / "arena_jump_air.png"))

    # 浮島粉砕 → 大岩の予告 → 予告地点で交換 → 直撃
    w = setup(player=(4200, 422), boss=(3700, 422))
    w.arena_boss.cycle_index = 2
    b = w.arena_boss
    shots = sequence(surface, hud, w, lambda: b.phase == "smash_wind", 6, 10, "smash")
    pygame.image.save(shots[1], str(OUT / "arena_smash_windup.png"))
    run_until(w, lambda: b.boulder is not None)
    mark = b.boulder.x
    pygame.image.save(render(surface, hud, w), str(OUT / "arena_boulder_warning.png"))
    w.player.place_foot(mark, b.boulder.floor_y)
    w.player.cancel_motion()
    run_until(w, lambda: w.teleport.ready and b.boulder.impact_in < 0.9)
    pygame.image.save(render(surface, hud, w), str(OUT / "arena_stand_on_mark.png"))
    inp = InputState()
    from tests import stage1_bot
    stage1_bot.click(w, inp, b)
    step(w, inp)
    hp = b.hp
    frames = []
    for _ in range(60):
        frames.append(render(surface, hud, w))
        step(w, InputState())
        if b.hp < hp and len(frames) > 2:
            frames.append(render(surface, hud, w))
            break
    pygame.image.save(frames[-1], str(OUT / "arena_boulder_hit.png"))
    picks = frames[:: max(1, len(frames) // 5)][:5] + [frames[-1]]
    sheet = pygame.Surface((480 * len(picks), 270))
    for i, s in enumerate(picks):
        sheet.blit(pygame.transform.scale(s, (480, 270)), (i * 480, 0))
    pygame.image.save(sheet, str(OUT / "seq_teleport_boulder.png"))
    print("boulder hit:", hp, "->", b.hp)

    # 本体のコマ一覧
    import json
    meta = json.loads((GAME / "assets/sprites/boss_count/count_sprites.json").read_text(encoding="utf-8"))
    body = pygame.image.load(str(GAME / "assets/sprites/boss_count/count_body.png"))
    names = list(meta["body"]["frames"])
    cols = 7
    cell = (170, 170)
    sheet = pygame.Surface((cols * cell[0] * 3, ((len(names) + cols - 1) // cols) * cell[1] * 3))
    sheet.fill((88, 76, 80))
    font = pygame.font.SysFont("consolas", 20)
    for i, n in enumerate(names):
        x, y, fw, fh = meta["body"]["frames"][n]
        sub = body.subsurface((x + 35, y + 10, cell[0], cell[1]))
        px, py = (i % cols) * cell[0] * 3, (i // cols) * cell[1] * 3
        sheet.blit(pygame.transform.scale_by(sub, 3), (px, py))
        sheet.blit(font.render(n, True, (240, 240, 240)), (px + 6, py + 6))
    pygame.image.save(sheet, str(OUT / "sprites_x3.png"))
    pygame.quit()


if __name__ == "__main__":
    main()
