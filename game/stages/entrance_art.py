"""Baked foreground pieces cut and retouched from the approved entrance concept.

Each piece contains only its own stone, fabric or cave face. The terrain renderer
places it on the existing world rect and supplies every background and actor.
"""
from functools import cache
from pathlib import Path

import pygame


ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "terrain" / "stage1_entrance"
LEFT_FADE, LEFT_EDGE = 276, 316
RIGHT_EDGE, RIGHT_FADE = 1276, 1320

SOLIDS = {"G01": LEFT_FADE, "S01": 0, "G02": 0, "B01": 0, "G02s": 0, "DW0": 0, "D1": 0}
BRIDGES = {"R1", "U1"}


@cache
def _piece(name):
    return pygame.image.load(ASSET_DIR / f"{name}.png")


def _feather(art, world_x):
    """Blend into the adjacent scenery over the same narrow world margins."""
    mask = pygame.Surface(art.get_size(), pygame.SRCALPHA)
    for x in range(art.get_width()):
        position = world_x + x
        opacity = min(255, max(0, (position - LEFT_FADE) * 255 // (LEFT_EDGE - LEFT_FADE)),
                      max(0, (RIGHT_FADE - position) * 255 // (RIGHT_FADE - RIGHT_EDGE)))
        pygame.draw.line(mask, (255, 255, 255, opacity), (x, 0), (x, art.get_height() - 1))
    art.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return art


def replace(base, name, world_x, offset=0):
    world_x = int(world_x)
    base.fill((0, 0, 0, 0), (LEFT_EDGE - world_x, 0, RIGHT_EDGE - LEFT_EDGE, base.get_height()))
    art = _feather(_piece(name).copy(), world_x + offset)
    base.blit(art, (offset, 0))
    return base


def cave(view_h):
    art = _feather(_piece("cave").copy(), LEFT_FADE)
    return art.get_rect(topleft=(LEFT_FADE, view_h)), art
