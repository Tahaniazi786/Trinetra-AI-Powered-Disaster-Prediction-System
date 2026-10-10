# Reproducing the paper's numbers
Copy `ml/verified_disaster_dataset.csv` next to these scripts. `pip install -r requirements_eval.txt`.
Run in this order (single CPU; times are approximate):

| # | Command | Output | Paper content |
|---|---|---|---|
| 1 | `python evaluate_trinetra.py --csv verified_disaster_dataset.csv --out results` (~14 min) | `results/summary.json`, csv/tex | random hold-out, random CV, event-wise CV, baselines, calibration, cost minimisers, bands, 27-event backtest |
| 2 | `python paired.py` (~7 min) | `paired.json` | paired bootstrap of the GB context-feature gain |
| 3 | `python extra.py` (~35 min) | `extra.json` | baselines with context features, non-ML stump, weather-only 5-class, five fold assignments |
| 3b | `python finish.py` | `timeline.json`, seed 4 | only if step 3 was interrupted (it reruns seed 4) |
| 4 | `python review.py` (~15 min) | `review.json`, `oof.npz` | per-learner paired intervals, window-start check, prevalence, cost-minimiser CIs, feature-subset diagnostics, city-blocked CV |
| 5 | `python city_noeq.py` (~8 min) | `city_noeq.json` | weather-only city-blocked results |
| 6 | `python verif.py` (<1 min; needs `oof.npz`) | `verif.json` | IMD-criteria and Caine baselines, POD/FAR/CSI, event-level scores, cost-ratio sensitivity |
| 7 | `python nested.py` (SVM) and `python nested_gb.py` (GB, reduced grid) | `nested.json` | nested grouped tuning (GB with context features did not complete in the reported run) |

All folds use `StratifiedGroupKFold(5, shuffle=True, random_state=42)` on the window id unless stated.
Note: the hourly-timeline code in `extra.py` has a source-name prefix bug; `timeline.py` is the corrected version.
