import json, numpy as np, pandas as pd
import evaluate_trinetra as ev
df = ev.add_context(pd.read_csv("verified_disaster_dataset.csv"))
z = df.risk.values.astype(int); y = df.disaster_type.values.astype(int); g = df.source.values
O = np.load("oof.npz"); pb = O["pb"]
N = len(z); pi = z.mean(); R = {}
def scores(pred, prev=None):
    tp = ((pred == 1) & (z == 1)).sum(); fp = ((pred == 1) & (z == 0)).sum(); fn = ((pred == 0) & (z == 1)).sum(); tn = ((pred == 0) & (z == 0)).sum()
    tpr = tp / (tp + fn); fpr = fp / (fp + tn)
    out = dict(pod=float(tpr), fpr=float(fpr), acc=float((tp + tn) / N))
    for lab, p in [("corpus", pi), ("p1", 0.01)]:
        far = fpr * (1 - p) / (tpr * p + fpr * (1 - p)); csi = tpr * p / (p + fpr * (1 - p)); out[f"far_{lab}"] = float(far); out[f"csi_{lab}"] = float(csi)
    return out
# ---- rule baselines (no training needed)
rain3, rain24 = df.rain_3h.values, df.rain_24h.values
imd = ((rain24 >= 64.5) | (df.wind_speed.values >= 62) | (df.temperature.values >= 40) | (df.magnitude.values > 0)).astype(int)
imd_nomag = ((rain24 >= 64.5) | (df.wind_speed.values >= 62) | (df.temperature.values >= 40)).astype(int)
caine = ((rain3 / 3 >= 14.82 * 3 ** -0.39) | (rain24 / 24 >= 14.82 * 24 ** -0.39)).astype(int)
R["rules"] = {"imd_criteria": scores(imd), "imd_no_magnitude": scores(imd_nomag), "caine_id": scores(caine)}
R["rules"]["caine_id"]["thr_3h_mm_per_h"] = 14.82 * 3 ** -0.39; R["rules"]["caine_id"]["thr_24h_mm_per_h"] = 14.82 * 24 ** -0.39
# ---- RF at three alert levels, with 3-h persistence
def persist(p, t, k=3):
    flag = (p >= t).astype(int); out = np.zeros(N, int)
    for s in np.unique(g):
        m = np.where(g == s)[0]; f = flag[m]
        out[m] = [f[max(0, i - k + 1):i + 1].min() if i >= k - 1 else 0 for i in range(len(f))]
    return out
R["rf"] = {}
for t, nm in [(.25, "Yellow"), (.5, "Orange"), (.75, "Red")]:
    R["rf"][nm] = dict(plain=scores((pb >= t).astype(int)), persist3=scores(persist(pb, t)))
# ---- event-level POD / FAR / CSI (ERA5 events vs normal windows; flagged = at least half the hours at >=0.5)
srcs = np.unique(g); ev_src = [s for s in srcs if z[g == s].max() == 1 and not s.startswith("USGS")]; nm_src = [s for s in srcs if z[g == s].max() == 0]
flag = lambda s, t=.5: (pb[g == s] >= t).mean() >= 0.5
hit = sum(flag(s) for s in ev_src); fa = sum(flag(s) for s in nm_src)
R["event_level"] = dict(n_events=len(ev_src), hits=int(hit), n_normal=len(nm_src), false_alarm_windows=int(fa),
                        pod=hit / len(ev_src), far=fa / max(hit + fa, 1), csi=hit / (len(ev_src) + fa))
# ---- cost-ratio sensitivity
grid = np.round(np.arange(0.01, 1.0, 0.01), 2); ug, gi = np.unique(g, return_inverse=True)
FP = np.array([((pb >= t) & (z == 0)).sum() for t in grid]); FN = np.array([((pb < t) & (z == 1)).sum() for t in grid])
rows = []
for rho in [0.1, 0.2, 1 / 3, 0.5, 1, 2, 3, 5, 10]:
    c = FP + rho * FN; tmin = float(grid[c <= c.min() + 1e-9].mean()); rows.append(dict(rho=rho, t_theory=1 / (1 + rho), t_emp=tmin))
R["cost_sens"] = rows; R["cost_sens_mad"] = float(np.mean([abs(r["t_theory"] - r["t_emp"]) for r in rows]))
json.dump(R, open("verif.json", "w"), indent=1)
print(json.dumps(R["rules"], indent=0)[:900]); print(R["event_level"]); print([(round(r['rho'], 2), round(r['t_theory'], 2), r['t_emp']) for r in rows], R["cost_sens_mad"])
for nm in R["rf"]: print(nm, {k: round(v, 3) for k, v in R["rf"][nm]["plain"].items()}, {k: round(v, 3) for k, v in R["rf"][nm]["persist3"].items()})
