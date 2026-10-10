import json, time, itertools, warnings
import numpy as np, pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score
from sklearn.svm import SVC
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import GradientBoostingClassifier
import evaluate_trinetra as ev
warnings.filterwarnings("ignore"); T0 = time.time()
df = ev.add_context(pd.read_csv("verified_disaster_dataset.csv"))
y = df.disaster_type.values.astype(int); g = df.source.values
XB, XC = df[ev.BASE].values, df[ev.BASE + ev.CTX].values
outer = list(StratifiedGroupKFold(5, shuffle=True, random_state=42).split(XB, y, g))
def mk_svm(p): return make_pipeline(StandardScaler(), SVC(C=p[0], gamma=p[1]))
def mk_gb(p): return GradientBoostingClassifier(n_estimators=p[1], max_depth=p[0], learning_rate=0.08, min_samples_split=4, min_samples_leaf=2, random_state=42)
grids = {"svm": ([(C, gm) for C in [1, 3, 10] for gm in [0.03, 0.1, 0.3]], mk_svm, (3.0, "scale")),
         "gb": ([(3, 100), (3, 250), (5, 100), (5, 250), (8, 100)], mk_gb, (8, 250))}
import os
R = json.load(open("nested.json")) if os.path.exists("nested.json") else {}
def run(name, X, key):
    grid, mk, default = grids[key]; pred = np.zeros(len(y), int); chosen = []
    for k, (tr, te) in enumerate(outer):
        inner = list(StratifiedGroupKFold(3, shuffle=True, random_state=0).split(X[tr], y[tr], g[tr])); best, bs = None, -1
        for p in grid:
            sc = np.mean([f1_score(y[tr][b], mk(p).fit(X[tr][a], y[tr][a]).predict(X[tr][b]), average="macro") for a, b in inner])
            if sc > bs: bs, best = sc, p
        chosen.append([str(best[0]), str(best[1])]); pred[te] = mk(best).fit(X[tr], y[tr]).predict(X[te])
        print(f"[{time.time()-T0:5.0f}s] {name} fold {k}: chose {best} inner F1 {bs:.3f}", flush=True)
    R[name] = dict(acc=float(accuracy_score(y, pred)), f1=float(f1_score(y, pred, average="macro")), chosen=chosen)
    json.dump(R, open("nested.json", "w")); print(name, R[name], flush=True)
run("GB base", XB, "gb"); run("GB ctx", XC, "gb")
print("DONE", flush=True)
