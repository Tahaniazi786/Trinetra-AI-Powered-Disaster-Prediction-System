import json, time, warnings
import numpy as np, pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix, recall_score
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.tree import DecisionTreeClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier
from lightgbm import LGBMClassifier
import evaluate_trinetra as ev
warnings.filterwarnings("ignore")
T0 = time.time()
def log(m): print(f"[{time.time()-T0:6.0f}s] {m}", flush=True)

df = ev.add_context(pd.read_csv("verified_disaster_dataset.csv"))
y = df.disaster_type.values.astype(int); z = df.risk.values.astype(int); g = df.source.values
XB, XC = df[ev.BASE].values, df[ev.BASE + ev.CTX].values
def splits(seed, mask=None):
    idx = np.arange(len(y)) if mask is None else np.where(mask)[0]
    sp = StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(idx, y[idx], g[idx])
    return [(idx[a], idx[b]) for a, b in sp]
def boot_ci(preds, labels, idx, n=2000):
    """cluster bootstrap CIs of accuracy and macro-F1 from per-window confusion matrices"""
    ug = np.unique(g[idx]); K = len(labels)
    cms = np.stack([confusion_matrix(y[idx][g[idx] == u], preds[idx][g[idx] == u], labels=labels) for u in ug])
    rng = np.random.default_rng(0); out = []
    for _ in range(n):
        i = rng.integers(0, len(ug), len(ug)); a, _, _, _, m = ev.conf_metrics(cms[i].sum(0)); out.append((a, m))
    out = np.array(out)
    return np.percentile(out[:, 0], [2.5, 97.5]).tolist(), np.percentile(out[:, 1], [2.5, 97.5]).tolist()

R = {}
sp42 = splits(42)

# ---------------- A1: baselines with context features
log("A1 baselines + context")
models = {
    "Logistic Regression": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
    "SVM (RBF)": lambda: make_pipeline(StandardScaler(), SVC(C=3.0)),
    "k-NN (k=5)": lambda: make_pipeline(StandardScaler(), KNeighborsClassifier(5)),
    "Decision Tree": lambda: DecisionTreeClassifier(random_state=42),
    "MLP (64-32)": lambda: make_pipeline(StandardScaler(), MLPClassifier((64, 32), max_iter=300, random_state=42)),
    "Random Forest (6-class)": lambda: ev.make_rf6(False),
    "XGBoost": lambda: XGBClassifier(n_estimators=250, max_depth=8, learning_rate=0.08, random_state=42, n_jobs=1, eval_metric="mlogloss"),
    "LightGBM": lambda: LGBMClassifier(n_estimators=250, learning_rate=0.08, random_state=42, verbose=-1, n_jobs=1),
}
R["baselines_ctx"] = {}
for nm, mk in models.items():
    p, _ = ev.oof(mk, XC, y, sp42, proba=False)
    R["baselines_ctx"][nm] = dict(acc=float(accuracy_score(y, p)), f1=float(f1_score(y, p, average="macro")))
    log(f"  {nm}: acc {R['baselines_ctx'][nm]['acc']:.4f} f1 {R['baselines_ctx'][nm]['f1']:.4f}")
json.dump(R, open("extra.json", "w"))

# ---------------- A2: non-ML baselines (binary risk)
log("A2 non-ML baselines")
R["nonml"] = {"majority_acc": float(np.mean(z == 0))}
for nm, X in [("stump_base", XB), ("stump_ctx", XC)]:
    p, _ = ev.oof(lambda: DecisionTreeClassifier(max_depth=1, random_state=42), X, z, sp42, proba=False)
    R["nonml"][nm] = dict(acc=float(accuracy_score(z, p)), recall=float(recall_score(z, p)))
# fixed physical rule: 24h rainfall > 50 mm OR wind > 60 km/h OR magnitude > 0
rule = ((df.rain_24h > 50) | (df.wind_speed > 60) | (df.magnitude > 0)).astype(int).values
R["nonml"]["rule"] = dict(acc=float(accuracy_score(z, rule)), recall=float(recall_score(z, rule)))
log(f"  {R['nonml']}")
json.dump(R, open("extra.json", "w"))

# ---------------- A3: weather-only 5-class model (Earthquake rows removed)
log("A3 weather-only (no Earthquake)")
mask = y != 4; idx = np.where(mask)[0]; sp5 = splits(42, mask); labels5 = [0, 1, 2, 3, 5]
R["noeq"] = {}
rfp, _ = ev.oof(lambda: ev.make_rf(False), XB, z, sp5, proba=False)
rfc, _ = ev.oof(lambda: ev.make_rf(False), XC, z, sp5, proba=False)
for nm, p in [("rf_base", rfp), ("rf_ctx", rfc)]:
    R["noeq"][nm] = dict(acc=float(accuracy_score(z[idx], p[idx])), recall=float(recall_score(z[idx], p[idx])))
gbp, _ = ev.oof(lambda: ev.make_gb(False), XB, y, sp5, proba=False)
log("  gb base done")
gbc, _ = ev.oof(lambda: ev.make_gb(False), XC, y, sp5, proba=False)
for nm, p in [("gb_base", gbp), ("gb_ctx", gbc)]:
    a_ci, f_ci = boot_ci(p, labels5, idx)
    R["noeq"][nm] = dict(acc=float(accuracy_score(y[idx], p[idx])), f1=float(f1_score(y[idx], p[idx], average="macro", labels=labels5)),
                         acc_ci=a_ci, f1_ci=f_ci,
                         pc_f1={c: float(v) for c, v in zip([ev.CLASSES[k] for k in labels5], f1_score(y[idx], p[idx], average=None, labels=labels5))})
log(f"  noeq: {json.dumps(R['noeq'])[:400]}")
json.dump(R, open("extra.json", "w"))

# ---------------- A4: hourly risk timelines (out-of-fold RF scores, seed-42 folds)
log("A4 timelines")
_, pb = ev.oof(lambda: ev.make_rf(False), XB, z, sp42, proba=True)
_, pc = ev.oof(lambda: ev.make_rf(False), XC, z, sp42, proba=True)
EV = {"Fani 2019": "2019 Cyclone Fani (Odisha)", "Kerala 2018": "2018 Kerala Floods",
      "Wayanad 2024": "2024 Wayanad Landslides (Kerala)", "Chamoli 2021": "2021 Chamoli Disaster (Uttarakhand)"}
R["timeline"] = {k: dict(base=[round(float(v), 3) for v in pb[g == s, 1]], ctx=[round(float(v), 3) for v in pc[g == s, 1]]) for k, s in EV.items()}
# normal windows: share of hours at or above Yellow / Orange, from base OOF
nm_mask = z == 0
R["false_alarm"] = dict(yellow=float((pb[nm_mask, 1] >= .25).mean()), orange=float((pb[nm_mask, 1] >= .5).mean()),
                        red=float((pb[nm_mask, 1] >= .75).mean()))
log(f"  false alarm {R['false_alarm']}")
json.dump(R, open("extra.json", "w"))

# ---------------- B: stability over fold assignments
log("B seeds")
R["seeds"] = {}
for seed in [42, 1, 2, 3, 4]:
    spx = sp42 if seed == 42 else splits(seed)
    rfp_, _ = ev.oof(lambda: ev.make_rf(False), XB, z, spx, proba=False)
    gb_b, _ = ev.oof(lambda: ev.make_gb(False), XB, y, spx, proba=False)
    gb_c, _ = ev.oof(lambda: ev.make_gb(False), XC, y, spx, proba=False)
    R["seeds"][str(seed)] = dict(rf_acc=float(accuracy_score(z, rfp_)), rf_rec=float(recall_score(z, rfp_)),
                                 gb_acc=float(accuracy_score(y, gb_b)), gb_f1=float(f1_score(y, gb_b, average="macro")),
                                 gbc_acc=float(accuracy_score(y, gb_c)), gbc_f1=float(f1_score(y, gb_c, average="macro")))
    log(f"  seed {seed}: {R['seeds'][str(seed)]}")
    json.dump(R, open("extra.json", "w"))
log("DONE")
