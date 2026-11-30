# Expected Hold-Out Score — Sleep-EDF (Team T9)

- **Track:** `sleep_edf`
- **Primary metric (full-night CV):** Cohen's κ = 0.817 ± 0.090 (range 0.573–0.922)
- **Split unit:** `subject`
- **Cross-validation scheme:** 20-subject leave-one-subject-out (LOSO, 20 folds; 10 young 25–34, 10 older 50–101)
- **Frozen final model commit:** `46abb96`

## Notes
- **Scoring protocol:** Computed on full uncropped nights (model predictions inside the lights-off window, `W` outside) to match `score_submission()` on the hold-out set.
- **Age-weighted expectation:** Because 8 of the 10 hold-out subjects are aged 50–88, weighting the young (0.876) and older (0.758) full-night CV means 20/80 gives an expected hold-out κ of ~0.78.
- **In-window CV reference (lights-off window only):** Cohen's κ = 0.736 ± 0.114 (range 0.440–0.887), macro-F1 = 0.709.

