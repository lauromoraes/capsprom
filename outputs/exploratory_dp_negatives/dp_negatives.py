"""Exploratory: DeePromoter-style substitution negatives vs source and shuffle negatives.

Uses only the train partition of grouped build v3 (CNNProm E. coli), grouped folds train:k.
The test partition is never read.
"""
import itertools, random, sys
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import matthews_corrcoef, roc_auc_score

d = pd.read_csv(sys.argv[1])
d = d[d.v3_partition == "train"].reset_index(drop=True)
assert (d.v3_partition == "train").all()
rng = random.Random(13)
B = "ACGT"

def dp_neg(s, n_blocks=20, keep=8, fill=B):
    # DeePromoter (2019): split into blocks, keep 40% from the positive, randomize the rest
    edges = np.linspace(0, len(s), n_blocks + 1).astype(int)
    kept = set(rng.sample(range(n_blocks), keep))
    return "".join(s[a:b] if i in kept else "".join(rng.choice(fill if fill else s) for _ in range(b - a))
                   for i, (a, b) in enumerate(zip(edges, edges[1:])))

def dinuc_shuffle(s):
    # shortcut: random Eulerian walk without uniformity guarantee (Altschul-Erickson not used); fine for a smoke test
    for _ in range(100):
        edges = {}
        for a, b in zip(s, s[1:]):
            edges.setdefault(a, []).append(b)
        for v in edges.values(): rng.shuffle(v)
        out, cur = [s[0]], s[0]
        idx = {k: 0 for k in edges}
        while cur in edges and idx[cur] < len(edges[cur]):
            nxt = edges[cur][idx[cur]]; idx[cur] += 1; out.append(nxt); cur = nxt
        if len(out) == len(s): return "".join(out)
    return s

pos = d[d.label == 1].copy()
neg_sets = {
    "source": d[d.label == 0][["sequence", "partition"]],
    "deepromoter": pos.assign(sequence=pos.sequence.map(dp_neg))[["sequence", "partition"]],
    "dp_selfcomp": pos.assign(sequence=pos.sequence.map(lambda s: dp_neg(s, fill=None)))[["sequence", "partition"]],
    "dinuc_shuffle": pos.assign(sequence=pos.sequence.map(dinuc_shuffle))[["sequence", "partition"]],
}
K = ["".join(p) for k in (1, 2, 3, 4) for p in itertools.product(B, repeat=k)]
def kmer(s): return [sum(s[i:i + len(k)] == k for i in range(len(s) - len(k) + 1)) / (len(s) - len(k) + 1) for k in K]
def onehot(s): return [c == b for c in s for b in B]
def gc(s): return [(s.count("G") + s.count("C")) / len(s)]
feats = {"gc_only": gc, "kmer1-4": kmer, "onehot_positional": onehot}

def frame(negs):
    x = pd.concat([pos[["sequence", "partition"]].assign(y=1), negs.assign(y=0)])
    return x.reset_index(drop=True)

folds = sorted(d.partition.unique())
rows = []
for tr_name, te_name in itertools.product(neg_sets, neg_sets):
    for fname, f in feats.items():
        ys, ps = [], []
        for k in folds:
            tr, te = frame(neg_sets[tr_name]), frame(neg_sets[te_name])
            tr, te = tr[tr.partition != k], te[te.partition == k]
            m = LogisticRegression(max_iter=2000, C=1.0, class_weight="balanced")
            m.fit(np.array([f(s) for s in tr.sequence], float), tr.y)
            ps += list(m.predict_proba(np.array([f(s) for s in te.sequence], float))[:, 1]); ys += list(te.y)
        ys, ps = np.array(ys), np.array(ps)
        rows.append(dict(train_neg=tr_name, eval_neg=te_name, features=fname,
                         auroc=round(roc_auc_score(ys, ps), 3), mcc=round(matthews_corrcoef(ys, ps > .5), 3)))
r = pd.DataFrame(rows)
print(r.pivot_table(index=["features", "train_neg"], columns="eval_neg", values="auroc").to_string())
print()
print(r.pivot_table(index=["features", "train_neg"], columns="eval_neg", values="mcc").to_string())
gcs = {n: np.mean([gc(s)[0] for s in v.sequence]) for n, v in neg_sets.items()}
print("\nmean GC  positives", round(np.mean([gc(s)[0] for s in pos.sequence]), 3), {k: round(v, 3) for k, v in gcs.items()})
