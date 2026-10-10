import json, numpy as np, pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
import evaluate_trinetra as ev
df = ev.add_context(pd.read_csv("verified_disaster_dataset.csv"))
y = df.disaster_type.values.astype(int); z = df.risk.values.astype(int); g = df.source.values
XB, XC = df[ev.BASE].values, df[ev.BASE + ev.CTX].values
sp = list(StratifiedGroupKFold(5, shuffle=True, random_state=42).split(XB, y, g))
_, pb = ev.oof(lambda: ev.make_rf(False), XB, z, sp, proba=True)
_, pc = ev.oof(lambda: ev.make_rf(False), XC, z, sp, proba=True)
EV = {"Fani 2019": "Cyclone Fani", "Kerala 2018": "2018 Kerala Floods", "Wayanad 2024": "Wayanad Landslides", "Chamoli 2021": "Chamoli Disaster"}
out = {}
for k, key in EV.items():
    m = np.array([key in s for s in g]); assert m.sum() > 0, k
    out[k] = dict(base=[round(float(v), 3) for v in pb[m, 1]], ctx=[round(float(v), 3) for v in pc[m, 1]])
    print(k, m.sum(), round(np.mean(pb[m, 1]), 3), round(np.mean(pc[m, 1]), 3))
json.dump(out, open("timeline.json", "w"))
