"""Role of the stem ReLU in the G3 lock fits: dead filters, scale, routing (R-441).

CPU only, training rows only, no training. For every strategy-A final checkpoint (36 locks x
10 seeds), and for every inner fold of the dataset-seed pairs that hold a collapsed fold in the
MCC-0 inventory (R-436), it scores all rows of the contract-v2 training file and reports:
- stem: the share of filters whose ReLU output is 0 on every row and position (dead), the
  share active on under 1% of row-positions, the zero share, and the mean per-position norm;
- primary capsules: mean pre- and post-squash norm, inactive share (post-squash norm < 0.1);
- routing (final iteration): median class pre-squash norm ||s_j|| and mean |c - 1/2|.
No test file is opened. `synthetic_growth` answers whether `StemResidualBlock` (ReLU after the
sum) grows the stem scale block by block, on random windows and default initialization.

Usage (from a folder whose src, data, and outputs point at the G3 study run folder):
    python diagnose_g3_stem_relu.py LOCKS INVENTORY OUT
    python diagnose_g3_stem_relu.py synthetic
"""

from __future__ import annotations

import csv
import glob
import json
import sys
from pathlib import Path

import torch
from torch.nn import functional as F

TRAINING = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}


def measure(model, x: torch.Tensor, batch: int = 512) -> dict:
    """Stem, primary-capsule, and routing measures of one CapsProm over the rows in x."""
    from capsprom.models.capsprom import squash

    c, routing = model.config, model.digit_capsules
    active = zero = slots = norm_sum = 0
    pre = post = inactive = deviation = 0.0
    s_norms = []
    with torch.no_grad():
        for i in range(0, len(x), batch):
            xb = x[i : i + batch]
            h = model.convolution(model._channels_first(xb))  # [b, F, 1, L]
            if getattr(c, "stem_normalization", "none") == "batch_fixed":  # R-485 pilot arms
                h = model.stem_normalization(h)
            h = F.relu(h)
            positive = h.squeeze(2) > 0
            active = active + positive.sum(dim=(0, 2))
            zero += (~positive).sum().item()
            slots += positive.shape[0] * positive.shape[2]
            norm_sum += torch.linalg.vector_norm(h.squeeze(2), dim=1).sum().item()
            p = model.primary_convolution(h)
            p = p.reshape(len(xb), c.primary_channels, c.primary_dim, c.primary_positions)
            p = p.permute(0, 1, 3, 2).reshape(len(xb), c.primary_capsules, c.primary_dim)
            u = squash(p)
            pre += torch.linalg.vector_norm(p, dim=-1).mean(dim=1).sum().item()
            un = torch.linalg.vector_norm(u, dim=-1)
            post += un.mean(dim=1).sum().item()
            inactive += (un < 0.1).float().mean(dim=1).sum().item()
            # Same loop as DynamicRoutingCapsules.forward, keeping c and s of the last iteration.
            votes = torch.einsum("bid,ijdo->bijo", u, routing.weight)
            logits = u.new_zeros(len(xb), c.primary_capsules, routing.output_capsules)
            iterations = 1 if routing.routing_mode == "uniform" else routing.routing_iterations
            for it in range(iterations):
                coupling = logits.softmax(dim=2)
                s = (coupling.unsqueeze(-1) * votes).sum(dim=1) * getattr(
                    routing, "vote_scale", 1.0
                )
                if it + 1 < iterations:
                    logits = logits + (votes * squash(s).unsqueeze(1)).sum(dim=-1)
            deviation += (
                (coupling - 1 / routing.output_capsules).abs().mean(dim=(1, 2)).sum().item()
            )
            s_norms.append(torch.linalg.vector_norm(s, dim=-1))
    rows, rate = len(x), active.float() / slots
    s_norms = torch.cat(s_norms)
    return {
        "rows": rows,
        "filters": c.convolution_filters,
        "primary_capsules": c.primary_capsules,
        "stem_dead_fraction": (active == 0).float().mean().item(),
        "stem_rare_fraction": (rate < 0.01).float().mean().item(),
        "stem_zero_fraction": zero / (slots * c.convolution_filters),
        "stem_mean_norm": norm_sum / slots,
        "stem_mean_rms": norm_sum / slots / c.convolution_filters**0.5,
        "primary_presquash_norm_mean": pre / rows,
        "primary_norm_mean": post / rows,
        "primary_inactive_fraction": inactive / rows,
        "class_presquash_norm_median": s_norms.median(dim=0).values.tolist(),
        "coupling_mean_abs_deviation": deviation / rows,
    }


def synthetic_growth(filters=256, kernel=9, blocks=4, seeds=(0, 1, 2), rows=256) -> dict:
    """Mean per-position stem norm after each residual block, relative to the block input."""
    from capsprom.models.capsprom import CapsProm, CapsPromConfig
    from capsprom.models.residual import StemResidualBlock

    out = {"post_activation": [], "pre_activation": [], "no_final_relu": []}
    for seed in seeds:
        torch.manual_seed(seed)
        stem = CapsProm(CapsPromConfig(convolution_filters=filters, convolution_kernel=kernel))
        x = F.one_hot(torch.randint(0, 4, (rows, 81)), 4).float()
        h0 = F.relu(stem.convolution(stem._channels_first(x))).squeeze(2)
        layers = [StemResidualBlock(filters) for _ in range(blocks)]
        for name in out:
            h, ratios = h0, []
            with torch.no_grad():
                for b in layers:
                    if name == "post_activation":  # the implemented block
                        nxt = b(h)
                    elif name == "pre_activation":
                        nxt = h + b.conv_b(F.relu(b.conv_a(F.relu(h))))
                    else:
                        nxt = h + b.conv_b(F.relu(b.conv_a(h)))
                    ratios.append(
                        (nxt.norm(dim=1).mean() / torch.linalg.vector_norm(h0, dim=1).mean()).item()
                    )
                    h = nxt
            out[name].append(ratios)
    return out


def main() -> None:
    torch.set_num_threads(16)
    sys.path.insert(0, "src")
    if sys.argv[1] == "synthetic":  # needs the residual module (R-416), absent from older trees
        print(json.dumps(synthetic_growth(seeds=tuple(range(10)))))
        return
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.neural_training import build_neural_model, encode_one_hot
    from capsprom.recon_global import model_contract

    locks = json.loads(Path(sys.argv[1]).read_text())["datasets"]
    inventory = json.loads(Path(sys.argv[2]).read_text())
    out = Path(sys.argv[3])
    source = next(
        s for s in inventory["sources"] if s["file"].endswith("final_fits/plan_state.json")
    )
    collapsed = {(f["dataset"], f["seed"], f["fold"]) for f in source["fits_below"]}
    pairs = {(d, s) for d, s, _ in collapsed}
    results = {"final": {}, "folds": []}
    for dataset, lock in locks.items():
        (path,) = glob.glob(
            f"data/interim/prokaryotic_orig_common_training_v2/{dataset}/*-train.csv"
        )
        with open(path) as handle:
            sequences = [r["sequence"] for r in csv.DictReader(handle)]
        checkpoints = sorted(
            glob.glob(f"outputs/capsprom_g3_local_final_v1/final/{dataset}/seed-*/best.pt")
        )
        checkpoints += sorted(
            p
            for s in {s for d, s in pairs if d == dataset}
            for p in glob.glob(
                f"outputs/capsprom_g3_local_final_v1/epochs/seed-{s}/jobs/*/{dataset}/fold-*/best.pt"
            )
        )
        x = None
        for checkpoint in checkpoints:
            seed = int(checkpoint.split("seed-")[1].split("/")[0])
            settings = _canonical_training_config(
                model_contract("capsprom", lock["config"], TRAINING), seed, Path(checkpoint).parent
            )
            if x is None:
                x = encode_one_hot(sequences, settings.capsule.sequence_length)
            model = build_neural_model(settings)
            model.load_state_dict(
                torch.load(checkpoint, map_location="cpu", weights_only=False)["model_state"]
            )
            model.eval()
            entry = measure(model, x)
            if "/fold-" in checkpoint:
                fold = int(checkpoint.split("/fold-")[1].split("/")[0])
                entry.update(
                    dataset=dataset,
                    seed=seed,
                    fold=fold,
                    collapsed=(dataset, seed, fold) in collapsed,
                )
                results["folds"].append(entry)
            else:
                results["final"].setdefault(dataset, {})[seed] = entry
            print(dataset, seed, checkpoint.split("/")[-2], json.dumps(entry), flush=True)
        out.write_text(json.dumps(results, indent=1))
    print("done", sum(len(v) for v in results["final"].values()), len(results["folds"]))


if __name__ == "__main__":
    main()
