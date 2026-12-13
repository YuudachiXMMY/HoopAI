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
# Each followed ball's rolling window size. `min_downward_frames`
# must stay below it — see the bound check in `ScoringEventDetector.__init__`.
_HISTORY_MAXLEN = 30

# How far down the hoop box the ball's center must get to count as through the
# rim. Hoop boxes cover the rim *and* the net, so the rim sits in the top part of
# the box; 0.4 puts the line just below the rim, inside the net.
_THROUGH_FRACTION = 0.4

# How far *into* the top of the hoop box the ball's center may be and still count
# as above the rim. A ball rolling around on the rim has its center right at the
# box's top edge, and the box itself shifts a few pixels as the net moves
# (IMG_5334: ball at y=188-196 rolling on a rim whose box top was 187-204).
_ABOVE_TOLERANCE = 0.15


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
    """Ball center is above the rim (top of the hoop box, give or take) and roughly over it."""
    cx, cy = ball_center
    x1, y1, x2, y2 = hoop_box
    half_w = (x2 - x1) * margin / 2
    return cy < y1 + (y2 - y1) * _ABOVE_TOLERANCE and abs(cx - (x1 + x2) / 2) < half_w


# A ball can move at most this many hoop widths per video frame and still be
# the same ball. Shots move about 0.1-0.4 (up to ~0.65 with the camera panning,
# IMG_5320); a jump between two different objects is far larger (IMG_5317:
# floor ball ~12 hoop widths away, IMG_5320: rim mistaken for ball ~1.8).
_MAX_STEP = 0.75
# A ball not seen for this many video frames is forgotten (0.5 s at 30 fps).
# Covers the few frames a ball is hidden inside the net (IMG_5317: 9 frames).
# Counted in video frames, not samples, so --sample does not change it.
_TRACK_LOST_FRAMES = 15


def _dist(a: Point, b: Point) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


class _Track:
    """One ball followed across frames: its recent (frame_index, center) positions."""

    def __init__(self) -> None:
        self.history: Deque[Tuple[int, Point]] = deque(maxlen=_HISTORY_MAXLEN)
        self.last_frame = 0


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
            # `centers` is drawn from a track's history, capped at _HISTORY_MAXLEN —
            # `len(centers) < min_downward_frames + 1` could then never be
            # False, so _is_moving_down() would always return False and the
            # pipeline would silently detect zero baskets regardless of input.
            raise ValueError(
                f"min_downward_frames must be < {_HISTORY_MAXLEN} (the rolling "
                f"history size), got {min_downward_frames}"
            )
        self.cooldown_seconds = cooldown_seconds
        self.min_downward_frames = min_downward_frames
        self._tracks: List[_Track] = []
        self._scale: Optional[float] = None
        self._last_event_ts: float = -999.0
        self.events: List[ScoringEvent] = []

    def _is_moving_down(self, track: "_Track") -> bool:
        centers = [c for _, c in track.history]
        if len(centers) < self.min_downward_frames + 1:
            return False
        recent = centers[-(self.min_downward_frames + 1):]
        downward = sum(1 for i in range(1, len(recent)) if recent[i][1] > recent[i-1][1])
        return downward >= self.min_downward_frames

    def _update_scale(self, hoops: List[dict], detection: dict) -> float:
        # Pixel distances mean different things at different zoom levels, so
        # "how far can a ball move" is measured in hoop widths.
        if hoops:
            widths = sorted(h["box"][2] - h["box"][0] for h in hoops)
            self._scale = float(widths[len(widths) // 2])
        if self._scale:
            return self._scale
        shape = detection.get("frame_shape")
        return shape[1] * 0.05 if shape else 50.0

    def _assign(self, balls: List[dict], frame_index: int, scale: float) -> List[Tuple["_Track", dict]]:
        """Attach each ball to the track it most plausibly continues, or start a new one."""
        self._tracks = [t for t in self._tracks
                        if frame_index - t.last_frame <= _TRACK_LOST_FRAMES]
        taken, updated = set(), []
        for ball in sorted(balls, key=lambda b: b["confidence"], reverse=True):
            best, best_d = None, None
            for t in self._tracks:
                if id(t) in taken:
                    continue
                reach = _MAX_STEP * scale * max(1, frame_index - t.last_frame)
                d = _dist(ball["center"], t.history[-1][1])
                if d <= reach and (best_d is None or d < best_d):
                    best, best_d = t, d
            if best is None:
                best = _Track()
                self._tracks.append(best)
            taken.add(id(best))
            best.history.append((frame_index, ball["center"]))
            best.last_frame = frame_index
            updated.append((best, ball))
        return updated

    def update(
        self,
        frame_index: int,
        timestamp: float,
        detection: dict,
    ) -> Optional[ScoringEvent]:
        # "balls"/"hoops" list everything in view; older callers pass only
        # the single most confident "ball"/"hoop".
        balls = detection.get("balls")
        if balls is None:
            balls = [detection["ball"]] if detection.get("ball") else []
        hoops = detection.get("hoops")
        if hoops is None:
            hoops = [detection["hoop"]] if detection.get("hoop") else []

        # Follow each ball from frame to frame. Judging a basket on "the most
        # confident ball" mixes different objects together: a ball lying on
        # the floor (IMG_5317) or a bit of rim briefly mistaken for a ball
        # (IMG_5320) gets stitched onto the real shot's path.
        updated = self._assign(balls, frame_index, self._update_scale(hoops, detection))

        if timestamp - self._last_event_ts < self.cooldown_seconds or not hoops:
            return None

        for track, ball in updated:
            # The ball must go *through* a hoop: now below its rim, seen above
            # that same rim earlier on the same track, and moving down. Only
            # being near the rim is not enough - shots off the backboard or rim
            # come down next to it without ever dropping in (IMG_5369 at 30.8 s).
            # Any hoop counts: the most confident one is often a side hoop.
            earlier = [c for _, c in list(track.history)[:-1]]
            went_through = any(
                _below_rim(ball["center"], h["box"])
                and any(_above_rim(c, h["box"]) for c in earlier)
                for h in hoops
            )
            if went_through and self._is_moving_down(track):
                event = ScoringEvent(
                    frame_index=frame_index,
                    timestamp_seconds=timestamp,
                    confidence=ball["confidence"],
                    ball_center=ball["center"],
                )
                self.events.append(event)
                self._last_event_ts = timestamp
                return event

        return None
