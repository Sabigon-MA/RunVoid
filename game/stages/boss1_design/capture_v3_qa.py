"""Render the Stage 1 boss and escape comparisons via the Windows SDL driver."""
from pathlib import Path
import sys

import pygame

HERE = Path(__file__).resolve().parent
GAME = HERE.parents[1]
sys.path[:0] = [str(GAME), str(GAME / "tests")]

from systems.world import World
from test_boss1_v3 import STAGE, enter, evacuate, fight, wait_for


def setup():
    w = World(STAGE, from_checkpoint=STAGE.checkpoints[-1])
    enter(w)
    w.arena_boss.next_action = w.elapsed + 30
    return w


def capture(surface, world):
    pygame.event.pump()
    world.draw(surface)
    pygame.display.flip()
    return pygame.transform.scale(surface, (480, 270))


def main():
    pygame.init()
    surface = pygame.display.set_mode(STAGE.resolution, pygame.SCALED)
    pygame.display.set_caption("RunVoid Stage 1 QA")
    print("SDL video driver:", pygame.display.get_driver())
    frames = pygame.Surface((1440, 540))
    try:
        for i, (player, boss) in enumerate((
            ((3535, 422), (4360, 422)),
            ((3730, 365), (4180, 365)),
            ((3930, 550), (3780, 365)),
        )):
            w = setup()
            w.player.place_foot(*player)
            w.arena_boss.place_foot(*boss)
            w.arena_boss.next_action = w.elapsed      # 伯爵が最初の行動（追跡）を始めた直後
            start = w.elapsed
            wait_for(w, lambda: w.elapsed - start > 0.5)
            frames.blit(capture(surface, w), (i * 480, 0))
        for i, (route, height) in enumerate((("mid", 422), ("upper", 222), ("lower", 742))):
            w = setup()
            w.arena_boss.next_action = w.elapsed
            fight(w)
            shots = []

            def snapshot(world):
                rect = world.player.rect
                if not shots and rect.left > 4800 and abs(rect.bottom - height) < 1:
                    shots.append(capture(surface, world))

            duration, gap, _ = evacuate(w, route, on_frame=snapshot)
            print(f"{route}: {w.state}, {duration:.2f} s, min gap {gap:.1f} px")
            frames.blit(shots[0], (i * 480, 270))
        pygame.image.save(frames, HERE / "boss1_v3_qa.png")
    finally:
        pygame.quit()


if __name__ == "__main__":
    main()
