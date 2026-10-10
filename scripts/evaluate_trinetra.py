#!/usr/bin/env python3
"""
evaluate_trinetra.py -- produces every result table/figure-data used in trinetra_paper.tex
for the real dataset ml/verified_disaster_dataset.csv.

    python evaluate_trinetra.py --csv ml/verified_disaster_dataset.csv --out results
    python evaluate_trinetra.py --csv ... --fast        # smoke test only (small models)

Key design: each CSV row is one ERA5 hour (or USGS record) and the `source` column names
the event / city-season block it belongs to (94 blocks, one class each). A random row split
therefore puts neighbouring hours of the same event in train and test. The script reports
(a) the repository protocol (random 80:20 hold-out), (b) random 5-fold CV and
(c) event-grouped 5-fold CV (StratifiedGroupKFold on `source`), where an event is never
seen in training when it is tested.
"""
import argparse, json, os, time, warnings
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, brier_score_loss, confusion_matrix,
                             f1_score, roc_auc_score, average_precision_score)
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold, train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from sklearn.inspection import permutation_importance

warnings.filterwarnings("ignore")
SEED = 42
BASE = ["rainfall", "humidity", "temperature", "pressure", "wind_speed", "magnitude", "time"]
CTX = ["rain_3h", "rain_24h", "dp_6h", "wind_max_6h", "hum_mean_6h", "dT_24h"]
CLASSES = ["Normal", "Flood", "Cyclone", "Landslide", "Earthquake", "Drought"]
NO_EQ = [0, 1, 2, 3, 5]
FLAGSHIP = ["2018 Kerala Floods", "2022 Assam Floods", "Cyclone Fani", "Cyclone Amphan",
            "Chamoli", "Wayanad", "Marathwada Drought", "2024 North India Severe Heatwave"]


# ------------------------------------------------------------------ helpers
def f(x, d=3):
    return f"{x:.{d}f}"


def tex_escape(s):
    return s.replace("&", "\\&").replace("_", "\\_").replace("%", "\\%")


def write(path, text):
    with open(path, "w") as fh:
        fh.write(text)
    print("wrote", path, flush=True)


def tabular(header, rows, align=None):
    align = align or ("l" + "c" * (len(header) - 1))
    out = [r"\begin{tabular}{" + align + "}", r"\toprule", " & ".join(header) + r" \\", r"\midrule"]
    out += [" & ".join(str(c) for c in r) + r" \\" for r in rows]
    out += [r"\bottomrule", r"\end{tabular}"]
    return "\n".join(out) + "\n"


def make_rf(fast):
    return RandomForestClassifier(n_estimators=40 if fast else 300, max_depth=12, min_samples_split=4,
                                  min_samples_leaf=2, class_weight="balanced", random_state=SEED, n_jobs=-1)


def make_rf6(fast):
    return RandomForestClassifier(n_estimators=40 if fast else 300, max_depth=12, min_samples_split=4,
                                  min_samples_leaf=2, random_state=SEED, n_jobs=-1)


def make_gb(fast):
    return GradientBoostingClassifier(n_estimators=30 if fast else 250, max_depth=8, learning_rate=0.08,
                                      min_samples_split=4, min_samples_leaf=2, random_state=SEED)


def add_context(df):
    """Causal temporal-context features computed inside each event block (hours are consecutive)."""
    out = df.copy()
    g = out.groupby("source", sort=False)
    out["rain_3h"] = g["rainfall"].transform(lambda s: s.rolling(3, min_periods=1).sum())
    out["rain_24h"] = g["rainfall"].transform(lambda s: s.rolling(24, min_periods=1).sum())
    out["dp_6h"] = g["pressure"].transform(lambda s: s.diff(6).fillna(0.0))
    out["wind_max_6h"] = g["wind_speed"].transform(lambda s: s.rolling(6, min_periods=1).max())
    out["hum_mean_6h"] = g["humidity"].transform(lambda s: s.rolling(6, min_periods=1).mean())
    out["dT_24h"] = g["temperature"].transform(lambda s: s.diff(24).fillna(0.0))
    return out


def conf_metrics(C):
    """accuracy, per-class P/R/F1, macro-F1 from a confusion matrix (rows true, cols pred)."""
    C = np.asarray(C, float)
    tp = np.diag(C)
    P = np.divide(tp, C.sum(0), out=np.zeros_like(tp), where=C.sum(0) > 0)
    R = np.divide(tp, C.sum(1), out=np.zeros_like(tp), where=C.sum(1) > 0)
    F = np.divide(2 * P * R, P + R, out=np.zeros_like(tp), where=(P + R) > 0)
    return tp.sum() / C.sum(), P, R, F, F.mean()


def cluster_boot(y, p, groups, K, n_boot=2000, seed=0):
    """95% cluster-bootstrap CIs (resampling events): acc, macro-F1, macro-F1 w/o EQ, hazard recall."""
    ug = np.unique(groups)
    confs = np.stack([confusion_matrix(y[groups == u], p[groups == u], labels=list(range(K))) for u in ug])
    rng = np.random.default_rng(seed)
    res = []
    for _ in range(n_boot):
        C = confs[rng.integers(0, len(ug), len(ug))].sum(0)
        a, P, R, F, mf = conf_metrics(C)
        res.append((a, mf, F[NO_EQ].mean() if K == 6 else np.nan, R[1] if K == 2 else np.nan))
    res = np.array(res)
    return np.nanpercentile(res, 2.5, axis=0), np.nanpercentile(res, 97.5, axis=0)


def oof(make, X, y, splits, proba=True):
    n = len(y)
    pred = np.zeros(n, int)
    prob = None
    for tr, te in splits:
        m = make().fit(X[tr], y[tr])
        pred[te] = m.predict(X[te])
        if proba:
            pp = m.predict_proba(X[te])
            if prob is None:
                prob = np.zeros((n, pp.shape[1]))
            prob[te] = pp
    return pred, prob


def ece_score(p, z, bins=10):
    b = np.clip((p * bins).astype(int), 0, bins - 1)
    e = 0.0
    for k in range(bins):
        m = b == k
        if m.any():
            e += m.mean() * abs(z[m].mean() - p[m].mean())
    return e


def rel_curve(p, z, bins=10):
    b = np.clip((p * bins).astype(int), 0, bins - 1)
    rows = [(p[b == k].mean(), z[b == k].mean()) for k in range(bins) if (b == k).any()]
    return pd.DataFrame(rows, columns=["mean_pred", "frac_pos"])


def cost_curve(p, z, r, ts):
    out = []
    for t in ts:
        pr = p >= t
        fp = int((pr & (z == 0)).sum())
        fn = int((~pr & (z == 1)).sum())
        out.append((fp + r * fn) / len(z))
    return np.array(out)


# --------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default="results")
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    O = lambda n: os.path.join(a.out, n)
    fast = a.fast
    t_start = time.time()

    df = add_context(pd.read_csv(a.csv))
    y = df["disaster_type"].values.astype(int)
    z = df["risk"].values.astype(int)
    g = df["source"].values
    XB, XC = df[BASE].values, df[BASE + CTX].values
    N = len(df)
    S = {"N": N, "n_sources": int(df.source.nunique()), "class_counts": {CLASSES[k]: int((y == k).sum()) for k in range(6)}}
    S["mean_rows_per_source"] = float(df.groupby("source").size().mean())
    S["n_events_by_class"] = {CLASSES[k]: int(df[df.disaster_type == k].source.nunique()) for k in range(6)}

    # ---- splits
    tr, te = train_test_split(np.arange(N), test_size=0.2, stratify=y, random_state=SEED)
    sp_rand = list(StratifiedKFold(5, shuffle=True, random_state=SEED).split(XB, y))
    sp_grp = list(StratifiedGroupKFold(5, shuffle=True, random_state=SEED).split(XB, y, g))
    S["test_rows_with_source_in_train"] = float(np.mean(np.isin(g[te], g[tr])))
    S["dup_rows"] = int(pd.DataFrame(np.round(XB, 4)).duplicated().sum())
    trk = set(map(tuple, np.round(XB[tr], 4)))
    S["dup_test_in_train"] = int(sum(tuple(r) in trk for r in np.round(XB[te], 4)))

    # ---- (a) repository protocol: random 80:20 hold-out
    print("[a] hold-out", flush=True)
    rf_h = make_rf(fast).fit(XB[tr], z[tr])
    gb_h = make_gb(fast).fit(XB[tr], y[tr])
    ph = rf_h.predict_proba(XB[te])[:, 1]
    zh, yh = (ph >= 0.5).astype(int), gb_h.predict(XB[te])
    C2h = confusion_matrix(z[te], zh, labels=[0, 1])
    C6h = confusion_matrix(y[te], yh, labels=list(range(6)))
    S["holdout"] = {"rf_acc": float(accuracy_score(z[te], zh)), "gb_acc": float(accuracy_score(y[te], yh)),
                    "n_test": int(len(te)), "rf_err": int((z[te] != zh).sum()), "gb_err": int((y[te] != yh).sum())}

    # ---- (b) random 5-fold OOF and (c) event-grouped 5-fold OOF, base features
    print("[b] random CV", flush=True)
    zr, _ = oof(lambda: make_rf(fast), XB, z, sp_rand, proba=False)
    yr, _ = oof(lambda: make_gb(fast), XB, y, sp_rand, proba=False)
    print("[c] grouped CV", flush=True)
    zg, pg = oof(lambda: make_rf(fast), XB, z, sp_grp)
    yg, _ = oof(lambda: make_gb(fast), XB, y, sp_grp, proba=False)
    pg1 = pg[:, 1]

    def line(zp, yp, C2=None, C6=None):
        C2 = confusion_matrix(z, zp, labels=[0, 1]) if C2 is None else C2
        C6 = confusion_matrix(y, yp, labels=list(range(6))) if C6 is None else C6
        a2, P2, R2, F2, _ = conf_metrics(C2)
        a6, P6, R6, F6, mf = conf_metrics(C6)
        return [f(a2), f(R2[1]), f(a6), f(mf), f(F6[NO_EQ].mean())], dict(
            rf_acc=a2, rf_haz_recall=R2[1], gb_acc=a6, gb_macro_f1=mf, gb_macro_f1_noeq=F6[NO_EQ].mean())

    r_h, d_h = line(zh, yh, C2h, C6h)
    r_r, d_r = line(zr, yr)
    r_g, d_g = line(zg, yg)
    lo2, hi2 = cluster_boot(z, zg, g, 2)
    lo6, hi6 = cluster_boot(y, yg, g, 6)
    ci = lambda lo, hi, i: f"[{lo[i]:.3f}, {hi[i]:.3f}]"
    r_ci = [ci(lo2, hi2, 0), ci(lo2, hi2, 3), ci(lo6, hi6, 0), ci(lo6, hi6, 1), ci(lo6, hi6, 2)]
    rows = [["Random 80:20 hold-out (repo)"] + r_h, ["Random 5-fold CV"] + r_r,
            ["Event-grouped 5-fold CV"] + r_g, ["\\quad 95\\% cluster-bootstrap CI"] + r_ci]
    write(O("headline.tex"), tabular(["Protocol", "RF acc", "RF haz.\\ rec.", "GB acc", "GB mF1",
                                      "GB mF1 (no EQ)"], rows, "lccccc"))
    S["headline"] = {"holdout": d_h, "random_cv": d_r, "grouped_cv": d_g,
                     "grouped_ci_lo": dict(zip(["rf_acc", "gb_acc", "gb_macro_f1", "gb_macro_f1_noeq", "rf_haz_recall"], [lo2[0], lo6[0], lo6[1], lo6[2], lo2[3]])),
                     "grouped_ci_hi": dict(zip(["rf_acc", "gb_acc", "gb_macro_f1", "gb_macro_f1_noeq", "rf_haz_recall"], [hi2[0], hi6[0], hi6[1], hi6[2], hi2[3]]))}

    # ---- per-class (random hold-out vs grouped OOF)
    C6g = confusion_matrix(y, yg, labels=list(range(6)))
    C2g = confusion_matrix(z, zg, labels=[0, 1])
    _, Ph, Rh, Fh, _ = conf_metrics(C6h)
    _, Pg, Rg, Fg, _ = conf_metrics(C6g)
    _, P2h, R2h, F2h, _ = conf_metrics(C2h)
    _, P2g, R2g, F2g, _ = conf_metrics(C2g)
    rows = [[CLASSES[k], f(Ph[k]), f(Rh[k]), f(Fh[k]), f(Pg[k]), f(Rg[k]), f(Fg[k]), int(C6g[k].sum())] for k in range(6)]
    for k, nm in enumerate(["No risk (RF)", "Risk (RF)"]):
        rows.append([nm, f(P2h[k]), f(R2h[k]), f(F2h[k]), f(P2g[k]), f(R2g[k]), f(F2g[k]), int(C2g[k].sum())])
    write(O("perclass.tex"), tabular(["Class", "P", "R", "F1", "P", "R", "F1", "Support"], rows, "lccccccc"))
    write(O("confusion.tex"), tabular(["True$\\backslash$Pred"] + [c[:4] + "." for c in CLASSES],
                                      [[CLASSES[i]] + [int(v) for v in C6g[i]] for i in range(6)], "l" + "r" * 6))
    S["perclass_grouped"] = {CLASSES[k]: {"P": Pg[k], "R": Rg[k], "F1": Fg[k]} for k in range(6)}
    S["perclass_holdout"] = {CLASSES[k]: {"P": Ph[k], "R": Rh[k], "F1": Fh[k]} for k in range(6)}
    S["rf_holdout_binary"] = {"P": list(P2h), "R": list(R2h), "F1": list(F2h)}
    S["gb_holdout_macro"] = {"P": float(Ph.mean()), "R": float(Rh.mean()), "F1": float(Fh.mean())}
    write(O("dupcheck.tex"),
          f"The corpus has {S['dup_rows']:,} duplicate feature rows, but {100 * S['test_rows_with_source_in_train']:.0f}\\% of the "
          f"random hold-out test rows come from an event block that also appears in the training split.\n")

    # ---- baselines: random vs grouped
    print("[d] baselines", flush=True)
    from xgboost import XGBClassifier
    from lightgbm import LGBMClassifier
    models = {
        "Logistic Regression": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000)),
        "SVM (RBF)": lambda: make_pipeline(StandardScaler(), SVC()),
        "k-NN (k=5)": lambda: make_pipeline(StandardScaler(), KNeighborsClassifier()),
        "Decision Tree": lambda: DecisionTreeClassifier(random_state=SEED),
        "MLP (64-32)": lambda: make_pipeline(StandardScaler(), MLPClassifier((64, 32), max_iter=300, random_state=SEED)),
        "Random Forest (6-class)": lambda: make_rf6(fast),
        "XGBoost": lambda: XGBClassifier(n_estimators=30 if fast else 250, max_depth=8, learning_rate=0.08,
                                         random_state=SEED, n_jobs=1, eval_metric="mlogloss"),
        "LightGBM": lambda: LGBMClassifier(n_estimators=30 if fast else 250, learning_rate=0.08,
                                           random_state=SEED, verbose=-1, n_jobs=1),
    }
    rows, bl = [], {}
    for nm, mk in models.items():
        t0 = time.time()
        pr_, _ = oof(mk, XB, y, sp_rand, proba=False)
        pg_, _ = oof(mk, XB, y, sp_grp, proba=False)
        a1, f1r = accuracy_score(y, pr_), f1_score(y, pr_, average="macro")
        a2, f1g = accuracy_score(y, pg_), f1_score(y, pg_, average="macro")
        rows.append([nm, f(a1), f(f1r), f(a2), f(f1g)])
        bl[nm] = dict(rand_acc=a1, rand_f1=f1r, grp_acc=a2, grp_f1=f1g)
        print(f"   {nm}: {time.time() - t0:.0f}s", flush=True)
    a1, f1r = accuracy_score(y, yr), f1_score(y, yr, average="macro")
    a2, f1g = accuracy_score(y, yg), f1_score(y, yg, average="macro")
    rows.append(["Gradient Boosting (ours)", f(a1), f(f1r), f(a2), f(f1g)])
    bl["Gradient Boosting (ours)"] = dict(rand_acc=a1, rand_f1=f1r, grp_acc=a2, grp_f1=f1g)
    write(O("baselines.tex"), tabular(["Model", "Acc (rand.)", "F1 (rand.)", "Acc (event)", "F1 (event)"], rows, "lcccc"))
    S["baselines"] = bl

    # ---- ablation (RF binary, event-grouped) + context features
    print("[e] ablation / context", flush=True)

    def grp_rf(cols, Xs):
        zp, _ = oof(lambda: make_rf(fast), Xs[:, cols], z, sp_grp, proba=False)
        a_, _, R_, F_, _ = conf_metrics(confusion_matrix(z, zp, labels=[0, 1]))
        return a_, R_[1], F_[1]
    rows, ab = [], {}
    a0, r0, f0 = grp_rf(list(range(7)), XB)
    rows.append(["All 7 base features", f(a0), f(r0), "--"])
    ab["all"] = (a0, r0, f0)
    for j, nm in enumerate(BASE):
        a_, r_, f_ = grp_rf([k for k in range(7) if k != j], XB)
        rows.append([f"w/o {tex_escape(nm)}", f(a_), f(r_), f"{a_ - a0:+.3f}"])
        ab["no_" + nm] = (a_, r_, f_)
    a_, r_, f_ = grp_rf(list(range(13)), XC)
    rows.append(["Base + 6 context features", f(a_), f(r_), f"{a_ - a0:+.3f}"])
    ab["ctx"] = (a_, r_, f_)
    write(O("ablation.tex"), tabular(["Feature set (RF, event CV)", "Acc", "Haz.\\ rec.", "$\\Delta$Acc"], rows, "lccc"))
    S["ablation"] = ab

    zc, pc = oof(lambda: make_rf(fast), XC, z, sp_grp)
    yc, _ = oof(lambda: make_gb(fast), XC, y, sp_grp, proba=False)
    r_c, d_c = line(zc, yc)
    lo2c, hi2c = cluster_boot(z, zc, g, 2)
    lo6c, hi6c = cluster_boot(y, yc, g, 6)
    r_cci = [ci(lo2c, hi2c, 0), ci(lo2c, hi2c, 3), ci(lo6c, hi6c, 0), ci(lo6c, hi6c, 1), ci(lo6c, hi6c, 2)]
    rows = [["Base (7 features)"] + r_g, ["Base + context (13 features)"] + r_c, ["\\quad 95\\% CI (context)"] + r_cci]
    write(O("context.tex"), tabular(["Event-grouped CV", "RF acc", "RF haz.\\ rec.", "GB acc", "GB mF1", "GB mF1 (no EQ)"], rows, "lccccc"))
    S["context"] = {"metrics": d_c,
                    "ci_lo": dict(zip(["rf_acc", "gb_acc", "gb_f1", "gb_f1_noeq", "rf_rec"], [lo2c[0], lo6c[0], lo6c[1], lo6c[2], lo2c[3]])),
                    "ci_hi": dict(zip(["rf_acc", "gb_acc", "gb_f1", "gb_f1_noeq", "rf_rec"], [hi2c[0], hi6c[0], hi6c[1], hi6c[2], hi2c[3]]))}
    C6c = confusion_matrix(y, yc, labels=list(range(6)))
    _, Pc, Rc, Fc, _ = conf_metrics(C6c)
    S["perclass_context"] = {CLASSES[k]: {"P": Pc[k], "R": Rc[k], "F1": Fc[k]} for k in range(6)}
    write(O("confusion_ctx.tex"), tabular(["True$\\backslash$Pred"] + [c[:4] + "." for c in CLASSES],
                                          [[CLASSES[i]] + [int(v) for v in C6c[i]] for i in range(6)], "l" + "r" * 6))

    # ---- event-level backtest from out-of-fold predictions
    ev = []
    for src, sub in df.groupby("source", sort=False):
        k = int(sub.disaster_type.iloc[0])
        if k in (0, 4):
            continue
        idx = sub.index.values
        ev.append(dict(event=src.replace("ERA5 - ", ""), cls=CLASSES[k], hours=len(idx),
                       rf_flag=float(np.mean(zg[idx] == 1)), rfc_flag=float(np.mean(zc[idx] == 1)),
                       gb_ok=float(np.mean(yg[idx] == k)), gbc_ok=float(np.mean(yc[idx] == k))))
    E = pd.DataFrame(ev)
    E.to_csv(O("events_all.csv"), index=False)
    sel = pd.concat([E[E.event.str.contains(s, regex=False)] for s in FLAGSHIP]).drop_duplicates("event")
    rows = [[tex_escape(r.event), r.cls, r.hours, f"{100 * r.rf_flag:.0f}", f"{100 * r.rfc_flag:.0f}",
             f"{100 * r.gb_ok:.0f}", f"{100 * r.gbc_ok:.0f}"] for r in sel.itertuples()]
    det = lambda c: int((E[c] >= 0.5).sum())
    rows.append(["\\textit{Events detected ($\\ge$50\\% of hours)}", "", len(E), f"{det('rf_flag')}/{len(E)}",
                 f"{det('rfc_flag')}/{len(E)}", f"{det('gb_ok')}/{len(E)}", f"{det('gbc_ok')}/{len(E)}"])
    write(O("events.tex"), tabular(["Event", "Class", "Hours", "RF", "RF+c", "GB", "GB+c"], rows, "llrrrrr"))
    S["events"] = {"n": len(E), "det_rf": det("rf_flag"), "det_rf_ctx": det("rfc_flag"),
                   "det_gb": det("gb_ok"), "det_gb_ctx": det("gbc_ok"),
                   "by_class": E.groupby("cls")[["rf_flag", "rfc_flag", "gb_ok", "gbc_ok"]].mean().round(3).to_dict()}

    # ---- calibration (nested isotonic) and cost analysis
    print("[f] calibration", flush=True)
    pcal = np.zeros(N)
    for trn, tst in sp_grp:
        inner = StratifiedGroupKFold(3, shuffle=True, random_state=SEED).split(XB[trn], y[trn], g[trn])
        oo = np.zeros(len(trn))
        for a_, b_ in inner:
            oo[b_] = make_rf(fast).fit(XB[trn][a_], z[trn][a_]).predict_proba(XB[trn][b_])[:, 1]
        iso = IsotonicRegression(out_of_bounds="clip").fit(oo, z[trn])
        pcal[tst] = iso.predict(pg1[tst])

    def cal_row(p, zz, nm):
        return [nm, f(brier_score_loss(zz, p), 4), f(ece_score(p, zz), 4), f(roc_auc_score(zz, p), 4), f(average_precision_score(zz, p), 4)]
    rows = [cal_row(ph, z[te], "Random hold-out"), cal_row(pg1, z, "Event CV, raw"), cal_row(pcal, z, "Event CV, isotonic")]
    write(O("calibration.tex"), tabular(["Setting", "Brier", "ECE", "ROC-AUC", "PR-AUC"], rows, "lcccc"))
    S["calibration"] = {r[0]: r[1:] for r in rows}
    rel_curve(ph, z[te]).to_csv(O("rel_random.csv"), index=False)
    rel_curve(pg1, z).to_csv(O("rel_group.csv"), index=False)
    rel_curve(pcal, z).to_csv(O("rel_cal.csv"), index=False)

    ts = np.linspace(0, 1, 101)
    cc, rows = pd.DataFrame({"t": ts}), []
    for key, r in {"r3": 3.0, "r1": 1.0, "r033": 1.0 / 3.0}.items():
        outs = []
        for nm, (p_, zz) in {"rand": (ph, z[te]), "raw": (pg1, z), "cal": (pcal, z)}.items():
            c = cost_curve(p_, zz, r, ts)
            if nm != "rand":
                cc[f"{nm}_{key}"] = c
            ok = np.where(c <= c.min() + 1e-12)[0]
            outs.append(f"[{ts[ok[0]]:.2f}, {ts[ok[-1]]:.2f}]")
        rows.append([f"{r:.2f}", f"{1.0 / (1.0 + r):.2f}"] + outs)
    cc.to_csv(O("costcurve.csv"), index=False)
    write(O("costmin.tex"), tabular(["$C_{FN}/C_{FP}$", "$t^*$", "Random", "Event raw", "Event iso."], rows, "ccccc"))
    S["costmin"] = rows
    rows = []
    for lo_, hi_, nm in [(0, .25, "Green"), (.25, .5, "Yellow"), (.5, .75, "Orange"), (.75, 1.0001, "Red")]:
        cells = [nm]
        for p_ in (pg1, pcal):
            m = (p_ >= lo_) & (p_ < hi_)
            cells += [int(m.sum()), f(z[m].mean(), 3) if m.any() else "--"]
        rows.append(cells)
    write(O("bands.tex"), tabular(["Level", "$n$ raw", "Obs.", "$n$ iso.", "Obs."], rows, "lcccc"))
    S["bands"] = rows

    # ---- importance
    print("[g] importance / latency", flush=True)
    mdi = rf_h.feature_importances_
    pim = np.zeros(7)
    for trn, tst in sp_grp:
        m = make_rf(fast).fit(XB[trn], z[trn])
        pim += permutation_importance(m, XB[tst], z[tst], n_repeats=5, random_state=SEED, scoring="accuracy").importances_mean / 5
    rows = [[tex_escape(BASE[j]), f(100 * mdi[j], 2), f(pim[j], 4)] for j in range(7)]
    write(O("importance.tex"), tabular(["Feature", "MDI (\\%)", "Perm. (event CV)"], rows, "lcc"))
    S["mdi_rf"] = {BASE[j]: float(100 * mdi[j]) for j in range(7)}
    S["perm_group"] = {BASE[j]: float(pim[j]) for j in range(7)}

    # ---- latency (single record, local)
    rng = np.random.default_rng(SEED)
    smp = XB[te][rng.integers(0, len(te), 1000)]

    def lat(fn):
        ts_ = []
        for r in smp:
            t0 = time.perf_counter(); fn(r.reshape(1, -1)); ts_.append((time.perf_counter() - t0) * 1e3)
        return np.percentile(ts_, 50), np.percentile(ts_, 95), np.mean(ts_)
    lr, lg = lat(rf_h.predict_proba), lat(gb_h.predict_proba)
    rows = [["RF"] + [f(v, 2) for v in lr], ["GB"] + [f(v, 2) for v in lg], ["Both"] + [f(p + q, 2) for p, q in zip(lr, lg)]]
    write(O("latency.tex"), tabular(["Model", "p50", "p95", "mean"], rows, "lccc"))
    S["latency_ms"] = {"rf": list(lr), "gb": list(lg)}
    S["runtime_s"] = time.time() - t_start

    def clean(o):
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, (np.floating, np.integer)):
            return float(o)
        return o
    with open(O("summary.json"), "w") as fh:
        json.dump(clean(S), fh, indent=2)
    print("DONE in %.0fs" % S["runtime_s"], flush=True)
    if fast:
        print("!! --fast: not valid for the paper")


if __name__ == "__main__":
    main()
