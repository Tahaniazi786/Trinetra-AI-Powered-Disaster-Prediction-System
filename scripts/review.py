import json, time, re, warnings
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
pos = df.groupby("source").cumcount().values
N = len(df); R = {}
def save(): json.dump(R, open("review.json", "w"))
def splits(groups, seed=42):
    return list(StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(XB, y, groups))
sp = splits(g)
ug, gi = np.unique(g, return_inverse=True)
def per_window_cm(pred, labels=range(6)):
    return np.stack([confusion_matrix(y[gi == k], pred[gi == k], labels=list(labels)) for k in range(len(ug))])
def boot_paired(pa, pb, n=2000):
    ca, cb = per_window_cm(pa), per_window_cm(pb); rng = np.random.default_rng(0); D = []
    for _ in range(n):
        i = rng.integers(0, len(ug), len(ug)); a1, _, _, _, m1 = ev.conf_metrics(ca[i].sum(0)); a2, _, _, _, m2 = ev.conf_metrics(cb[i].sum(0)); D.append((a2 - a1, m2 - m1))
    D = np.array(D)
    return dict(d_acc=float(accuracy_score(y, pb) - accuracy_score(y, pa)), acc_ci=np.percentile(D[:, 0], [2.5, 97.5]).tolist(),
                d_f1=float(f1_score(y, pb, average="macro") - f1_score(y, pa, average="macro")), f1_ci=np.percentile(D[:, 1], [2.5, 97.5]).tolist())

# ---------------- A. OOF predictions
log("A OOF: RF base/ctx")
_, pb = ev.oof(lambda: ev.make_rf(False), XB, z, sp, proba=True)
_, pc = ev.oof(lambda: ev.make_rf(False), XC, z, sp, proba=True)
pb, pc = pb[:, 1], pc[:, 1]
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
P = {}
for nm, mk in models.items():
    a, _ = ev.oof(mk, XB, y, sp, proba=False); b, _ = ev.oof(mk, XC, y, sp, proba=False); P[nm] = (a, b); log(f"  {nm}")
R["paired_learners"] = {nm: boot_paired(a, b) for nm, (a, b) in P.items()}; save()
log("A OOF: GB base/ctx")
gba, _ = ev.oof(lambda: ev.make_gb(False), XB, y, sp, proba=False)
gbc, _ = ev.oof(lambda: ev.make_gb(False), XC, y, sp, proba=False)
R["paired_learners"]["Gradient Boosting (ours)"] = boot_paired(gba, gbc); save()
np.savez("oof.npz", pb=pb, pc=pc, gba=gba, gbc=gbc)

# ---------------- B. window-start trimming
log("B window start")
def sub(mask):
    return dict(n=int(mask.sum()), rf_b_acc=float(accuracy_score(z[mask], pb[mask] >= .5)), rf_b_rec=float(recall_score(z[mask], pb[mask] >= .5)),
                rf_c_acc=float(accuracy_score(z[mask], pc[mask] >= .5)), rf_c_rec=float(recall_score(z[mask], pc[mask] >= .5)),
                gb_b_acc=float(accuracy_score(y[mask], gba[mask])), gb_b_f1=float(f1_score(y[mask], gba[mask], average="macro")),
                gb_c_acc=float(accuracy_score(y[mask], gbc[mask])), gb_c_f1=float(f1_score(y[mask], gbc[mask], average="macro")))
R["window_start"] = {"first24": sub(pos < 24), "after24": sub(pos >= 24), "all": sub(pos >= 0)}
R["window_len"] = {"normal_min": int(df[z == 0].groupby("source").size().min()), "normal_max": int(df[z == 0].groupby("source").size().max()),
                   "hazard_min": int(df[z == 1].groupby("source").size().min()), "hazard_max": int(df[z == 1].groupby("source").size().max())}
save()

# ---------------- C. prevalence + persistence
log("C prevalence / persistence")
pi_corpus = float(z.mean()); R["prevalence"] = {"corpus": pi_corpus, "thresholds": {}}
nm = z == 0
def persist(p, t, k=3):
    flag = (p >= t).astype(int); out = np.zeros(N, int)
    for s in ug:
        m = np.where(g == s)[0]; f = flag[m]
        r = np.array([f[max(0, i - k + 1):i + 1].min() if i >= k - 1 else 0 for i in range(len(f))]); out[m] = r
    return out
for t in [0.25, 0.5, 0.75]:
    tpr = float((pb[z == 1] >= t).mean()); fpr = float((pb[nm] >= t).mean())
    pf = persist(pb, t, 3); tpr3 = float(pf[z == 1].mean()); fpr3 = float(pf[nm].mean())
    prec = lambda pi, a, b: float(a * pi / (a * pi + b * (1 - pi)))
    R["prevalence"]["thresholds"][str(t)] = dict(tpr=tpr, fpr=fpr, tpr_persist3=tpr3, fpr_persist3=fpr3,
        prec_corpus=prec(pi_corpus, tpr, fpr), prec_5=prec(.05, tpr, fpr), prec_1=prec(.01, tpr, fpr),
        prec3_corpus=prec(pi_corpus, tpr3, fpr3), prec3_5=prec(.05, tpr3, fpr3), prec3_1=prec(.01, tpr3, fpr3))
save()

# ---------------- D. cost-minimiser intervals (window-cluster bootstrap)
log("D cost CIs")
grid = np.round(np.arange(0.01, 1.0, 0.01), 2)
FP = np.zeros((len(ug), len(grid))); FN = np.zeros((len(ug), len(grid)))
for k in range(len(ug)):
    m = gi == k; pk = pb[m]; zk = z[m]
    FP[k] = [((pk >= t) & (zk == 0)).sum() for t in grid]; FN[k] = [((pk < t) & (zk == 1)).sum() for t in grid]
rng = np.random.default_rng(1); out = {"3": [], "1": [], "1/3": []}
for _ in range(2000):
    i = rng.integers(0, len(ug), len(ug)); fp, fn = FP[i].sum(0), FN[i].sum(0)
    for lab, (cfp, cfn) in {"3": (1, 3), "1": (1, 1), "1/3": (3, 1)}.items():
        c = cfp * fp + cfn * fn; out[lab].append(float(grid[c <= c.min() + 1e-9].mean()))
R["cost_ci"] = {k: dict(median=float(np.median(v)), lo=float(np.percentile(v, 2.5)), hi=float(np.percentile(v, 97.5))) for k, v in out.items()}
save()

# ---------------- E. feature-subset diagnostics (binary RF, event-wise)
log("E feature subsets")
cols = {c: i for i, c in enumerate(ev.BASE)}
subsets = {"hour only": ["time"], "slow: T,P,H": ["temperature", "pressure", "humidity"], "dynamic: R,W,M": ["rainfall", "wind_speed", "magnitude"],
           "T,P only": ["temperature", "pressure"], "all seven": list(ev.BASE)}
R["subsets"] = {}
for nmx, cs in subsets.items():
    idx = [cols[c] for c in cs]; p, _ = ev.oof(lambda: ev.make_rf(False), XB[:, idx], z, sp, proba=False)
    R["subsets"][nmx] = dict(acc=float(accuracy_score(z, p)), rec=float(recall_score(z, p))); log(f"  {nmx}: {R['subsets'][nmx]}")
    save()

# ---------------- F. city-blocked CV
log("F city-blocked CV")
cities = sorted({re.match(r"ERA5 - (.+?) \(", s).group(1) for s in g[z == 0]})
def grp_key(s, risk):
    if risk == 0: return re.match(r"ERA5 - (.+?) \(", s).group(1)
    for c in cities:
        if c in s: return c
    return s
gk = np.array([grp_key(s, r) for s, r in zip(g, z)])
spc = splits(gk)
rfc, _ = ev.oof(lambda: ev.make_rf(False), XB, z, spc, proba=False)
R["city_blocked"] = {"n_groups": int(len(np.unique(gk))), "rf_acc": float(accuracy_score(z, rfc)), "rf_rec": float(recall_score(z, rfc))}
save(); log("  rf done")
gca, _ = ev.oof(lambda: ev.make_gb(False), XB, y, spc, proba=False)
gcc, _ = ev.oof(lambda: ev.make_gb(False), XC, y, spc, proba=False)
R["city_blocked"].update(gb_acc=float(accuracy_score(y, gca)), gb_f1=float(f1_score(y, gca, average="macro")),
                         gbc_acc=float(accuracy_score(y, gcc)), gbc_f1=float(f1_score(y, gcc, average="macro")))
save(); log("DONE")
