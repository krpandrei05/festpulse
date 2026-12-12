import json

import numpy as np
import pytest

from festpulse_ml.contracts import Cue, TrackAnalysis
from festpulse_ml.cues import compare_cues, from_cue_file, to_cue_file


def analysis(cues, track_id="t1"):
    return TrackAnalysis(track_id=track_id, duration_s=3.0, bpm=128.0, cues=cues,
                         energy=np.linspace(0, 1, 30, dtype=np.float32))


def test_cue_file_round_trips_through_json():
    a = analysis([Cue(1.0, "build_up", "build-up 1"), Cue(2.0, "drop", "drop 1")])

    doc = json.loads(json.dumps(to_cue_file(a, source="audio-energy-onsets@1")))
    back = from_cue_file(doc)

    assert doc["schema"] == 1 and doc["source"] == "audio-energy-onsets@1"
    assert doc["energy_step_s"] == 0.1 and len(doc["energy"]) == 30
    assert back.track_id == "t1" and back.cues == a.cues and back.bpm == 128.0
    assert np.allclose(back.energy, a.energy, atol=1e-3)


def test_matching_cues_within_tolerance_count_as_hits_with_their_error():
    rule = analysis([Cue(10.2, "drop"), Cue(40.0, "drop")])
    hand = analysis([Cue(10.0, "drop"), Cue(40.5, "drop")])

    gap = compare_cues(rule, hand, tol_s=1.0)["drop"]

    assert (gap.hits, gap.missed, gap.extra) == (2, 0, 0)
    assert gap.mean_abs_error_s == pytest.approx(0.35)


def test_a_cue_too_far_away_is_both_missed_and_extra():
    rule = analysis([Cue(12.0, "drop")])
    hand = analysis([Cue(10.0, "drop")])

    gap = compare_cues(rule, hand, tol_s=1.0)["drop"]

    assert (gap.hits, gap.missed, gap.extra) == (0, 1, 1)
    assert gap.mean_abs_error_s is None


def test_each_hand_cue_matches_at_most_one_rule_cue_and_types_are_separate():
    rule = analysis([Cue(9.8, "drop"), Cue(10.3, "drop"), Cue(10.0, "build_up")])
    hand = analysis([Cue(10.0, "drop"), Cue(5.0, "call", "jump")])

    gaps = compare_cues(rule, hand, tol_s=1.0)

    assert (gaps["drop"].hits, gaps["drop"].missed, gaps["drop"].extra) == (1, 0, 1)
    assert gaps["drop"].mean_abs_error_s == pytest.approx(0.2)
    assert (gaps["build_up"].hits, gaps["build_up"].extra) == (0, 1)
    assert (gaps["call"].hits, gaps["call"].missed) == (0, 1)
