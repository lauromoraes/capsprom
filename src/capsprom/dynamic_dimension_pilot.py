"""Dynamic-routing capsule dimension pilot: d_in x d_out on CapsProm with dynamic routing at each
dataset's G3 lock (configs/capsprom_dynamic_dimension_pilot_v1.yaml; R-699, R-729, R-746).

An arm `i{d_in}-o{d_out}-{f1|nf1}-r{iterations}` is the dataset's G3 lock with `primary_dim`,
`output_dim`, and `routing_iterations` replaced; `f1` sets vote_scaling inverse_sqrt (F1) at twice
the lock rate, `nf1` keeps vote_scaling none at the lock rate (the sub-grid only). The main grid
runs every (d_in, d_out) cell under F1 at the lock's iterations, plus the lock cell where the lock
d_in is off the grid; the sub-grid adds, on the trio, vote scaling x routing iterations on six
cells, without rerunning an arm the main grid already has.

A fold job is a G3 trial fit through the pilot Q machinery (`ReconFit` over the contract-v2
materialized training file, which never opens a test file). Each fold job records, per epoch, the
margin-loss terms on training batches, per-block gradient norms, and the saturated and dead
class-capsule shares on its validation rows (`Probe`, through `neural_training.EPOCH_PROBE`), and
writes `timing.json`. `measure` rescores the validation rows from the best and the final
checkpoint (class capsules, routing couplings, votes, primary capsules) into `measures.json`;
`decide` builds the readings fixed in the contract. Nothing here reads a test partition.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
import statistics
from pathlib import Path
from typing import Any, Callable, Mapping

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS
from .modeling_pilot_q import LOCK_KEYS, PilotQ, _load, lock_capsule, make_fit, unit_key
from .modeling_pilot_u import _job_dir, read_rows
from .modeling_pilot_y import TimedFit
from .models.capsprom import CapsProm
from .neural_training import EPOCH_PROBE, NeuralTrainingConfig
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

LOCK_MODEL = "capsprom_basic"
LOCK_OUTPUT_DIM = 16
F1_RATE_FACTOR = 2.0  # M-20b ties the doubled rate to F1
SATURATED, DEAD = 0.95, 0.05  # class-capsule length bounds (pilot Y, R-626); DEAD also marks an inactive primary capsule
START_MCC = 0.1  # start of learning: first epoch with validation MCC at or above this
EARLY_EPOCHS = 5
TIE = 1e-12
ARM = re.compile(r"^i(\d+)-o(\d+)-(f1|nf1)-r(\d+)$")
BLOCKS = {"stem": "convolution.", "primary": "primary_convolution.", "votes": "digit_capsules.weight"}


def arm_name(d_in: int, d_out: int, f1: bool, iterations: int) -> str:
    return f"i{d_in}-o{d_out}-{'f1' if f1 else 'nf1'}-r{iterations}"


def parse_arm(arm: str) -> tuple[int, int, bool, int]:
    match = ARM.match(arm)
    if match is None:
        raise ValueError(f"not a dynamic dimension pilot arm: {arm}")
    return int(match[1]), int(match[2]), match[3] == "f1", int(match[4])


def lock_arm(lock: Mapping[str, Any]) -> str:
    return arm_name(int(lock["primary_dim"]), LOCK_OUTPUT_DIM, True, int(lock["routing_iterations"]))


def dataset_arms(design: Mapping[str, Any], lock: Mapping[str, Any], trio: bool) -> list[str]:
    """The main-grid arms, the lock cell if off the grid, then on the trio the sub-grid arms not already there."""

    main = design["main_grid"]
    r = int(lock["routing_iterations"])
    arms = [arm_name(i, o, True, r) for i in main["primary_dims"] for o in main["output_dims"]]
    if lock_arm(lock) not in arms:
        arms.append(lock_arm(lock))
    if trio:
        sub = design["mechanistic_subgrid"]
        for d_in, d_out in sub["cells"]:
            d_in = int(lock["primary_dim"]) if d_in == "lock" else d_in
            for vote in sub["vote_scaling"]:
                for iterations in sub["routing_iterations"]:
                    arm = arm_name(d_in, d_out, vote == "inverse_sqrt", iterations)
                    if arm not in arms:
                        arms.append(arm)
    return arms


def arm_capsule(lock: Mapping[str, Any], arm: str):
    d_in, d_out, f1, iterations = parse_arm(arm)
    return dataclasses.replace(lock_capsule(lock), primary_dim=d_in, output_dim=d_out, routing_iterations=iterations,
                               vote_scaling="inverse_sqrt" if f1 else "none")  # fmt: skip


def parameters(lock: Mapping[str, Any], arm: str) -> int:
    return sum(p.numel() for p in CapsProm(arm_capsule(lock, arm)).parameters() if p.requires_grad)


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the contract; check its pins, its data block against the lock record, and its fit counts.

    `PilotQ.config` is a view in the shape the pilot Q driver reads (inputs, contract name, host
    device); the contract itself stays as written."""

    contract = _load(config_path)
    inherits, data, design = contract["inherits"], contract["data"], contract["design"]
    for key in [k for k in inherits if f"{k}_sha256" in inherits]:
        if sha256_file(root / inherits[key]) != inherits[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inherits[key]}")
    record = json.loads((root / inherits["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inherits["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    if data["test_partitions_read"] is not False:
        raise ValueError("this pilot never reads a test partition")
    locks, fits = {}, 0
    per_unit = len(design["seeds"]) * len(data["inner_folds"])
    for dataset in [*data["trio"], *data["new"]]:
        lock = record["datasets"][dataset]["config"]
        if lock.get("vote_scaling", "none") != "none":
            raise ValueError(f"the G3 lock of {dataset} already uses F1")
        if parameters(lock, lock_arm(lock)) != data["g3_locks"][dataset]["parameters"]:
            raise ValueError(f"the lock cell of {dataset} differs in size from the lock record")
        locks[dataset] = {key: lock[key] for key in LOCK_KEYS}
        fits += len(dataset_arms(design, lock, dataset in data["trio"])) * per_unit
    if fits != design["fits"]["total"]:
        raise ValueError(f"the grid gives {fits} fits, the contract {design['fits']['total']}")
    view = {**contract, "inputs": inherits, "contract": {"name": contract["pilot"]["name"]},
            "design": {**design, "host": {"device": "cuda"}}}  # fmt: skip
    return PilotQ(config_path, sha256_file(config_path), view, locks, root / "outputs" / config_path.stem)


def prepare_plan(pilot: PilotQ, files: Mapping[str, Mapping[str, str]], output_dir: Path) -> dict[str, Any]:
    """Pin the contract, the locks, and each dataset's files in a new plan; one unit per arm and seed."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    trio = set(pilot.config["data"]["trio"])
    datasets = [{"dataset_id": d, "lock": dict(pilot.locks[d]), "files": dict(files[d])} for d in pilot.locks]
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in dataset_arms(pilot.config["design"], d["lock"], d["dataset_id"] in trio)
        for seed in pilot.config["design"]["seeds"]
    ]  # fmt: skip
    plan = {"config_sha256": pilot.sha256, "datasets": datasets, "units": units}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def adjust_for(arm: str) -> Callable[[NeuralTrainingConfig], NeuralTrainingConfig]:
    """The change from the lock's engine config to the arm's; the vote_scaling none of `nf1` is allowed only here."""

    d_in, d_out, f1, iterations = parse_arm(arm)

    def adjust(config: NeuralTrainingConfig) -> NeuralTrainingConfig:
        if config.model_name != LOCK_MODEL or config.capsule.vote_scaling != "none":
            raise ValueError("every dynamic dimension pilot arm starts from the locked CapsProm without F1")
        capsule = dataclasses.replace(config.capsule, primary_dim=d_in, output_dim=d_out, routing_iterations=iterations,
                                      vote_scaling="inverse_sqrt" if f1 else "none")  # fmt: skip
        rate = config.learning_rate * (F1_RATE_FACTOR if f1 else 1.0)
        return dataclasses.replace(config, capsule=capsule, learning_rate=rate)

    return adjust


# ---- per-epoch instrumentation ------------------------------------------------------------------


class Probe:
    """Per-epoch records added to each history row: mean margin-loss terms per training row (presence
    m+ and absence m-), the root mean square over batches of each block's gradient norm, and the
    saturated and dead class-capsule shares on the epoch's validation pass. Tensors stay on the
    device until `epoch`, so no step is synchronized."""

    def attach(self, model) -> None:
        import torch

        self._reset()
        for name, parameter in model.named_parameters():
            block = next((b for b, prefix in BLOCKS.items() if name.startswith(prefix)), None)
            if block is not None:
                parameter.register_hook(lambda grad, b=block: self._add(b, grad.detach().pow(2).sum()))

        def forward(module, args, kwargs, output):
            scores = output.scores.detach()
            if module.training:
                labels = kwargs.get("labels", args[1] if len(args) > 1 else None)
                targets = torch.nn.functional.one_hot(labels.to(scores.device).long().reshape(-1), scores.shape[1])
                self._add("presence", (targets * torch.relu(0.9 - scores).square()).sum())
                self._add("absence", (0.5 * (1 - targets) * torch.relu(scores - 0.1).square()).sum())
                self._add("rows", torch.tensor(float(len(scores)), device=scores.device))
                self._add("batches", torch.tensor(1.0, device=scores.device))
            else:
                self.validation = ((scores > SATURATED).float().mean(0), (scores < DEAD).float().mean(0))

        model.register_forward_hook(forward, with_kwargs=True)

    def _reset(self) -> None:
        self.sums: dict[str, Any] = {}
        self.validation = None

    def _add(self, key: str, value) -> None:
        self.sums[key] = self.sums.get(key, 0) + value

    def epoch(self) -> dict[str, float]:
        sums = {k: float(v) for k, v in self.sums.items()}
        rows, batches = sums.get("rows", 0.0), sums.get("batches", 0.0)
        row = {f"margin_{k}": sums.get(k, 0.0) / rows if rows else None for k in ("presence", "absence")}
        row.update({f"grad_norm_{b}": math.sqrt(sums.get(b, 0.0) / batches) if batches else None for b in BLOCKS})
        if self.validation is not None:
            for j, (saturated, dead) in enumerate(zip(*self.validation)):
                row[f"validation_class{j}_saturated_share"] = float(saturated)
                row[f"validation_class{j}_dead_share"] = float(dead)
        self._reset()
        return row


class ProbedFit(TimedFit):
    """A timed `ReconFit` whose training loop runs with a fresh `Probe`."""

    def __call__(self, config: Mapping[str, Any], identity: str, fold: int) -> float:
        token = EPOCH_PROBE.set(Probe())
        try:
            return super().__call__(config, identity, fold)
        finally:
            EPOCH_PROBE.reset(token)


def make_dd_fit(pilot: PilotQ, root: Path, plan: Mapping[str, Any], unit: Mapping[str, Any], output_dir: Path,
                **options: Any) -> ProbedFit:  # fmt: skip
    return ProbedFit(make_fit(pilot, root, plan, unit, output_dir, adjust=adjust_for(unit["arm"]), **options))


# ---- checkpoint measures ------------------------------------------------------------------------


def checkpoint_measures(model, sequences: list[str], batch: int = 512) -> dict[str, Any]:
    """Class capsules, routing couplings per iteration, votes, and primary capsules of `model` on
    `sequences`. The routing is replayed from the recorded primary capsules and checked against the
    model's own output."""

    import torch

    from .models.capsprom import squash
    from .neural_training import encode_one_hot

    layer = model.digit_capsules
    if layer.routing_mode != "dynamic" or layer.readout_bias is not None or "class_bias" in layer._parameters:
        raise ValueError("measures cover the dynamic routing of the locked CapsProm only")
    seen: list[Any] = []
    handle = layer.register_forward_pre_hook(lambda module, args: seen.append(args[0].detach()))
    try:
        with torch.no_grad():
            outputs = [model(encode_one_hot(sequences[s : s + batch], model.config.sequence_length).to(layer.weight.device)).capsules
                       for s in range(0, len(sequences), batch)]  # fmt: skip
    finally:
        handle.remove()
    primary, capsules = torch.cat(seen), torch.cat(outputs)
    with torch.no_grad():
        votes = torch.einsum("bid,ijdo->bijo", primary, layer.weight)
        logits = primary.new_zeros(primary.shape[0], primary.shape[1], layer.output_capsules)
        couplings = []
        for iteration in range(layer.routing_iterations):
            coupling = logits.softmax(dim=2)
            couplings.append(coupling)
            summed = layer._scaled((coupling.unsqueeze(-1) * votes).sum(dim=1))
            replayed = squash(summed)
            logits = logits + (votes * replayed.unsqueeze(1)).sum(dim=-1)
    if not torch.allclose(replayed, capsules, atol=1e-5):
        raise ValueError("the replayed routing differs from the model's output")
    lengths, pre = torch.linalg.vector_norm(capsules, dim=-1), torch.linalg.vector_norm(summed, dim=-1)
    classes = layer.output_capsules

    def entropy(c):  # normalized by log J, mean over rows and input capsules
        return float((-(c * c.clamp_min(1e-12).log()).sum(-1) / math.log(classes)).mean())

    primary_lengths = torch.linalg.vector_norm(primary, dim=-1)
    quantiles = torch.quantile(primary_lengths.flatten()[:1_000_000], torch.tensor([0.1, 0.5, 0.9], device=primary_lengths.device))
    return {
        "rows": len(sequences),
        **{f"class{j}": {"pre_squash_norm_median": float(pre[:, j].median()),
                         "length_median": float(lengths[:, j].median()),
                         "saturated_share": float((lengths[:, j] > SATURATED).float().mean()),
                         "dead_share": float((lengths[:, j] < DEAD).float().mean())} for j in range(classes)},
        "routing": {"coupling_entropy": [entropy(c) for c in couplings],
                    "largest_coupling_mean": float(couplings[-1].amax(-1).mean()),
                    "last_change": float((couplings[-1] - couplings[-2]).abs().mean()) if len(couplings) > 1 else None},
        "votes": {"norm_mean": float(torch.linalg.vector_norm(votes, dim=-1).mean())},
        "primary": {"length_quantiles": dict(zip(("q10", "q50", "q90"), map(float, quantiles))),
                    "inactive_share": float((primary_lengths < DEAD).all(0).float().mean())},
    }  # fmt: skip


def measure(pilot: PilotQ, root: Path, plan: Mapping[str, Any], output_dir: Path, *,
            fit_factory: Callable[..., Any] = make_dd_fit, device: str = "cpu") -> dict[str, int]:  # fmt: skip
    """Write `measures.json` (best and final checkpoint) in each completed fold job that lacks one, on `device`."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .modeling_pilot_q import fit_config
    from .neural_training import _latest_checkpoint_path, build_neural_model
    from .recon_global import model_contract

    written = skipped = 0
    for unit in plan["units"]:
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        folds = [k for k in FOLDS if unit["jobs"][f"fold{k}"]["status"] == "completed"
                 and not (_job_dir(output_dir, plan, unit, k) / "measures.json").exists()]  # fmt: skip
        if not folds:
            skipped += 1
            continue
        rows = read_rows(root, dataset["files"])
        fit = fit_factory(pilot, root, plan, unit, output_dir, device=device)
        config = fit_config(dataset["lock"], unit["arm"], int(unit["seed"]))
        for fold in folds:
            job = _job_dir(output_dir, plan, unit, fold)
            settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training), fit.seed, job))
            sequences = [x for x, _, f in rows if f == fold]
            report = {}
            for name, path in (("best", settings.checkpoint_path), ("final", _latest_checkpoint_path(settings.checkpoint_path))):
                model = build_neural_model(settings)
                checkpoint = torch.load(path, map_location=device, weights_only=False)
                model.load_state_dict(checkpoint["model_state"])
                model.to(device).eval()
                report[name] = {"epoch": int(checkpoint["epoch"]), **checkpoint_measures(model, sequences)}
            write_json_atomic(job / "measures.json", report)
            written += 1
    return {"fold_jobs_measured": written, "units_already_measured": skipped}


# ---- readings -----------------------------------------------------------------------------------


def auc(scores: list[float], flags: list[bool]) -> float | None:
    """Probability that a flagged item scores above an unflagged one (ties count half); None without both."""

    positives = [s for s, f in zip(scores, flags) if f]
    negatives = [s for s, f in zip(scores, flags) if not f]
    if not positives or not negatives:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in positives for n in negatives)
    return wins / (len(positives) * len(negatives))


def spearman(x: list[float], y: list[float]) -> float | None:
    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=v.__getitem__)
        out = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2
            i = j + 1
        return out

    if len(x) < 3:
        return None
    a, b = ranks(x), ranks(y)
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    cov = sum((p - ma) * (q - mb) for p, q in zip(a, b))
    var = math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))
    return cov / var if var else None


def mixed_model(rows: list[dict[str, Any]], predictors: tuple[str, ...]) -> dict[str, Any]:
    """Random-intercept linear mixed model `y ~ predictors + (1 | group)` by REML; Wald 95% intervals.

    `rows` hold "y", "group", and each predictor. Constant predictors are dropped (reported). The
    variance ratio lam = var(group) / var(residual) is found on a log grid refined by golden section."""

    import numpy as np

    used = [p for p in predictors if len({float(r[p]) for r in rows}) > 1]
    X = np.array([[1.0] + [float(r[p]) for p in used] for r in rows])
    y = np.array([float(r["y"]) for r in rows])
    groups = sorted({r["group"] for r in rows})
    index = [np.array([i for i, r in enumerate(rows) if r["group"] == g]) for g in groups]
    n, k = X.shape
    if np.linalg.matrix_rank(X) < k:
        return {"error": "rank-deficient design", "predictors": used}

    def fit(lam: float):
        # V_g / s2 = I + lam J; its inverse is I - lam / (1 + n_g lam) J
        xwx, xwy, logdet = np.zeros((k, k)), np.zeros(k), 0.0
        for idx in index:
            c = lam / (1 + len(idx) * lam)
            xg, yg = X[idx], y[idx]
            sx, sy = xg.sum(0), yg.sum()
            xwx += xg.T @ xg - c * np.outer(sx, sx)
            xwy += xg.T @ yg - c * sx * sy
            logdet += math.log1p(len(idx) * lam)
        beta = np.linalg.solve(xwx, xwy)
        r = y - X @ beta
        rwr = sum(float(r[idx] @ r[idx]) - lam / (1 + len(idx) * lam) * float(r[idx].sum()) ** 2 for idx in index)
        s2 = rwr / (n - k)
        objective = (n - k) * math.log(max(s2, 1e-300)) + logdet + float(np.linalg.slogdet(xwx)[1])  # -2 REML log likelihood + const
        return objective, beta, s2, xwx

    grid = [0.0] + [10.0**e for e in np.arange(-6, 4.01, 0.25)]
    best = min(range(len(grid)), key=lambda i: fit(grid[i])[0])
    lo, hi = grid[max(best - 1, 0)], grid[min(best + 1, len(grid) - 1)]
    golden = (math.sqrt(5) - 1) / 2
    for _ in range(60):
        a, b = hi - golden * (hi - lo), lo + golden * (hi - lo)
        lo, hi = (lo, b) if fit(a)[0] <= fit(b)[0] else (a, hi)
    lam = min((lo + hi) / 2, grid[best], key=lambda v: fit(v)[0])
    _, beta, s2, xwx = fit(lam)
    se = np.sqrt(np.diag(s2 * np.linalg.inv(xwx)))
    names = ["intercept", *used]
    return {
        "n": n, "groups": len(groups), "dropped_constant": [p for p in predictors if p not in used],
        "residual_variance": float(s2), "group_variance": float(lam * s2),
        "coefficients": {name: {"estimate": float(b), "se": float(s), "ci95": [float(b - 1.96 * s), float(b + 1.96 * s)]}
                         for name, b, s in zip(names, beta, se)},
    }  # fmt: skip


def decide(plan: Mapping[str, Any], config: Mapping[str, Any], fold_record: Callable[[Mapping[str, Any], int], Mapping[str, Any]]) -> dict[str, Any]:
    """The readings of the contract over a completed plan. `fold_record(unit, fold)` returns
    {"history": state.json history, "measures": measures.json or None} of a fold job."""

    if any(job["status"] != "completed" for unit in plan["units"] for job in unit["jobs"].values()):
        raise ValueError("the readout needs every fold job completed")
    readings, data = config["readings"], config["data"]
    delta = float(readings["delta_mcc"])
    trio, new = list(data["trio"]), list(data["new"])
    locks = {d["dataset_id"]: d["lock"] for d in plan["datasets"]}
    main = config["design"]["main_grid"]
    seeds = config["design"]["seeds"]
    by = {(u["dataset_id"], u["arm"], int(u["seed"])): u for u in plan["units"]}
    mean_mcc = {k: statistics.fmean(float(u["jobs"][f"fold{f}"]["best_validation_mcc"]) for f in FOLDS) for k, u in by.items()}
    collapsed = {k: [float(u["jobs"][f"fold{f}"]["best_validation_mcc"]) < COLLAPSE_MCC for f in FOLDS] for k, u in by.items()}
    report: dict[str, Any] = {"datasets": {}, "test_used_for_selection": False}
    fits: list[dict[str, Any]] = []
    for dataset, lock in locks.items():
        anchor, size = lock_arm(lock), parameters(lock, lock_arm(lock))
        anchor_rate = statistics.fmean(c for s in seeds for c in collapsed[(dataset, anchor, s)])
        arms = sorted({a for d, a, _ in by if d == dataset})
        cells = {}
        for arm in arms:
            diffs = [mean_mcc[(dataset, arm, s)] - mean_mcc[(dataset, anchor, s)] for s in seeds]
            rate = statistics.fmean(c for s in seeds for c in collapsed[(dataset, arm, s)])
            n = parameters(lock, arm)
            d_in, d_out, f1, iterations = parse_arm(arm)
            in_main = f1 and iterations == int(lock["routing_iterations"])
            median = statistics.median(diffs)
            cells[arm] = {"median_mcc": statistics.median(mean_mcc[(dataset, arm, s)] for s in seeds),
                          "median_difference_vs_lock": median, "parameters": n, "degenerate_rate": rate,
                          "main_grid": in_main,
                          "parsimony": in_main and arm != anchor and median >= -delta - TIE and n < size}  # fmt: skip
        region = [a for a, c in cells.items() if c["parsimony"]]
        report["datasets"][dataset] = {
            "group": "trio" if dataset in trio else "new", "lock_arm": anchor, "lock_parameters": size,
            "lock_degenerate_rate": anchor_rate, "cells": cells, "parsimony_region": region,
            "region_collapse_within_lock": all(cells[a]["degenerate_rate"] <= anchor_rate for a in region),
        }  # fmt: skip
        for (d, arm, seed), unit in by.items():
            if d != dataset:
                continue
            for fold in FOLDS:
                record = fold_record(unit, fold)
                history = sorted(record["history"], key=lambda h: h["epoch"])
                start = next((int(h["epoch"]) for h in history if float(h["validation_mcc"]) >= START_MCC), None)
                early = [max(v for k, v in h.items() if k.endswith("_saturated_share")) for h in history[:EARLY_EPOCHS]
                         if any(k.endswith("_saturated_share") for k in h)]  # fmt: skip
                best = (record.get("measures") or {}).get("best")
                fits.append({"collapsed": collapsed[(d, arm, seed)][fold], "start": start, "epochs": len(history),
                             "early_saturated": statistics.fmean(early) if early else None,
                             "best_saturated": max(best[f"class{j}"]["saturated_share"] for j in range(2)) if best else None})  # fmt: skip
    qualifying = [d for d, r in report["datasets"].items() if r["parsimony_region"] and r["region_collapse_within_lock"]]
    report["search_worth_a_contract"] = {
        "qualifying_datasets": qualifying,
        "holds": len(qualifying) >= 4 and sum(d in new for d in qualifying) >= 2,
    }
    agreement = {}
    for d_in in main["primary_dims"]:
        for d_out in main["output_dims"]:
            signs = {g: [math.copysign(1, report["datasets"][d]["cells"][arm_name(d_in, d_out, True, int(locks[d]["routing_iterations"]))]
                                       ["median_difference_vs_lock"]) for d in group] for g, group in (("trio", trio), ("new", new))}  # fmt: skip
            agreement[f"i{d_in}-o{d_out}"] = signs
    report["agreement"] = agreement
    model_rows = []
    for (dataset, arm, seed), value in mean_mcc.items():
        d_in, d_out, f1, iterations = parse_arm(arm)
        model_rows.append({"y": value, "group": dataset, "log_d_in": math.log(d_in), "log_d_out": math.log(d_out),
                           "log_n": math.log(arm_capsule(locks[dataset], arm).primary_capsules), "f1": float(f1),
                           "routing_iterations": float(iterations)})  # fmt: skip
    report["mixed_model"] = mixed_model(model_rows, ("log_d_in", "log_d_out", "log_n", "f1", "routing_iterations"))
    measured = [f for f in fits if f["best_saturated"] is not None]
    early = [f for f in fits if f["early_saturated"] is not None]
    report["mediation"] = {
        "collapse_auc_of_best_saturated_share": auc([f["best_saturated"] for f in measured], [f["collapsed"] for f in measured]),
        "collapse_auc_of_early_saturated_share": auc([f["early_saturated"] for f in early], [f["collapsed"] for f in early]),
        "spearman_early_saturated_vs_start_epoch": spearman(
            [f["early_saturated"] for f in early], [f["start"] if f["start"] is not None else f["epochs"] + 1 for f in early]),
        "fits": len(fits), "fits_measured": len(measured),
    }  # fmt: skip
    return report


def file_records(output_dir: Path, plan: Mapping[str, Any]) -> Callable[[Mapping[str, Any], int], dict[str, Any]]:
    def record(unit: Mapping[str, Any], fold: int) -> dict[str, Any]:
        job = _job_dir(output_dir, plan, unit, fold)
        measures = job / "measures.json"
        return {"history": json.loads((job / "state.json").read_text(encoding="utf-8"))["history"],
                "measures": json.loads(measures.read_text(encoding="utf-8")) if measures.exists() else None}  # fmt: skip

    return record

