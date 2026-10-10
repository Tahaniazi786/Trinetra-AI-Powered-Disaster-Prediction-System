import json, subprocess, sys
import numpy as np, pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import accuracy_score, f1_score, recall_score
import evaluate_trinetra as ev
subprocess.run([sys.executable, "timeline.py"], check=True)
R = json.load(open("extra.json"))
df = ev.add_context(pd.read_csv("verified_disaster_dataset.csv"))
y = df.disaster_type.values.astype(int); z = df.risk.values.astype(int); g = df.source.values
XB, XC = df[ev.BASE].values, df[ev.BASE + ev.CTX].values
sp = list(StratifiedGroupKFold(5, shuffle=True, random_state=4).split(XB, y, g))
rf, _ = ev.oof(lambda: ev.make_rf(False), XB, z, sp, proba=False)
gb, _ = ev.oof(lambda: ev.make_gb(False), XB, y, sp, proba=False)
gc, _ = ev.oof(lambda: ev.make_gb(False), XC, y, sp, proba=False)
R["seeds"]["4"] = dict(rf_acc=float(accuracy_score(z, rf)), rf_rec=float(recall_score(z, rf)), gb_acc=float(accuracy_score(y, gb)),
    gb_f1=float(f1_score(y, gb, average="macro")), gbc_acc=float(accuracy_score(y, gc)), gbc_f1=float(f1_score(y, gc, average="macro")))
json.dump(R, open("extra.json", "w")); print("seed4", R["seeds"]["4"]); print("FINISHED")
