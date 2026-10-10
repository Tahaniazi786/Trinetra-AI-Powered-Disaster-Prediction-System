import json, re, numpy as np, pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score, recall_score, confusion_matrix
import evaluate_trinetra as ev
df = ev.add_context(pd.read_csv("verified_disaster_dataset.csv"))
y = df.disaster_type.values.astype(int); z = df.risk.values.astype(int); g = df.source.values
XB, XC = df[ev.BASE].values, df[ev.BASE + ev.CTX].values
cities = sorted({re.match(r"ERA5 - (.+?) \(", s).group(1) for s in g[z == 0]})
def key(s, r):
    if r == 0: return re.match(r"ERA5 - (.+?) \(", s).group(1)
    for c in cities:
        if c in s: return c
    return s
gk = np.array([key(s, r) for s, r in zip(g, z)])
m = y != 4; idx = np.where(m)[0]; labels = [0, 1, 2, 3, 5]
sp = [(idx[a], idx[b]) for a, b in StratifiedGroupKFold(5, shuffle=True, random_state=42).split(idx, y[idx], gk[idx])]
out = {}
p, _ = ev.oof(lambda: ev.make_rf(False), XB, z, sp, proba=False); out["rf_acc"] = float(accuracy_score(z[idx], p[idx])); out["rf_rec"] = float(recall_score(z[idx], p[idx]))
for nm, X in [("gb", XB), ("gbc", XC)]:
    p, _ = ev.oof(lambda: ev.make_gb(False), X, y, sp, proba=False)
    ug = np.unique(gk[idx]); cms = np.stack([confusion_matrix(y[idx][gk[idx] == u], p[idx][gk[idx] == u], labels=labels) for u in ug])
    rng = np.random.default_rng(0); D = []
    for _ in range(2000):
        i = rng.integers(0, len(ug), len(ug)); a, _, _, _, f = ev.conf_metrics(cms[i].sum(0)); D.append((a, f))
    D = np.array(D)
    out[nm] = dict(acc=float(accuracy_score(y[idx], p[idx])), f1=float(f1_score(y[idx], p[idx], average="macro", labels=labels)),
                   acc_ci=np.percentile(D[:, 0], [2.5, 97.5]).tolist(), f1_ci=np.percentile(D[:, 1], [2.5, 97.5]).tolist())
    json.dump(out, open("city_noeq.json", "w")); print(nm, out[nm], flush=True)
print("DONE", out, flush=True)
