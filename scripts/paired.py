import numpy as np, pandas as pd, json
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import confusion_matrix
import evaluate_trinetra as ev
df = pd.read_csv("verified_disaster_dataset.csv")
y = df.disaster_type.values; z = df.risk.values; g = df.source.values
XB = df[ev.BASE].values; XC = ev.add_context(df)[ev.BASE + ev.CTX].values
sp = list(StratifiedGroupKFold(5, shuffle=True, random_state=ev.SEED).split(XB, y, g))
yg, _ = ev.oof(lambda: ev.make_gb(False), XB, y, sp, proba=False)
yc, _ = ev.oof(lambda: ev.make_gb(False), XC, y, sp, proba=False)
ug = np.unique(g)
cb = np.stack([confusion_matrix(y[g == u], yg[g == u], labels=list(range(6))) for u in ug])
cc = np.stack([confusion_matrix(y[g == u], yc[g == u], labels=list(range(6))) for u in ug])
rng = np.random.default_rng(0); D = []
for _ in range(5000):
    i = rng.integers(0, len(ug), len(ug))
    a1, _, _, _, m1 = ev.conf_metrics(cb[i].sum(0)); a2, _, _, _, m2 = ev.conf_metrics(cc[i].sum(0))
    D.append((a2 - a1, m2 - m1))
D = np.array(D)
out = dict(d_acc=float(np.mean(yc == y) - np.mean(yg == y)), d_mf1=float(ev.conf_metrics(cc.sum(0))[4] - ev.conf_metrics(cb.sum(0))[4]),
           acc_ci=np.percentile(D[:, 0], [2.5, 97.5]).tolist(), mf1_ci=np.percentile(D[:, 1], [2.5, 97.5]).tolist(),
           p_acc_le0=float(np.mean(D[:, 0] <= 0)), p_mf1_le0=float(np.mean(D[:, 1] <= 0)))
print(out); json.dump(out, open("paired.json", "w"))
