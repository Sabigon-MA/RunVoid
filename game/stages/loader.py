"""ステージJSONの読み込みと検証。"""
from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

import pygame

import config
from stages.background import BackgroundConfig, BackgroundConfigError, parse_background

STAGE_DIR = Path(__file__).resolve().parent


class StageFormatError(ValueError):
    pass


PLATFORM_STYLES = ("ground", "sealed_gate", "underground")


@dataclass(frozen=True)
class RectDef:
    id: str
    x: float
    y: float
    w: float
    h: float
    # 見た目の種類（描画専用。当たり判定には関与しない）。
    # "ground": 通常の地面 / "sealed_gate": 崩落した城門＋異星の侵食（通行不能の障害物）
    # "underground": 地下水路・地下遺構の床と壁（v3.0）
    style: str = "ground"

    def to_rect(self) -> pygame.FRect:
        return pygame.FRect(self.x, self.y, self.w, self.h)


@dataclass(frozen=True)
class EnemyDef:
    id: str
    type: str
    x: float
    foot_y: float


@dataclass(frozen=True)
class WallDef:
    start_x: float
    speed: float
    thickness: float


@dataclass(frozen=True)
class CheckpointDef:
    """再挑戦の開始地点（v2.5）。

    そのプレイ（タイトルから始めた一連の挑戦）で x を越えてから一度死ぬと有効になり、以後のリトライは
    ここから始まる。出現位置 (x, y)、追跡壁は x − wall_gap から。敵・タイマー・テレポートは最初の状態に戻す。
    """
    id: str
    x: float
    y: float
    wall_gap: float


@dataclass(frozen=True)
class StageData:
    stage_id: int
    name: str
    resolution: tuple[int, int]
    tile_size: int
    theme: str
    spawn: tuple[float, float]
    wall: WallDef
    platforms: tuple[RectDef, ...]
    one_way_platforms: tuple[RectDef, ...]
    enemies: tuple[EnemyDef, ...]
    goal_x: float
    world_width: float
    kill_y: float
    # 画像パララックス背景の設定。None は従来の手続き背景（既存ステージ・テスト用データとの互換）
    background: BackgroundConfig | None = None
    # 再挑戦の開始地点。None はチェックポイントなし（従来どおり毎回最初から）
    checkpoint: CheckpointDef | None = None
    # v3.0: カメラが縦に動ける範囲 (top, bottom)（ワールド座標）。None は縦スクロールなし（y=0 に固定）
    camera_bounds: tuple[float, float] | None = None
    extra_checkpoints: tuple[CheckpointDef, ...] = ()
    run_goal_x: float | None = None

    @property
    def checkpoints(self) -> tuple[CheckpointDef, ...]:
        first = (self.checkpoint,) if self.checkpoint else ()
        return first + self.extra_checkpoints

    @property
    def vertical(self) -> bool:
        return self.camera_bounds is not None

    def start(self, from_checkpoint: bool | CheckpointDef = False) -> tuple[tuple[float, float], WallDef]:
        """開始時の (出現位置, 追跡壁)。from_checkpoint でもチェックポイントが無ければ通常の開始。"""
        cp = self.checkpoint if isinstance(from_checkpoint, bool) else from_checkpoint
        if not from_checkpoint or cp is None:
            return self.spawn, self.wall
        return (cp.x, cp.y), replace(self.wall, start_x=cp.x - cp.wall_gap)


def _parse_checkpoint(raw, world_width: float, goal_x: float) -> CheckpointDef:
    w = "checkpoint"
    if not isinstance(raw, dict):
        raise StageFormatError(f"{w}: expected an object")
    cp = CheckpointDef(str(raw.get("id", "CP")), float(_require(raw, "x", w)), float(_require(raw, "y", w)),
                       float(_require(raw, "wall_gap", w)))
    if not 0 <= cp.x < min(world_width, goal_x):
        raise StageFormatError(f"{w}: x はステージ内かつゴールより手前にしてください（{cp.x}）")
    if cp.wall_gap <= 0:
        raise StageFormatError(f"{w}: wall_gap は正の値にしてください（{cp.wall_gap}）")
    return cp


def _parse_camera_bounds(raw, view_h: int, kill_y: float) -> tuple[float, float] | None:
    if raw is None:
        return None
    w = "camera_bounds"
    top, bottom = float(_require(raw, "top", w)), float(_require(raw, "bottom", w))
    if bottom - top < view_h:
        raise StageFormatError(f"{w}: bottom − top は画面の高さ {view_h} 以上にしてください（{top}〜{bottom}）")
    if top > 0 or bottom < view_h:
        raise StageFormatError(f"{w}: 従来の表示範囲 0〜{view_h} を含めてください（{top}〜{bottom}）")
    if kill_y < bottom:
        raise StageFormatError(f"{w}: kill_y（{kill_y}）は bottom（{bottom}）以上にしてください")
    return top, bottom


def _require(data: dict, key: str, where: str):
    if key not in data:
        raise StageFormatError(f"{where}: '{key}' がありません")
    return data[key]


def _rect_list(items, where: str) -> tuple[RectDef, ...]:
    out = []
    for i, item in enumerate(items):
        w = f"{where}[{i}]"
        r = RectDef(str(item.get("id", f"{where}{i}")),
                    float(_require(item, "x", w)), float(_require(item, "y", w)),
                    float(_require(item, "w", w)), float(_require(item, "h", w)),
                    str(item.get("style", "ground")))
        if r.w <= 0 or r.h <= 0:
            raise StageFormatError(f"{w}: 幅と高さは正の値にしてください")
        if r.style not in PLATFORM_STYLES:
            raise StageFormatError(f"{w}: style は {PLATFORM_STYLES} のいずれかにしてください（{r.style!r}）")
        out.append(r)
    return tuple(out)


def parse_stage(data: dict) -> StageData:
    spawn = _require(data, "spawn", "stage")
    wall_raw = dict(config.WALL_DEFAULTS)
    wall_raw.update(data.get("wall", {}))
    platforms = _rect_list(_require(data, "platforms", "stage"), "platforms")
    one_ways = _rect_list(data.get("one_way_platforms", []), "one_way_platforms")
    enemies = tuple(
        EnemyDef(str(e.get("id", f"E{i}")), str(_require(e, "type", f"enemies[{i}]")),
                 float(_require(e, "x", f"enemies[{i}]")),
                 float(_require(e, "foot_y", f"enemies[{i}]")))
        for i, e in enumerate(data.get("enemies", []))
    )
    resolution = tuple(data.get("resolution", [config.SCREEN_WIDTH, config.SCREEN_HEIGHT]))
    if resolution != (960, 540):
        raise StageFormatError("resolution: v2.2 requires 960x540")
    goal_x = float(_require(data, "goal_x", "stage"))
    terrain_right = max((p.x + p.w for p in platforms), default=goal_x)
    world_width = float(data.get("world_width", max(goal_x, terrain_right)))
    kill_y = float(data.get("kill_y", resolution[1] + config.FALL_DEATH_MARGIN))
    try:
        background = parse_background(data.get("background"))
    except BackgroundConfigError as exc:
        raise StageFormatError(str(exc)) from exc
    raw_checkpoints = data.get("checkpoints", [])
    if not isinstance(raw_checkpoints, list):
        raise StageFormatError("checkpoints must be an array")
    checkpoints = tuple(_parse_checkpoint(item, world_width, goal_x)
                        for item in raw_checkpoints)
    legacy = data.get("checkpoint")
    checkpoint = _parse_checkpoint(legacy, world_width, goal_x) if legacy is not None else None
    if checkpoint is None and checkpoints:
        checkpoint, *rest = checkpoints
        checkpoints = tuple(rest)
    ordered = ((checkpoint,) if checkpoint else ()) + checkpoints
    if any(a.x >= b.x for a, b in zip(ordered, ordered[1:])):
        raise StageFormatError("checkpoints must have increasing x coordinates")
    run_goal_x = data.get("run_goal_x")
    if run_goal_x is not None:
        run_goal_x = float(run_goal_x)
        if not 0 < run_goal_x < goal_x:
            raise StageFormatError("run_goal_x must be before goal_x")
    return StageData(
        stage_id=int(data.get("stage_id", 0)),
        name=str(data.get("name", "")),
        resolution=(int(resolution[0]), int(resolution[1])),
        tile_size=int(data.get("tile_size", config.TILE_SIZE)),
        theme=str(data.get("theme", "twilight_ruins")),
        spawn=(float(_require(spawn, "x", "spawn")), float(_require(spawn, "y", "spawn"))),
        wall=WallDef(float(wall_raw["start_x"]), float(wall_raw["speed"]),
                     float(wall_raw["thickness"])),
        platforms=platforms,
        one_way_platforms=one_ways,
        enemies=enemies,
        goal_x=goal_x,
        world_width=world_width,
        kill_y=kill_y,
        background=background,
        checkpoint=checkpoint,
        extra_checkpoints=checkpoints,
        run_goal_x=run_goal_x,
        camera_bounds=_parse_camera_bounds(data.get("camera_bounds"), int(resolution[1]), kill_y),
    )


def load_stage(name_or_path: str | Path = config.DEFAULT_STAGE) -> StageData:
    path = Path(name_or_path)
    if not path.is_absolute() and not path.exists():
        path = STAGE_DIR / path
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return parse_stage(data)
