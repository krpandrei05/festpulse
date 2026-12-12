"""audio-energy-onsets@1: the audio cue rule (docs/design-decisions.md §9, architecture §6.5).

From a track's audio alone:
- energy: loudness smoothed over 0.5 s, in dB, scaled to 0..1 over the track;
- BPM: autocorrelation of the spectral-flux onset envelope, folded into 90-180;
- drop: low-band energy (kick and bass, < 150 Hz) jumps up between the 4 s before and
  the 4 s after, snapped to the strongest low-band onset nearby;
- breakdown: the opposite jump, from a section with kick and bass to one without, placed
  one beat after the last kick (where the next one would have come);
- build-up: before each drop, the last moment loudness is still near the quiet section's
  floor; from there it rises into the drop.
Artist calls (`call` cues) are never produced here: they are added by hand.
"""

from __future__ import annotations

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from fp_contracts.ml import Cue, TrackAnalysis

HOP_S = 0.01            # analysis frame step
ENERGY_STEP_S = 0.1     # TrackAnalysis.energy resolution (architecture §12)
LOW_HZ = 150.0          # kick and bass band
DYN_RANGE_DB = 40.0     # quieter than (loudest - this) counts as silent
SIDE_S = 4.0            # before/after windows for jumps
JUMP = 0.4              # minimum jump in scaled low-band energy for a drop or breakdown
DROP_MIN_AFTER = 0.6    # a drop lands in a section with strong kick and bass
MIN_GAP_S = 16.0        # two drops (or breakdowns) are at least this far apart
SNAP_S = 0.5            # drop snapped to the strongest low-band onset within this
BUILD_FRAC = 0.15       # build-up starts where loudness leaves the bottom 15% of its climb
PRE_DROP_S = 2.0        # the near-silent gap many tracks put right before a drop
MAX_BUILD_S = 32.0      # a build-up is searched for at most this long before its drop
BPM_RANGE = (60.0, 200.0)
BPM_FOLD = (90.0, 180.0)


class AudioEnergyOnsets:
    name = "audio-energy-onsets"
    version = "1"

    def analyze_track(self, audio: np.ndarray, sample_rate: int) -> TrackAnalysis:
        x = _mono(audio)
        duration_s = len(x) / sample_rate
        hop = max(1, round(sample_rate * HOP_S))
        hop_s = hop / sample_rate
        power, low, flux = _frame_features(x, sample_rate, hop)

        loud = _scaled_db(_smooth(power, round(0.5 / hop_s)))
        bass = _scaled_db(_smooth(low, round(1.0 / hop_s)))
        low_onset = np.maximum(np.diff(np.log(low + 1e-10), prepend=np.log(low[0] + 1e-10)), 0.0)

        side = round(SIDE_S / hop_s)
        jump = _jump(bass, side)
        drops = [_snap(i, low_onset, round(SNAP_S / hop_s))
                 for i in _peaks(jump, bass, side, round(MIN_GAP_S / hop_s), up=True)]
        bpm = _bpm(flux, hop_s)
        beat = round(60.0 / bpm / hop_s)
        breakdowns = [_after_last_onset(i, low_onset, beat)
                      for i in _peaks(-jump, bass, side, round(MIN_GAP_S / hop_s), up=False)]

        cues: list[Cue] = []
        for n, i in enumerate(drops, 1):
            cues.append(Cue(t_s=round(float(i * hop_s), 2), type="drop", label=f"drop {n}"))
            start = max([b for b in breakdowns if b < i] + [d for d in drops if d < i] + [0])
            b = _build_up_start(loud, start, i, hop_s)
            if b is not None:
                cues.append(Cue(t_s=round(float(b * hop_s), 2), type="build_up", label=f"build-up {n}"))
        for n, i in enumerate(breakdowns, 1):
            cues.append(Cue(t_s=round(float(i * hop_s), 2), type="breakdown", label=f"breakdown {n}"))
        cues.sort(key=lambda c: c.t_s)

        n_out = int(round(duration_s / ENERGY_STEP_S))
        t_out = (np.arange(n_out) + 0.5) * ENERGY_STEP_S
        energy = np.interp(t_out, np.arange(len(loud)) * hop_s, loud).astype(np.float32)

        return TrackAnalysis(track_id="", duration_s=round(float(duration_s), 3),
                             bpm=round(float(bpm), 1), cues=cues, energy=energy)


def _mono(audio: np.ndarray) -> np.ndarray:
    x = np.asarray(audio, dtype=np.float32)
    if x.ndim == 2:
        x = x.mean(axis=1 if x.shape[1] <= 8 else 0)
    return x


def _frame_features(x: np.ndarray, sr: int, hop: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per frame: total power, power below LOW_HZ, and spectral flux (onset strength)."""
    n_fft = 1 << int(np.ceil(np.log2(sr * 0.09)))
    xp = np.pad(x, (n_fft // 2, n_fft // 2))
    frames = sliding_window_view(xp, n_fft)[::hop][: len(x) // hop + 1]
    window = np.hanning(n_fft).astype(np.float32)
    low_bins = np.fft.rfftfreq(n_fft, 1 / sr) < LOW_HZ
    power, low, flux = [], [], []
    prev = None
    for start in range(0, len(frames), 1024):
        mag = np.abs(np.fft.rfft(frames[start:start + 1024] * window, axis=1)) / n_fft
        p = mag ** 2
        power.append(p.sum(axis=1))
        low.append(p[:, low_bins].sum(axis=1))
        logmag = np.log1p(1000.0 * mag)
        first = logmag[:1] if prev is None else prev
        flux.append(np.maximum(np.diff(logmag, axis=0, prepend=first), 0.0).sum(axis=1))
        prev = logmag[-1:]
    return np.concatenate(power), np.concatenate(low), np.concatenate(flux)


def _smooth(v: np.ndarray, width: int) -> np.ndarray:
    width = max(1, width)
    kernel = np.ones(width)
    return np.convolve(v, kernel, "same") / np.convolve(np.ones_like(v), kernel, "same")


def _scaled_db(power: np.ndarray) -> np.ndarray:
    db = 10 * np.log10(power + 1e-12)
    hi = np.percentile(db, 99)
    lo = max(np.percentile(db, 5), hi - DYN_RANGE_DB)
    return np.clip((db - lo) / max(hi - lo, 1e-6), 0.0, 1.0)


def _jump(v: np.ndarray, side: int) -> np.ndarray:
    """mean(v[i:i+side]) - mean(v[i-side:i]); NaN where either window is incomplete."""
    c = np.concatenate([[0.0], np.cumsum(v)])
    out = np.full(len(v), np.nan)
    i = np.arange(side, len(v) - side + 1)
    out[i] = (c[i + side] - c[i]) / side - (c[i] - c[i - side]) / side
    return out


def _peaks(score: np.ndarray, level: np.ndarray, side: int, min_gap: int, up: bool) -> list[int]:
    """Strongest point of each run where score >= JUMP, kept if the louder side is loud.

    Candidates closer than min_gap keep the stronger one, not the earlier one: an intro hit
    must not hide the real drop a few bars later.
    """
    ok = np.nan_to_num(score, nan=-np.inf) >= JUMP
    candidates: list[int] = []
    i = 0
    while i < len(ok):
        if not ok[i]:
            i += 1
            continue
        j = i
        while j < len(ok) and ok[j]:
            j += 1
        k = i + int(np.argmax(score[i:j]))
        loud_side = level[k:k + side].mean() if up else level[max(0, k - side):k].mean()
        if loud_side >= DROP_MIN_AFTER:
            candidates.append(k)
        i = j
    picked: list[int] = []
    for k in sorted(candidates, key=lambda k: -score[k]):
        if all(abs(k - p) >= min_gap for p in picked):
            picked.append(k)
    return sorted(picked)


def _snap(i: int, onset: np.ndarray, radius: int) -> int:
    lo, hi = max(0, i - radius), min(len(onset), i + radius + 1)
    return lo + int(np.argmax(onset[lo:hi]))


def _after_last_onset(i: int, onset: np.ndarray, beat: int) -> int:
    """One beat after the last strong low-band onset in the two beats before i."""
    lo = max(0, i - 2 * beat)
    window = onset[lo:i + 1]
    if not len(window) or window.max() <= 0:
        return i
    strong = np.flatnonzero(window >= 0.5 * window.max())
    return min(i, lo + int(strong[-1]) + beat)


def _build_up_start(loud: np.ndarray, start: int, drop: int, hop_s: float) -> int | None:
    """Where loudness leaves the quiet section's floor on its climb into the drop.

    The last PRE_DROP_S before the drop are left out: many tracks cut to near silence for a
    beat or two right before it, and that gap is not where the build-up starts.
    """
    start = max(start, drop - round(MAX_BUILD_S / hop_s))
    end = drop - round(PRE_DROP_S / hop_s)
    if end - start < round(2.0 / hop_s):
        return None
    floor = loud[start:end].min()
    peak = loud[drop:drop + round(2.0 / hop_s)].mean()
    quiet = np.flatnonzero(loud[start:end] <= floor + BUILD_FRAC * (peak - floor))
    b = start + int(quiet[-1])
    return b if (drop - b) * hop_s >= 2.0 else None


def _bpm(flux: np.ndarray, hop_s: float) -> float:
    env = flux - flux.mean()
    n = 1 << int(np.ceil(np.log2(2 * len(env))))
    spec = np.fft.rfft(env, n)
    acf = np.fft.irfft(spec * np.conj(spec), n)[: len(env)]
    lo, hi = int(60 / BPM_RANGE[1] / hop_s), int(np.ceil(60 / BPM_RANGE[0] / hop_s))
    k = lo + int(np.argmax(acf[lo:hi + 1]))
    if 0 < k < len(acf) - 1:  # parabolic refinement of the peak
        a, b, c = acf[k - 1], acf[k], acf[k + 1]
        denom = a - 2 * b + c
        k = k + (0.5 * (a - c) / denom if denom else 0.0)
    bpm = 60.0 / (k * hop_s)
    while bpm < BPM_FOLD[0]:
        bpm *= 2
    while bpm >= BPM_FOLD[1]:
        bpm /= 2
    return bpm
