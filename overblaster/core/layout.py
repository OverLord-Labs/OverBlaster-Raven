"""Hit boxes of the on-screen buttons, in logical px (port of web src/core/layout.ts)."""

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float


LAUNCH = Box(190, 488, 260, 68)
SKIPS = Box(452, 6, 176, 30)


@dataclass(frozen=True)
class OverButton:
    box: Box
    label: str
    act: str  # "retryLevel" | "startOver" | "title"


def over_buttons(won: bool) -> List[OverButton]:
    """The buttons on the game-over screen: after a loss, retry the level, start over, or go to the title; after a win, play again or go to the title."""
    if won:
        return [OverButton(Box(190, 360, 260, 64), "PLAY AGAIN", "startOver"), OverButton(Box(190, 440, 260, 64), "TITLE", "title")]
    return [OverButton(Box(190, 300, 260, 64), "RETRY LEVEL", "retryLevel"), OverButton(Box(190, 376, 260, 64), "START OVER", "startOver"),
            OverButton(Box(190, 452, 260, 64), "TITLE", "title")]


def in_box(b: Box, x: float, y: float) -> bool:
    return b.x <= x <= b.x + b.w and b.y <= y <= b.y + b.h
