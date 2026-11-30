"""
tracks.sleep_config — the team's current pipeline configuration, in ONE place.

Import it instead of copying the dict into notebooks:

    from sleep_config import CURRENT_CFG
    track = SleepEDFTrack(cfg=CURRENT_CFG)

Each module owner edits only their own line, and every change is logged as a new
row in results/RESULTS.md.

This is the FROZEN final pipeline. With the 20 training subjects of RESULTS.md row
11.1 (SC400-SC407, SC409, SC410, SC420, SC430, SC433, SC441, SC443, SC450, SC460,
SC461, SC470, SC471) and leave-one-subject-out it reproduces row 11.1: window
kappa 0.736 (sd 0.114), full-night kappa 0.817 (sd 0.090). Two steps are not cfg
keys and must be applied as well:
  * crop each night to its lights-off window (row 2.5):
        off = sleep_crop.lights_off_epochs(recs, cache_dir)
        recs = [sleep_crop.crop_lights_off(r, off) for r in recs]
  * write the hold-out file for the FULL nights (window -> model, outside -> W, row 7.1):
        sleep_submission.write_full_night_submission(track, full_recs, off, path, model)
"""

CURRENT_CFG = {
    # module 2 — preprocessing (rows 2.2-2.4)
    "preprocess": "bandpass",
    "eeg_band": (0.3, 35.0),
    "filter_channels": ("eeg", "eeg2"),      # eeg2 = Pz-Oz, filtered like Fpz-Cz
    # module 3 — feature extraction (rows 3.1-3.7, tracks/sleep_features.py); "context"
    # (previous and next epoch's features) re-checked and adopted on 18 subjects (row 9.3)
    "feature_groups": ("spindle", "eogemg", "pz", "night_norm", "context"),
    # module 4 — feature selection (rows 4.2-4.3): pass-through, all 78 columns kept
    # (26 features + those of the neighbouring epochs); ANOVA k=12 and tree importance
    # both lowered kappa for 9 of 10 subjects
    "select": "none",
    # module 5 — classification (rows 2.1, 4.1, 4.4): random forest, no class weights;
    # "balanced" re-tested on the final 20 subjects (row 8.2): no measurable gain.
    # No sequence smoothing either: HMM (rows 5.2, 8.1) lowered kappa
    "imbalance": "none",
    # validation: leave-one-subject-out up to 20 subjects (the framework switches to 5-fold
    # GroupKFold above 12), so every training subject keeps its own kappa (rows 6.2, 11)
    "loso_max_groups": 20,
}

# Offline smoke test (synthetic data). The synthetic cohort from smoke() has no
# Pz-Oz channel, so the "pz" group cannot run on it; everything else is identical
# to CURRENT_CFG. Run with:  SleepEDFTrack(cfg=SMOKE_CFG).run_smoke()
SMOKE_CFG = {**CURRENT_CFG,
             "feature_groups": tuple(g for g in CURRENT_CFG["feature_groups"] if g != "pz")}
