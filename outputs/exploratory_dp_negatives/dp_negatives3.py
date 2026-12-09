"""Exploratory round 3: cross-matrix over source / deepromoter / dp_selfcomp negatives.

Train on one negative type, evaluate on another, same grouped folds, same positives.
Source negatives are subsampled to one per positive so every condition has the same
class balance. Train partition only, 13 prokaryotic datasets, one seed (R-565: seed
spread of AUROC is at most 0.017).
"""
import itertools, random, sys
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import matthews_corrcoef, roc_auc_score

SEED = 13
B = "ACGT"
K = ["".join(p) for k in (1, 2, 3, 4) for p in itertools.product(B, repeat=k)]
kmer = lambda s: [sum(s[i:i + len(k)] == k for i in range(len(s) - len(k) + 1)) / (len(s) - len(k) + 1) for k in K]
onehot = lambda s: [c == b for c in s for b in B]
gc = lambda s: [(s.count("G") + s.count("C")) / len(s)]
FEATS = {"gc_only": gc, "kmer1-4": kmer, "onehot": onehot}


def dp_neg(s, rng, selfcomp, n_blocks=20, keep=8):
    edges = np.linspace(0, len(s), n_blocks + 1).astype(int)
    kept = set(rng.sample(range(n_blocks), keep))
    fill = s if selfcomp else B
    return "".join(s[a:b] if i in kept else "".join(rng.choice(fill) for _ in range(b - a))
                   for i, (a, b) in enumerate(zip(edges, edges[1:])))


def build(d):
    """Positives, and one negative frame per condition, all with one negative per positive."""
    rng = random.Random(SEED)
    pos = d[d.label == 1][["sequence", "partition"]]
    src = d[d.label == 0][["sequence", "partition"]]
    # keep the source panel at 1:1 per fold, so balance never differs between conditions
    # a fold with fewer source negatives than positives cannot reach 1:1; cap, never pad
    src = pd.concat([g.sample(min(len(g), (pos.partition == k).sum()), random_state=SEED)
                     for k, g in src.groupby("partition")])
    return pos, {
        "source": src,
        "deepromoter": pos.assign(sequence=[dp_neg(s, rng, False) for s in pos.sequence]),
        "dp_selfcomp": pos.assign(sequence=[dp_neg(s, rng, True) for s in pos.sequence]),
    }


def frame(pos, negs):
    return pd.concat([pos.assign(y=1), negs.assign(y=0)]).reset_index(drop=True)


def cross_cv(pos, neg_tr, neg_te, feat, model):
    tr_all, te_all = frame(pos, neg_tr), frame(pos, neg_te)
    Xtr = np.array([feat(s) for s in tr_all.sequence], float)
    Xte = np.array([feat(s) for s in te_all.sequence], float)
    ys, ps = [], []
    for k in sorted(pos.partition.unique()):
        tr = (tr_all.partition != k).values
        te = (te_all.partition == k).values
        if te.sum() == 0 or te_all.y[te].nunique() < 2 or tr_all.y[tr].nunique() < 2:
            continue
        m = (HistGradientBoostingClassifier(max_iter=150, random_state=0) if model == "gb"
             else LogisticRegression(max_iter=2000, class_weight="balanced"))
        m.fit(Xtr[tr], tr_all.y[tr])
        ps += list(m.predict_proba(Xte[te])[:, 1]); ys += list(te_all.y[te])
    ys, ps = np.array(ys), np.array(ps)
    return roc_auc_score(ys, ps), matthews_corrcoef(ys, ps > .5)


root, outdir = Path(sys.argv[1]), Path(sys.argv[2])
rows = []
for ds in sorted(p.name for p in root.iterdir() if p.is_dir()):
    f = root / ds / "records.csv"
    if not f.exists():
        continue
    d = pd.read_csv(f)
    d = d[d.v3_partition == "train"].reset_index(drop=True)
    assert (d.v3_partition == "train").all(), "test partition must never be read"
    if d.label.nunique() < 2 or (d.label == 1).sum() < 60:
        print(f"skip {ds}", file=sys.stderr); continue
    pos, negs = build(d)
    assert all(len(v) <= len(pos) + 2 for v in negs.values()), "no condition may exceed 1:1"
    print(f"{ds} pos={len(pos)} " + " ".join(f"{n}={len(v)}" for n, v in negs.items()), file=sys.stderr, flush=True)
    for a, b in itertools.product(negs, negs):
        for fname, fn in FEATS.items():
            au, mc = cross_cv(pos, negs[a], negs[b], fn, "lr")
            rows.append(dict(dataset=ds, train_neg=a, eval_neg=b, model=f"lr/{fname}", auroc=au, mcc=mc))
        au, mc = cross_cv(pos, negs[a], negs[b], kmer, "gb")
        rows.append(dict(dataset=ds, train_neg=a, eval_neg=b, model="gb/kmer1-4", auroc=au, mcc=mc))
    print(f"done {ds}", file=sys.stderr, flush=True)

r = pd.DataFrame(rows)
r.to_csv(outdir / "round3_cross.csv", index=False)
pd.set_option("display.width", 250)
for metric in ("auroc", "mcc"):
    print(f"\n=== {metric.upper()}, mean over the 13 datasets ===")
    print(r.pivot_table(index=["model", "train_neg"], columns="eval_neg", values=metric).round(3).to_string())
    print(f"--- sd over datasets ---")
    print(r.pivot_table(index=["model", "train_neg"], columns="eval_neg", values=metric, aggfunc="std").round(3).to_string())
print("\n=== AUROC per dataset, gb/kmer1-4 ===")
print(r[r.model == "gb/kmer1-4"].pivot_table(index=["dataset"], columns=["train_neg", "eval_neg"], values="auroc").round(3).to_string())
print("\n=== cost of the mismatch: AUROC(train A, eval B) - AUROC(train B, eval B), mean over datasets ===")
diag = r[r.train_neg == r.eval_neg].set_index(["model", "dataset", "eval_neg"]).auroc
off = r[r.train_neg != r.eval_neg].set_index(["model", "dataset", "eval_neg"])
print((off.auroc - diag).groupby([off.index.get_level_values("model"), off.train_neg,
                                  off.index.get_level_values("eval_neg")]).mean().round(3).to_string())
