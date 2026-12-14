"""Behavioral regression tests for scoring-event detection."""

import pytest

from events.scoring_event import ScoringEventDetector


HOOP = {"box": [40, 40, 60, 60]}


def detection(y, *, hoop=HOOP, confidence=0.87):
    return {
        "ball": {"center": (50, y), "confidence": confidence},
        "hoop": hoop,
    }


def test_requires_descending_trajectory():
    detector = ScoringEventDetector()
    # Four observations required, with each of the last three moving down.
    assert detector.update(0, 0.0, detection(50)) is None
    assert detector.update(1, 0.1, detection(49)) is None
    assert detector.update(2, 0.2, detection(50)) is None
    assert detector.update(3, 0.3, detection(49)) is None
    assert detector.events == []


def test_emits_event_when_descending_ball_overlaps_hoop():
    detector = ScoringEventDetector()
    # Above the rim (hoop top is y=40), then through it into the net.
    for i, y in enumerate((30, 35, 45)):
        assert detector.update(i, float(i), detection(y)) is None
    event = detector.update(3, 3.0, detection(55))
    assert event is detector.events[0]
    assert (event.frame_index, event.timestamp_seconds) == (3, 3.0)
    assert event.confidence == 0.87
    assert event.ball_center == (50, 55)


def test_ball_must_overlap_hoop_region():
    detector = ScoringEventDetector()
    for i, y in enumerate((30, 35, 40, 45)):
        assert detector.update(i, float(i), detection(y, hoop={"box": [100, 100, 120, 120]})) is None
    assert detector.events == []


def test_absent_ball_or_hoop_does_not_emit_event():
    detector = ScoringEventDetector()
    assert detector.update(0, 0.0, {"ball": None, "hoop": HOOP}) is None
    assert detector.update(1, 1.0, {"ball": detection(35)["ball"], "hoop": None}) is None
    assert detector.update(2, 2.0, detection(40)) is None
    assert detector.update(3, 3.0, detection(45)) is None
    assert detector.events == []


def test_cooldown_boundary_allows_event_at_exact_limit():
    detector = ScoringEventDetector(cooldown_seconds=3.0)
    detector._last_event_ts = 0.0
    # Prime trajectory history, then test at exactly the cooldown boundary.
    for frame, y in enumerate((30, 35, 45)):
        detector.update(frame, float(frame), detection(y))
    result = detector.update(3, 3.0, detection(55))
    assert result is not None
    assert result.timestamp_seconds == 3.0
    assert len(detector.events) == 1


@pytest.mark.parametrize("bad_value", [0, -1, -5])
def test_non_positive_min_downward_frames_is_rejected(bad_value):
    """`min_downward_frames <= 0` would make `_is_moving_down` return True
    unconditionally (every ball/hoop overlap counted as a basket), so this
    must be rejected up front rather than left to produce that silently —
    the same reasoning `extract_frames` applies to `sample_every_n < 1`.
    """
    with pytest.raises(ValueError, match="min_downward_frames must be >= 1"):
        ScoringEventDetector(min_downward_frames=bad_value)


@pytest.mark.parametrize("bad_value", [30, 31, 100])
def test_min_downward_frames_at_or_above_the_history_window_is_rejected(bad_value):
    """At or above the rolling history's maxlen (30), `len(centers)` can never
    reach `min_downward_frames + 1`, so `_is_moving_down()` would always
    return False — a silent zero-baskets run regardless of real input."""
    with pytest.raises(ValueError, match="min_downward_frames must be < 30"):
        ScoringEventDetector(min_downward_frames=bad_value)


def test_cooldown_suppresses_prior_frames_until_exact_boundary():
    detector = ScoringEventDetector(cooldown_seconds=3.0)
    detector._last_event_ts = 0.0
    for frame, timestamp, y in ((0, 1.0, 30), (1, 2.0, 35), (2, 2.9, 45)):
        assert detector.update(frame, timestamp, detection(y)) is None
    assert detector.events == []

    event = detector.update(3, 3.0, detection(55))
    assert event is detector.events[0]
    assert event.timestamp_seconds == 3.0
    assert len(detector.events) == 1


# Issue 15: with side hoops in view, the most confident hoop is often not the
# one being played on (IMG_5314: game hoop 0.82, side hoops 0.84 and 0.89).

SIDE_HOOP = {"box": [400, 40, 420, 60], "confidence": 0.89}
GAME_HOOP = {"box": [40, 40, 60, 60], "confidence": 0.82}


def with_hoops(y, hoops):
    return {
        "ball": {"center": (50, y), "confidence": 0.86},
        "hoop": hoops[0] if hoops else None,
        "hoops": hoops,
    }


def test_basket_in_a_less_confident_hoop_still_counts():
    detector = ScoringEventDetector()
    hoops = [SIDE_HOOP, GAME_HOOP]  # most confident first, as the detector returns them
    events = [detector.update(i, i * 0.1, with_hoops(y, hoops))
              for i, y in enumerate((30, 35, 45, 55))]
    assert events[-1] is not None
    assert len(detector.events) == 1


def test_ball_outside_every_hoop_does_not_count():
    detector = ScoringEventDetector()
    far = {"box": [300, 300, 320, 320], "confidence": 0.9}
    for i, y in enumerate((35, 40, 45, 50)):
        assert detector.update(i, i * 0.1, with_hoops(y, [SIDE_HOOP, far])) is None


def test_empty_hoop_list_does_not_count():
    detector = ScoringEventDetector()
    for i, y in enumerate((35, 40, 45, 50)):
        assert detector.update(i, i * 0.1, with_hoops(y, [])) is None


def test_hoops_list_takes_precedence_over_single_hoop():
    # "hoop" alone would score here; "hoops" says the ball is in no hoop.
    detector = ScoringEventDetector()
    for i, y in enumerate((35, 40, 45, 50)):
        d = with_hoops(y, [SIDE_HOOP])
        d["hoop"] = GAME_HOOP
        assert detector.update(i, i * 0.1, d) is None


# A ball has to go *through* the rim, not just come down near it (IMG_5369).

def test_ball_that_never_drops_below_the_rim_does_not_count():
    # Off the backboard: comes down onto the rim and bounces away (30.8 s).
    detector = ScoringEventDetector()
    for i, y in enumerate((20, 25, 30, 35, 39, 41, 43, 45)):
        assert detector.update(i, i * 0.1, detection(y)) is None


def test_ball_already_below_the_rim_without_coming_from_above_does_not_count():
    # A rebound or pass falling through the net area from the side, never
    # seen above the rim, is not a made basket.
    detector = ScoringEventDetector()
    for i, y in enumerate((50, 52, 54, 56, 58)):
        assert detector.update(i, i * 0.1, detection(y)) is None


def test_ball_through_the_rim_but_outside_the_hoop_width_does_not_count():
    detector = ScoringEventDetector()
    path = [(50, 30), (50, 35), (70, 45), (70, 55)]  # drifts past the right edge (x2=60)
    for i, (x, y) in enumerate(path):
        d = detection(y)
        d["ball"]["center"] = (x, y)
        assert detector.update(i, i * 0.1, d) is None


def test_ball_rolling_on_the_rim_then_dropping_in_counts():
    # IMG_5334: the ball sits on the rim (center at the box's top edge, never
    # clearly above it), then drops through. Hoop box top is y=40, height 20.
    detector = ScoringEventDetector()
    path = (41, 42, 41, 42, 43, 50, 55)
    events = [detector.update(i, i * 0.1, detection(y)) for i, y in enumerate(path)]
    assert any(e is not None for e in events)


# Issue 15, balls: scoring follows each ball on its own instead of "the most
# confident ball", which stitches different objects into one path.

def balls_frame(*balls, hoop=GAME_HOOP):
    dets = [{"center": c, "confidence": conf} for c, conf in balls]
    dets.sort(key=lambda d: d["confidence"], reverse=True)
    return {"ball": dets[0] if dets else None, "balls": dets, "hoop": hoop, "hoops": [hoop]}


def test_more_confident_ball_on_the_floor_does_not_hide_the_shot():
    # IMG_5317: a ball lying on the floor outscores the shot dropping in.
    detector = ScoringEventDetector()
    floor = ((400, 300), 0.9)
    shot = [(50, 30), (50, 35), (50, 45), (50, 55)]
    events = [detector.update(i, i * 0.03, balls_frame(floor, (c, 0.5)))
              for i, c in enumerate(shot)]
    assert events[-1] is not None
    assert events[-1].ball_center == (50, 55)


def test_shot_hidden_in_the_net_for_a_few_frames_still_counts():
    detector = ScoringEventDetector()
    floor = ((400, 300), 0.9)
    frames = [[floor, ((50, 30), 0.5)], [floor, ((50, 35), 0.5)],
              [floor], [floor], [floor],  # shot hidden by the net
              [floor, ((50, 50), 0.5)], [floor, ((50, 55), 0.5)]]
    events = [detector.update(i, i * 0.03, balls_frame(*f)) for i, f in enumerate(frames)]
    assert any(e is not None for e in events)


def test_two_different_balls_are_not_joined_into_one_basket():
    # IMG_5320: a bit of rim mistaken for a ball sits above the rim, while the
    # real ball comes up from below the hoop and falls back down. Each piece
    # looks like half a basket; joined into one path they would look like one.
    detector = ScoringEventDetector()
    rim_bit = ((58, 34), 0.45)
    frames = [[rim_bit], [rim_bit], [rim_bit],
              [((50, 90), 0.8)], [((50, 80), 0.8)], [((50, 70), 0.8)],
              [((50, 60), 0.8)], [((50, 55), 0.8)], [((50, 58), 0.8)],
              [((50, 62), 0.8)], [((50, 66), 0.8)]]
    for i, f in enumerate(frames):
        assert detector.update(i, i * 0.03, balls_frame(*f)) is None
