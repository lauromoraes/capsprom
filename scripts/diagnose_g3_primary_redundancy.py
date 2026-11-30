"""Redundancy of primary capsules in the G3 lock final fits, OrthCaps-style (R-356, F-223).

CPU only, training rows only, no training. For every final checkpoint (36 locks x 10 seeds):
- weight level: |cosine| between the flattened primary-convolution filters of capsule types;
- activation level on 256 training rows: a capsule is "prunable at tau" when a capsule of
  larger norm in the same sample has cosine similarity > tau with it (upper bound of the
  greedy OrthCaps pruning); also the share of near-inactive capsules (norm < 0.1);
- effect: agreement of predictions and mean |score change| when prunable capsules (tau 0.95)
  are zeroed before routing.
"""

import csv
import glob
import json
import random
import sys
from pathlib import Path

import torch

torch.set_num_threads(8)
sys.path.insert(0, "src")
from capsprom.canonical_neural import _canonical_training_config  # noqa: E402
from capsprom.models.capsprom import binary_capsule_predictions, squash  # noqa: E402
from capsprom.neural_training import build_neural_model, encode_one_hot  # noqa: E402
from capsprom.recon_global import model_contract  # noqa: E402

ROOT = Path(".")
LOCKS = json.loads(Path(sys.argv[1]).read_text())["datasets"]
OUT = Path(sys.argv[2])
TRAINING = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
TAUS = (0.9, 0.95, 0.99)


def rows(dataset, n=256):
    path = glob.glob(f"data/interim/prokaryotic_orig_common_training_v2/{dataset}/*-train.csv")[0]
    with open(path) as handle:
        data = list(csv.DictReader(handle))
    random.Random(0).shuffle(data)
    return [r["sequence"] for r in data[:n]]


def primary(model, x):
    c = model.config
    p = model.primary_convolution(torch.relu(model.convolution(model._channels_first(x))))
    p = p.reshape(x.shape[0], c.primary_channels, c.primary_dim, c.primary_positions).permute(
        0, 1, 3, 2
    )
    return squash(p.reshape(x.shape[0], c.primary_capsules, c.primary_dim))


def head(model, u):
    s = torch.linalg.vector_norm(model.digit_capsules(u), dim=-1)
    return binary_capsule_predictions(s)


def prunable(u, tau):
    norms = torch.linalg.vector_norm(u, dim=-1)
    unit = u / norms.clamp_min(1e-8).unsqueeze(-1)
    out = []
    for b in range(u.shape[0]):
        cos = unit[b] @ unit[b].T
        larger = norms[b].unsqueeze(0) > norms[b].unsqueeze(1)  # [i, j]: j larger than i
        out.append(((cos > tau) & larger).any(dim=1))
    return torch.stack(out)


results = {}
for dataset, lock in LOCKS.items():
    seqs = rows(dataset)
    for ckpt in sorted(
        glob.glob(f"outputs/capsprom_g3_local_final_v1/final/{dataset}/seed-*/best.pt")
    ):
        seed = int(ckpt.split("seed-")[1].split("/")[0])
        settings = _canonical_training_config(
            model_contract("capsprom", lock["config"], TRAINING), seed, Path(ckpt).parent
        )
        model = build_neural_model(settings)
        model.load_state_dict(
            torch.load(ckpt, map_location="cpu", weights_only=False)["model_state"]
        )
        model.eval()
        c = model.config
        w = model.primary_convolution.weight.reshape(c.primary_channels, -1)
        w = w / w.norm(dim=1, keepdim=True)
        wc = (w @ w.T).abs().fill_diagonal_(0).max(dim=1).values
        entry = {
            "primary_capsules": c.primary_capsules,
            "types": c.primary_channels,
            "positions": c.primary_positions,
            "dim": c.primary_dim,
            "weight_max_abs_cos_median": wc.median().item(),
            "weight_types_above_0.9": (wc > 0.9).float().mean().item(),
        }
        with torch.no_grad():
            x = encode_one_hot(seqs, settings.capsule.sequence_length)
            u = torch.cat([primary(model, x[i : i + 16]) for i in range(0, len(seqs), 16)])
            norms = torch.linalg.vector_norm(u, dim=-1)
            entry["inactive_below_0.1"] = (norms < 0.1).float().mean().item()
            score, pred = head(model, u)
            for tau in TAUS:
                mask = torch.cat([prunable(u[i : i + 16], tau) for i in range(0, len(seqs), 16)])
                entry[f"prunable_{tau}"] = mask.float().mean().item()
                if tau == 0.95:
                    s2, p2 = head(model, u * (~mask).unsqueeze(-1))
                    entry["agreement_after_pruning_0.95"] = (p2 == pred).float().mean().item()
                    entry["mean_abs_score_change_0.95"] = (s2 - score).abs().mean().item()
                    both = mask | (norms < 0.1)
                    s3, p3 = head(model, u * (~both).unsqueeze(-1))
                    entry["prunable_or_inactive_0.95"] = both.float().mean().item()
                    entry["agreement_after_pruning_and_inactive"] = (
                        (p3 == pred).float().mean().item()
                    )
        results.setdefault(dataset, {})[seed] = entry
        print(dataset, seed, json.dumps({k: round(v, 3) for k, v in entry.items()}), flush=True)
    OUT.write_text(json.dumps(results, indent=1))
print("done", sum(len(v) for v in results.values()))
