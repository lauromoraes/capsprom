"""Exploratory round 4: the CNNProm reimplementation on the three negative conditions.

R-566 found that a positional one-hot model transfers across conditions where k-mer
models do not. CNNProm is positional, so this round repeats the cross matrix with it.

One model per (dataset, training condition, fold) is scored on all three evaluation
conditions, so the full 3x3 matrix costs no extra training. Train partition only.
"""
import itertools, random, sys
from pathlib import Path
import numpy as np, pandas as pd, torch
from torch import nn
from sklearn.metrics import matthews_corrcoef, roc_auc_score

sys.path.insert(0, "src")
from capsprom.models.cnnprom import CnnProm, CnnPromConfig, cnnprom_loss, cnnprom_log_probabilities

SEED, EPOCHS, BATCH, FOLDS = 13, 12, 64, ("train:0", "train:1", "train:2")
B = "ACGT"
IDX = {b: i for i, b in enumerate(B)}
torch.set_num_threads(6)


def dp_neg(s, rng, selfcomp, n_blocks=20, keep=8):
    edges = np.linspace(0, len(s), n_blocks + 1).astype(int)
    kept = set(rng.sample(range(n_blocks), keep))
    fill = s if selfcomp else B
    return "".join(s[a:b] if i in kept else "".join(rng.choice(fill) for _ in range(b - a))
                   for i, (a, b) in enumerate(zip(edges, edges[1:])))


def build(d):
    rng = random.Random(SEED)
    pos = d[d.label == 1][["sequence", "partition"]]
    src = d[d.label == 0][["sequence", "partition"]]
    src = pd.concat([g.sample(min(len(g), (pos.partition == k).sum()), random_state=SEED)
                     for k, g in src.groupby("partition")])
    return pos, {
        "source": src,
        "deepromoter": pos.assign(sequence=[dp_neg(s, rng, False) for s in pos.sequence]),
        "dp_selfcomp": pos.assign(sequence=[dp_neg(s, rng, True) for s in pos.sequence]),
    }


def onehot(seqs):
    x = torch.zeros(len(seqs), len(seqs[0]), 4)
    for i, s in enumerate(seqs):
        for j, c in enumerate(s):
            if c in IDX:
                x[i, j, IDX[c]] = 1.0
    return x


def frame(pos, negs):
    return pd.concat([pos.assign(y=1), negs.assign(y=0)]).reset_index(drop=True)


def fit(x, y, length):
    torch.manual_seed(SEED)
    m = CnnProm(CnnPromConfig(sequence_length=length))
    opt = torch.optim.Adam(m.parameters(), lr=1e-3)
    for _ in range(EPOCHS):
        perm = torch.randperm(len(y))
        for i in range(0, len(y), BATCH):
            b = perm[i:i + BATCH]
            opt.zero_grad()
            cnnprom_loss(m(x[b]), y[b]).backward()
            opt.step()
    return m.eval()


@torch.no_grad()
def score(m, x):
    return cnnprom_log_probabilities(m(x))[:, 1].exp().numpy()


root, outdir = Path(sys.argv[1]), Path(sys.argv[2])
only = sys.argv[3:] or None
rows = []
for ds in sorted(p.name for p in root.iterdir() if p.is_dir()):
    if only and ds not in only:
        continue
    f = root / ds / "records.csv"
    if not f.exists():
        continue
    d = pd.read_csv(f)
    d = d[d.v3_partition == "train"].reset_index(drop=True)
    assert (d.v3_partition == "train").all(), "test partition must never be read"
    if d.label.nunique() < 2 or (d.label == 1).sum() < 60:
        print(f"skip {ds}", file=sys.stderr, flush=True); continue
    pos, negs = build(d)
    length = len(pos.sequence.iloc[0])
    frames = {n: frame(pos, v) for n, v in negs.items()}
    X = {n: onehot(list(fr.sequence)) for n, fr in frames.items()}
    held = {}  # (train_neg, eval_neg) -> (y, p)
    for tn, fold in itertools.product(negs, FOLDS):
        fr = frames[tn]
        tr = (fr.partition != fold).values
        if fr.y[tr].nunique() < 2:
            continue
        m = fit(X[tn][tr], torch.tensor(fr.y[tr].values), length)
        for en in negs:
            fe = frames[en]
            te = (fe.partition == fold).values
            if te.sum() == 0 or fe.y[te].nunique() < 2:
                continue
            y, p = held.setdefault((tn, en), ([], []))
            y += list(fe.y[te]); p += list(score(m, X[en][te]))
        print(f"  {ds} {tn} {fold} fitted", file=sys.stderr, flush=True)
    for (tn, en), (y, p) in held.items():
        y, p = np.array(y), np.array(p)
        rows.append(dict(dataset=ds, train_neg=tn, eval_neg=en, model="cnnprom",
                         auroc=roc_auc_score(y, p), mcc=matthews_corrcoef(y, p > .5)))
    pd.DataFrame(rows).to_csv(outdir / "round4_cnn.csv", index=False)
    print(f"done {ds}", file=sys.stderr, flush=True)

r = pd.DataFrame(rows)
pd.set_option("display.width", 250)
for metric in ("auroc", "mcc"):
    print(f"\n=== CNNProm {metric.upper()}, mean over datasets (rows: training condition) ===")
    print(r.pivot_table(index="train_neg", columns="eval_neg", values=metric).round(3).to_string())
    print("--- sd over datasets ---")
    print(r.pivot_table(index="train_neg", columns="eval_neg", values=metric, aggfunc="std").round(3).to_string())
print("\n=== AUROC per dataset ===")
print(r.pivot_table(index="dataset", columns=["train_neg", "eval_neg"], values="auroc").round(3).to_string())
