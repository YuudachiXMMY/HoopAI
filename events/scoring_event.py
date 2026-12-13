"""
events/scoring_event.py
Detects made baskets by checking that the ball passes down through a detected hoop:
seen above the rim, then below it inside the hoop. Works on any camera angle since
it uses the actual hoop location.
"""

from collections import deque
from dataclasses import dataclass
from typing import Deque, List, Optional, Tuple

# (cx, cy) in pixels, as produced by BasketDetector.detect
Point = Tuple[int, int]
# One _history entry: (frame_index, timestamp_seconds, ball_center, confidence).
# ball_center is None on frames where no ball was detected.
HistoryEntry = Tuple[int, float, Optional[Point], float]

# `ScoringEventDetector._history`'s rolling window size. `min_downward_frames`
# must stay below it — see the bound check in `ScoringEventDetector.__init__`.
_HISTORY_MAXLEN = 30

# How far down the hoop box the ball's center must get to count as through the
# rim. Hoop boxes cover the rim *and* the net, so the rim sits in the top part of
# the box; 0.4 puts the line just below the rim, inside the net.
_THROUGH_FRACTION = 0.4


@dataclass
class ScoringEvent:
    frame_index: int
    timestamp_seconds: float
    confidence: float
    ball_center: Point


def _below_rim(ball_center: Point, hoop_box: List[int]) -> bool:
    """Ball center is inside the hoop's own width and past the rim, into the net."""
    cx, cy = ball_center
    x1, y1, x2, y2 = hoop_box
    return x1 <= cx <= x2 and cy > y1 + (y2 - y1) * _THROUGH_FRACTION


def _above_rim(ball_center: Point, hoop_box: List[int], margin: float = 1.4) -> bool:
    """Ball center is above the top of the hoop box and roughly over it."""
    cx, cy = ball_center
    x1, y1, x2, _ = hoop_box
    half_w = (x2 - x1) * margin / 2
    return cy < y1 and abs(cx - (x1 + x2) / 2) < half_w


class ScoringEventDetector:
    def __init__(
        self,
        cooldown_seconds: float = 3.0,
        min_downward_frames: int = 3,
    ):
        if min_downward_frames < 1:
            # At 0, `len(centers) < min_downward_frames + 1` and
            # `downward >= min_downward_frames` are both trivially satisfied by
            # a single ball frame, so _is_moving_down() returns True
            # unconditionally — every ball/hoop overlap would count as a
            # basket. Negative values make the first guard impossible to
            # trigger at all. Checked up front rather than left to produce
            # that silently, mirroring extract_frames' sample_every_n < 1 check.
            raise ValueError(f"min_downward_frames must be >= 1, got {min_downward_frames}")
        if min_downward_frames >= _HISTORY_MAXLEN:
            # `centers` is drawn from `_history`, capped at _HISTORY_MAXLEN —
            # `len(centers) < min_downward_frames + 1` could then never be
            # False, so _is_moving_down() would always return False and the
            # pipeline would silently detect zero baskets regardless of input.
            raise ValueError(
                f"min_downward_frames must be < {_HISTORY_MAXLEN} (the rolling "
                f"history size), got {min_downward_frames}"
            )
        self.cooldown_seconds = cooldown_seconds
        self.min_downward_frames = min_downward_frames
        self._history: Deque[HistoryEntry] = deque(maxlen=_HISTORY_MAXLEN)
        self._last_event_ts: float = -999.0
        self.events: List[ScoringEvent] = []

    def _is_moving_down(self) -> bool:
        centers = [e[2] for e in self._history if e[2] is not None]
        if len(centers) < self.min_downward_frames + 1:
            return False
        recent = centers[-(self.min_downward_frames + 1):]
        downward = sum(1 for i in range(1, len(recent)) if recent[i][1] > recent[i-1][1])
        return downward >= self.min_downward_frames

    def update(
        self,
        frame_index: int,
        timestamp: float,
        detection: dict,
    ) -> Optional[ScoringEvent]:
        ball = detection.get("ball")
        # "hoops" lists every hoop in view; older callers pass only "hoop".
        hoops = detection.get("hoops")
        if hoops is None:
            hoops = [detection["hoop"]] if detection.get("hoop") else []
        center = ball["center"] if ball else None
        conf = ball["confidence"] if ball else 0.0

        self._history.append((frame_index, timestamp, center, conf))

        if timestamp - self._last_event_ts < self.cooldown_seconds:
            return None

        # Need both ball and hoop visible
        if ball is None or not hoops:
            return None

        # The ball must go *through* a hoop: now below its rim, and seen above
        # that same rim earlier in the history, while moving down. Only being
        # near the rim is not enough - shots off the backboard or rim come
        # down next to it without ever dropping in (IMG_5369 at 30.8 s).
        # Any hoop counts: the most confident one is often a side hoop.
        earlier = [e[2] for e in list(self._history)[:-1] if e[2] is not None]
        went_through = any(
            _below_rim(ball["center"], h["box"])
            and any(_above_rim(c, h["box"]) for c in earlier)
            for h in hoops
        )
        if went_through and self._is_moving_down():
            event = ScoringEvent(
                frame_index=frame_index,
                timestamp_seconds=timestamp,
                confidence=conf,
                ball_center=center,
            )
            self.events.append(event)
            self._last_event_ts = timestamp
            return event

        return None
