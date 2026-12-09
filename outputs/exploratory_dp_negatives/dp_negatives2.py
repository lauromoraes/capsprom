"""Exploratory round 2: source vs deepromoter vs dp_selfcomp negatives.

Train partition only, grouped folds. 13 prokaryotic datasets, 3 generation seeds,
GC-only / k-mer / positional features, plus a nonlinear model on k-mers.
Also: which window region carries the dp_selfcomp signal.
"""
import itertools, random, sys
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import matthews_corrcoef, roc_auc_score

B = "ACGT"
K = ["".join(p) for k in (1, 2, 3, 4) for p in itertools.product(B, repeat=k)]
kmer = lambda s: [sum(s[i:i + len(k)] == k for i in range(len(s) - len(k) + 1)) / (len(s) - len(k) + 1) for k in K]
onehot = lambda s: [c == b for c in s for b in B]
gc = lambda s: [(s.count("G") + s.count("C")) / len(s)]
FEATS = {"gc_only": gc, "kmer1-4": kmer, "onehot": onehot}


def dp_neg(s, rng, keep_idx=None, selfcomp=False, n_blocks=20, keep=8):
    edges = np.linspace(0, len(s), n_blocks + 1).astype(int)
    kept = set(keep_idx) if keep_idx is not None else set(rng.sample(range(n_blocks), keep))
    fill = s if selfcomp else B
    return "".join(s[a:b] if i in kept else "".join(rng.choice(fill) for _ in range(b - a))
                   for i, (a, b) in enumerate(zip(edges, edges[1:])))


def neg_sets(d, seed, keep_idx=None):
    rng = random.Random(seed)
    pos = d[d.label == 1]
    cols = ["sequence", "partition"]
    return pos, {
        "source": d[d.label == 0][cols],
        "deepromoter": pos.assign(sequence=[dp_neg(s, rng, keep_idx) for s in pos.sequence])[cols],
        "dp_selfcomp": pos.assign(sequence=[dp_neg(s, rng, keep_idx, True) for s in pos.sequence])[cols],
    }


def cv(pos, negs, feat, model="lr"):
    """Grouped CV, trained and evaluated on the same negative type."""
    x = pd.concat([pos[["sequence", "partition"]].assign(y=1), negs.assign(y=0)]).reset_index(drop=True)
    X = np.array([feat(s) for s in x.sequence], float)
    ys, ps = [], []
    for k in sorted(x.partition.unique()):
        te = (x.partition == k).values
        if x.y[te].nunique() < 2 or te.sum() == 0:
            continue
        m = (HistGradientBoostingClassifier(max_iter=150, random_state=0) if model == "gb"
             else LogisticRegression(max_iter=2000, class_weight="balanced"))
        m.fit(X[~te], x.y[~te])
        ps += list(m.predict_proba(X[te])[:, 1]); ys += list(x.y[te])
    ys, ps = np.array(ys), np.array(ps)
    return roc_auc_score(ys, ps), matthews_corrcoef(ys, ps > .5)


root = Path(sys.argv[1])
rows, gcrows = [], []
for ds in sorted(p.name for p in root.iterdir() if p.is_dir()):
    f = root / ds / "records.csv"
    if not f.exists():
        continue
    d = pd.read_csv(f)
    d = d[d.v3_partition == "train"].reset_index(drop=True)
    assert (d.v3_partition == "train").all(), "test partition must never be read"
    if d.label.nunique() < 2 or (d.label == 1).sum() < 60:
        print(f"skip {ds}: {len(d)} train rows", file=sys.stderr); continue
    for seed in (13, 29, 47):
        pos, negs = neg_sets(d, seed)
        for n, v in negs.items():
            gcrows.append(dict(dataset=ds, seed=seed, neg=n, gc=np.mean([gc(s)[0] for s in v.sequence])))
        for n, v in negs.items():
            for fname, fn in FEATS.items():
                a, m = cv(pos, v, fn)
                rows.append(dict(dataset=ds, seed=seed, neg=n, model=f"lr/{fname}", auroc=a, mcc=m))
            a, m = cv(pos, v, kmer, "gb")
            rows.append(dict(dataset=ds, seed=seed, neg=n, model="gb/kmer1-4", auroc=a, mcc=m))
    print(f"done {ds}", file=sys.stderr)

r = pd.DataFrame(rows)
r.to_csv(Path(sys.argv[2]) / "round2_raw.csv", index=False)
g = pd.DataFrame(gcrows)
pd.set_option("display.width", 200)
print("\n=== AUROC, mean over 13 datasets x 3 seeds (sd over datasets of the seed mean) ===")
per_ds = r.groupby(["model", "neg", "dataset"]).auroc.mean().reset_index()
print(per_ds.pivot_table(index="model", columns="neg", values="auroc", aggfunc=["mean", "std"]).round(3).to_string())
print("\n=== MCC, same ===")
pm = r.groupby(["model", "neg", "dataset"]).mcc.mean().reset_index()
print(pm.pivot_table(index="model", columns="neg", values="mcc", aggfunc=["mean", "std"]).round(3).to_string())
print("\n=== seed spread of AUROC (max-min over 3 seeds), mean over datasets ===")
sp = r.groupby(["model", "neg", "dataset"]).auroc.agg(lambda v: v.max() - v.min()).reset_index()
print(sp.pivot_table(index="model", columns="neg", values="auroc").round(3).to_string())
print("\n=== mean GC of each negative set (positives for reference) ===")
print(g.groupby("neg").gc.mean().round(3).to_string())
print("\n=== AUROC per dataset, lr/kmer1-4 ===")
print(r[r.model == "lr/kmer1-4"].pivot_table(index="dataset", columns="neg", values="auroc").round(3).to_string())
print("\n=== AUROC per dataset, gb/kmer1-4 ===")
print(r[r.model == "gb/kmer1-4"].pivot_table(index="dataset", columns="neg", values="auroc").round(3).to_string())

# Where does the dp_selfcomp signal sit: keep only the promoter region (-35/-10, blocks 5-8
# of 20 for an 81 nt window anchored at index 60) vs keep only the downstream end.
print("\n=== kept-block placement, E. coli, lr/onehot and lr/kmer1-4, seed 13 ===")
d = pd.read_csv(root / "cnnprom-prokaryotic-Ecoli" / "records.csv")
d = d[d.v3_partition == "train"].reset_index(drop=True)
out = []
for label, idx in [("random", None), ("promoter_core_kept", range(5, 13)), ("downstream_kept", range(12, 20))]:
    pos, negs = neg_sets(d, 13, idx)
    for n in ("deepromoter", "dp_selfcomp"):
        for fname in ("kmer1-4", "onehot"):
            a, m = cv(pos, negs[n], FEATS[fname])
            out.append(dict(kept=label, neg=n, model=fname, auroc=round(a, 3), mcc=round(m, 3)))
print(pd.DataFrame(out).pivot_table(index=["model", "kept"], columns="neg", values="auroc").to_string())
