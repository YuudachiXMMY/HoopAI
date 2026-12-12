"""Behavioral regression tests for scoring-event detection."""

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
    for i, y in enumerate((30, 35, 40)):
        assert detector.update(i, float(i), detection(y)) is None
    event = detector.update(3, 3.0, detection(45))
    assert event is detector.events[0]
    assert (event.frame_index, event.timestamp_seconds) == (3, 3.0)
    assert event.confidence == 0.87
    assert event.ball_center == (50, 45)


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
    for frame, y in enumerate((30, 35, 40)):
        detector.update(frame, float(frame), detection(y))
    result = detector.update(3, 3.0, detection(45))
    assert result is not None
    assert result.timestamp_seconds == 3.0
    assert len(detector.events) == 1


def test_cooldown_suppresses_prior_frames_until_exact_boundary():
    detector = ScoringEventDetector(cooldown_seconds=3.0)
    detector._last_event_ts = 0.0
    for frame, timestamp, y in ((0, 1.0, 30), (1, 2.0, 35), (2, 2.9, 40)):
        assert detector.update(frame, timestamp, detection(y)) is None
    assert detector.events == []

    event = detector.update(3, 3.0, detection(45))
    assert event is detector.events[0]
    assert event.timestamp_seconds == 3.0
    assert len(detector.events) == 1
