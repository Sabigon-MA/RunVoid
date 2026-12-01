"""Stage 1 masonry assembled from the approved entrance foreground."""
import random

import pygame

from stages.entrance_art import LEFT_EDGE, RIGHT_EDGE, _piece


def _cut(name, left, width, height=None):
    source = _piece(name)
    return source.subsurface((left, 0, width, height or source.get_height()))


def _strip(size, pieces, rng):
    """Fit whole architectural bays and blend a few pixels at their joints."""
    width, height = size
    art = pygame.Surface(size, pygame.SRCALPHA)
    count = max(1, (width + 130) // 260)
    bays = rng.sample(pieces, count)
    for i, bay in enumerate(bays):
        left = width * i // count
        right = width * (i + 1) // count
        overlap = 8 if i else 0
        tile = pygame.transform.smoothscale(bay, (right - left + overlap, height))
        for x in range(overlap):
            tile.fill((255, 255, 255, 255 * (x + 1) // (overlap + 1)),
                      (x, 0, 1, height), special_flags=pygame.BLEND_RGBA_MULT)
        art.blit(tile, (left - overlap, 0))
    return art


def surface(rect, spec, left_edge, right_edge):
    rng = random.Random(spec.id)
    width, height = map(int, rect.size)
    if width <= 120 and height >= 150:
        return pygame.transform.smoothscale(_piece("S01"), (width, height + 24))
    if height == 102:
        pieces = (_piece("G02s"),)
    elif width <= 120:
        pieces = (_cut("G02", 30, 110), _cut("G01", 86, 116))
    else:
        pieces = (_cut("G01", 0, 214), _cut("G01", 212, 244),
                  _cut("G02", 0, 230), _cut("G02", 72, 238))
    art = _strip((width, height + 24), pieces, rng)
    # Fast-moving players can read both lips of a gap from the vertical stone bevel.
    for x, exposed in ((0, left_edge), (width - 2, right_edge)):
        if exposed:
            pygame.draw.line(art, (105, 67, 54), (x, 25), (x, min(height + 23, 54)), 1)
    return art


def bridge(rect, name):
    width = int(rect.width)
    # Keep the original collision-height coping and scale the hanging detail only in x.
    bays = ((0, 121), (122, 148), (271, 154), (426, 172), (550, 150))
    left, span = random.Random(name).choice(bays)
    if width <= 140:
        art = _piece("R1")
        if left % 2:
            art = pygame.transform.flip(art, True, False)
    elif width <= 195:
        art = _cut("U1", left, span)
    else:
        left = min(left, 430)
        art = _cut("U1", left, 270)
    return pygame.transform.smoothscale(art, (width, art.get_height()))


def underground(rect, name):
    width, height = map(int, rect.size)
    if height >= 260 and width <= 48:
        wall = pygame.transform.smoothscale(_piece("DW0"), (width, height + 24))
        wall.fill((174, 176, 193, 255), special_flags=pygame.BLEND_RGBA_MULT)
        return wall
    rng = random.Random(name)
    pieces = (_cut("D1", 0, 188), _cut("D1", 188, 161), _cut("D1", 342, 210))
    art = pygame.Surface((width, height + 24), pygame.SRCALPHA)
    # Preserve the unscaled landing cap even on tall stone steps.
    face = _strip((width, max(1, height - 9)),
                  tuple(piece.subsurface((0, 33, piece.get_width(), 129)) for piece in pieces), rng)
    art.blit(face, (0, 33))
    cap = _strip((width, 9), tuple(piece.subsurface((0, 24, piece.get_width(), 9))
                                  for piece in pieces), rng)
    art.blit(cap, (0, 24))
    return art


def cave_face(size, name):
    pieces = (_cut("cave", 490, 370, 195), _cut("cave", 744, 300, 195),
              _cut("cave", 0, 420, 195))
    return _strip(size, pieces, random.Random(name))


def outside_entrance(base, art, world_x, *, left=False):
    """Keep the center of the approved composition pixel-identical."""
    width, height = base.get_size()
    world_x = int(world_x)
    edge = LEFT_EDGE if left else RIGHT_EDGE
    fade = 40
    start, end = (0, edge - world_x) if left else (edge - world_x, width)
    start, end = max(0, start), min(width, end)
    if start >= end:
        return base
    patch = art.subsurface((start, 0, end - start, height)).copy()
    for x in range(start, end):
        distance = abs(world_x + x - edge)
        opacity = min(255, distance * 255 // fade)
        if opacity == 255:
            base.fill((0, 0, 0, 0), (x, 0, 1, height))
        else:
            patch.fill((255, 255, 255, opacity), (x - start, 0, 1, height),
                       special_flags=pygame.BLEND_RGBA_MULT)
    base.blit(patch, (start, 0))
    return base
