import numpy as np
import pytest

from festpulse_ml.rules.audio_energy_onsets import AudioEnergyOnsets

SR = 22050
BPM = 128.0


def kick(n: int) -> np.ndarray:
    t = np.arange(n) / SR
    return np.sin(2 * np.pi * (50 + 80 * np.exp(-t * 30)) * t) * np.exp(-t * 12)


def beats(duration_s: float, amp: float, bpm: float = BPM) -> np.ndarray:
    out = np.zeros(int(duration_s * SR))
    k = kick(int(0.25 * SR))
    for start in np.arange(0, duration_s, 60.0 / bpm):
        i = int(start * SR)
        out[i:i + len(k)] += amp * k[:len(out) - i]
    return out


def pad(duration_s: float, amp: float) -> np.ndarray:
    t = np.arange(int(duration_s * SR)) / SR
    return amp * (np.sin(2 * np.pi * 220 * t) + 0.5 * np.sin(2 * np.pi * 330 * t))


def riser(duration_s: float, amp: float, seed: int = 0) -> np.ndarray:
    n = int(duration_s * SR)
    return amp * np.linspace(0.05, 1.0, n) ** 2 * np.random.default_rng(seed).standard_normal(n)


def edm_track() -> np.ndarray:
    """intro 0-8 s, breakdown 8-16 s, build-up 16-24 s, drop 24-40 s, outro 40-48 s."""
    intro = beats(8, 0.4) + pad(8, 0.05)
    breakdown = pad(8, 0.05)
    build = pad(8, 0.05) + riser(8, 0.3)
    drop = beats(16, 1.0) + 0.3 * np.sin(2 * np.pi * 55 * np.arange(16 * SR) / SR) + pad(16, 0.05)
    outro = beats(8, 0.4) + pad(8, 0.05)
    return np.concatenate([intro, breakdown, build, drop, outro]).astype(np.float32)


@pytest.fixture(scope="module")
def analysis():
    return AudioEnergyOnsets().analyze_track(edm_track(), SR)


def cue_times(analysis, kind):
    return [c.t_s for c in analysis.cues if c.type == kind]


def test_identity_follows_the_rule_twin_naming():
    rule = AudioEnergyOnsets()
    assert (rule.name, rule.version) == ("audio-energy-onsets", "1")


def test_duration_and_an_energy_value_every_tenth_of_a_second(analysis):
    assert analysis.duration_s == pytest.approx(48.0, abs=0.01)
    assert len(analysis.energy) == 480
    assert analysis.energy.min() >= 0.0 and analysis.energy.max() <= 1.0


def test_energy_is_high_in_the_drop_and_low_in_the_breakdown(analysis):
    e = analysis.energy
    assert e[250:390].mean() > 0.7
    assert e[90:150].mean() < 0.3


def test_bpm_of_a_four_on_the_floor_kick(analysis):
    assert analysis.bpm == pytest.approx(BPM, abs=1.0)


def test_one_drop_where_the_kick_and_bass_come_back(analysis):
    assert cue_times(analysis, "drop") == [pytest.approx(24.0, abs=0.3)]


def test_breakdown_where_the_kick_stops(analysis):
    assert cue_times(analysis, "breakdown") == [pytest.approx(8.0, abs=0.5)]


def test_build_up_starts_where_the_riser_lifts_off_before_the_drop(analysis):
    (t,) = cue_times(analysis, "build_up")
    assert 14.0 <= t <= 20.0


def test_cues_are_in_time_order_and_labelled(analysis):
    times = [c.t_s for c in analysis.cues]
    assert times == sorted(times)
    assert [c.label for c in analysis.cues if c.type == "drop"] == ["drop 1"]


def test_steady_track_without_a_drop_has_no_drop():
    steady = beats(40, 0.8) + pad(40, 0.05)
    out = AudioEnergyOnsets().analyze_track(steady.astype(np.float32), SR)
    assert cue_times(out, "drop") == []
    assert out.bpm == pytest.approx(BPM, abs=1.0)


def test_stereo_input_is_mixed_down():
    mono = edm_track()
    stereo = np.stack([mono, mono], axis=1)
    out = AudioEnergyOnsets().analyze_track(stereo, SR)
    assert cue_times(out, "drop") == [pytest.approx(24.0, abs=0.3)]


def test_numbers_are_plain_python_floats(analysis):
    assert type(analysis.bpm) is float and type(analysis.duration_s) is float
    assert all(type(c.t_s) is float for c in analysis.cues)


def test_of_two_close_drops_the_stronger_wins_not_the_earlier():
    from festpulse_ml.rules.audio_energy_onsets import _peaks
    score = np.zeros(400)
    score[100], score[250] = 0.5, 0.8                 # second jump stronger, 15 steps later
    level = np.ones(400)
    assert _peaks(score, level, side=10, min_gap=160, up=True) == [250]


def test_a_silent_gap_right_before_the_drop_does_not_hide_the_build_up():
    gap = np.zeros(int(1.0 * SR), dtype=np.float32)          # a beat of silence, then the drop
    track = np.concatenate([beats(8, 0.4) + pad(8, 0.05), pad(8, 0.05),
                            (pad(7, 0.05) + riser(7, 0.3)), gap,
                            beats(16, 1.0) + 0.3 * np.sin(2 * np.pi * 55 * np.arange(16 * SR) / SR)])
    out = AudioEnergyOnsets().analyze_track(track.astype(np.float32), SR)
    assert cue_times(out, "drop") == [pytest.approx(24.0, abs=0.3)]
    (b,) = cue_times(out, "build_up")
    assert 14.0 <= b <= 21.0
