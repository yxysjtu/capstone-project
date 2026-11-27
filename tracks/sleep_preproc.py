"""
tracks.sleep_preproc — helpers for the preprocessing round (iteration 9).

Preprocessing changes the signal BEFORE features are computed, so every option
has to rebuild the features from the raw EDF files. Reading all 36 nights into
memory at once needs ~9 GB, so these helpers work ONE SUBJECT AT A TIME:

    for nights in iter_subjects(track, cache, SUBJECTS):   # 2 cropped nights per subject
        ...                                                # build features, then forget them

Nothing here looks at labels or at any other recording: every step is
stateless (it uses only the night in front of it), so it is safe to run before
the cross-validation split (see adapter.build_dataset.__doc__).
"""
from __future__ import annotations
import gc
import glob
import os
import shutil

import numpy as np
from scipy.signal import butter, sosfiltfilt

from adapter import Recording
from sleep_crop import lights_off_epochs, crop_lights_off, read_subjects

EPOCH_S = 30.0


# ---------------------------------------------------------------- loading
def raw_files(cache, subject):
    """PSG + hypnogram files of one subject ('SC403') in the cache folder."""
    def find(pattern):
        files = {}                                       # one file per name: the same night may
        for f in sorted(glob.glob(os.path.join(cache, "**", pattern), recursive=True)):
            files.setdefault(os.path.basename(f), f)     # sit in two subfolders of the cache
        return sorted(files.values())
    return find(f"{subject}*-PSG.edf"), find(f"{subject}*-Hypnogram.edf")


def missing_subjects(cache, subjects):
    """Subjects whose two nights (PSG + hypnogram) are not all in the cache yet."""
    out = []
    for s in subjects:
        psg, hyp = raw_files(cache, s)
        if len(psg) < 2 or len(hyp) < len(psg):
            out.append(f"{s} ({len(psg)} PSG, {len(hyp)} hypnogram)")
    return out


def _load_night(track, cache, psg, hyp, hours, margin_min):
    """Load ONE night and crop it by lights-off (row 2.5), no labels used.
    track.load() reads every EDF in a folder, so the night's two files are linked into
    a temporary folder first (a hard link costs no disk space; falls back to a copy).
    A full night is ~22 h of signal (~0.5-1 GB while loading), so only one is held at a time."""
    night_id = os.path.basename(psg).split("-")[0]
    # outside the cache folder, so nothing else that reads the cache ever sees these links
    tmp = os.path.join(os.path.dirname(os.path.abspath(cache)), "_tmp_one_subject", night_id)
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    try:
        for f in (psg, hyp):
            dst = os.path.join(tmp, os.path.basename(f))
            try:
                os.link(f, dst)
            except OSError:
                shutil.copy(f, dst)
        recs = track.load(tmp)
        off = lights_off_epochs(recs, cache)            # from the clock + EDF header only
        out = []
        for r in recs:
            c = crop_lights_off(r, off, hours=hours, margin_min=margin_min)
            # .copy(): the crop is a view that would keep the whole 22-h night in memory
            out.append(Recording(group=c.group, fs=c.fs,
                                 epochs={k: np.array(v, copy=True) for k, v in c.epochs.items()},
                                 labels=c.labels, meta=c.meta))
        del recs
        return out
    finally:
        gc.collect()
        shutil.rmtree(tmp, ignore_errors=True)


def load_subject(track, cache, subject, hours=9, margin_min=30):
    """ONE subject's nights, each cropped by lights-off, loaded one night at a time."""
    psg, hyp = raw_files(cache, subject)
    nights = []
    for p in psg:
        stem = os.path.basename(p)[:7]                  # 'SC4031E' -> its hypnogram 'SC4031E?'
        h = [f for f in hyp if os.path.basename(f).startswith(stem[:6])]
        if not h:
            print(f"[sleep_preproc] {os.path.basename(p)}: no hypnogram, skipped")
            continue
        nights += _load_night(track, cache, p, h[0], hours, margin_min)
    return nights


def iter_subjects(track, cache, subjects, **crop_kw):
    """Yield (subject, cropped nights), one subject at a time."""
    for s in subjects:
        yield s, load_subject(track, cache, s, **crop_kw)


# ---------------------------------------------------------- candidate step
def scale_night(rec, channels=("eeg", "eeg2"), target=20e-6):
    """Per-night amplitude normalisation (candidate option).
    Each channel is multiplied so that the night's MEDIAN per-epoch standard
    deviation becomes `target` (20 µV, a fixed number chosen before running,
    not fitted on any data). Uses only this night's own signal -> stateless,
    no leakage. Idea: slow waves shrink with age, so older subjects' N3 looks
    like N2 to a model trained mostly on young subjects."""
    epochs = dict(rec.epochs)
    for ch in channels:
        if ch in epochs:
            x = np.asarray(epochs[ch], dtype=float)
            level = np.median(x.std(axis=1))
            epochs[ch] = x * (target / max(level, 1e-12))
    return Recording(group=rec.group, fs=rec.fs, epochs=epochs, labels=rec.labels, meta=rec.meta)


# ------------------------------------------------------------- inspection
def _band(x, fs, lo, hi):
    sos = butter(4, [lo, hi], btype="bandpass", fs=fs, output="sos")
    return sosfiltfilt(sos, x, axis=-1)


def night_summary(rec, channel="eeg"):
    """Numbers that say whether older nights look different (inspection only, no model):
    per-stage EEG amplitude, slow-wave (0.5-2 Hz) amplitude in N3, and how many epochs
    look like artifacts (peak-to-peak more than 5x the night's median)."""
    x = np.asarray(rec.epochs[channel], dtype=float) * 1e6          # volts -> µV
    lab = np.asarray(rec.labels)
    ptp = np.ptp(x, axis=1)
    sd = x.std(axis=1)
    out = {"record": rec.meta["record"], "subject": rec.group, "n_epochs": len(lab)}
    for st in ("W", "N1", "N2", "N3", "REM"):
        m = lab == st
        out[f"n_{st}"] = int(m.sum())
        out[f"sd_{st}"] = float(np.median(sd[m])) if m.any() else np.nan
    n3 = lab == "N3"
    if n3.any():
        sw = _band(x[n3], rec.fs, 0.5, 2.0)
        out["slow_wave_ptp_N3"] = float(np.median(np.ptp(sw, axis=1)))
    else:
        out["slow_wave_ptp_N3"] = np.nan
    out["artifact_pct"] = float(100 * np.mean(ptp > 5 * np.median(ptp)))
    out["flat_pct"] = float(100 * np.mean(sd < 0.5))                 # < 0.5 µV: flat line
    if "eog" in rec.epochs:
        e = np.asarray(rec.epochs["eog"], dtype=float)
        slow = _band(e, rec.fs, 0.05, 0.3)
        out["eog_drift_pct"] = float(100 * np.median(slow.var(axis=1) / (e.var(axis=1) + 1e-30)))
    return out


def subject_ages():
    """{'SC403': 26, ...} from SC-subjects.csv."""
    return {f"SC4{s:02d}": int(r["age"]) for (s, n), r in read_subjects().items()}
