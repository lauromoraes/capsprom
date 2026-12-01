# Known Issues, Risks, and Gaps

## Scientific risks

- Test access must stay closed until a release opens it; accidental access during selection would void blind claims.
- Adaptive steps must be declared: G0 v2 extended its grid after inspecting inner folds (R-367) and says so next to every G0 contrast.
- One G0 lock sits at the new lower edge of C on 2 of 36 datasets (F-225).
- Pilot results (Q, R, S, Efficient CapsProm) are exploratory and must not leak into the frozen G3 space without a new contract.
- GraphPro labels are unsafe; the Promotech pAA coordinates invalidate derived MG1655 candidates.

## Operational risks

- Several sessions work on the same branch and log in parallel: R-numbers collided repeatedly (R-344, R-368, R-370, R-372). A release whose `authorization_source` cites one number may be logged under another (G0 v2 grid release cites R-372, logged as R-374); the log entry explains each case.
- homegpu01 is intermittent; campaigns there must stay resumable (R-384).
- Returned `mlflow.db` snapshots can be superseded by later stages (the G0 v2 final fits replaced the grid copy, whose `return.sha256` no longer matches).
- `manifests/current_status.json` and `make status` describe the October line.
- `outputs/g0_local_grid_v1/` is an untracked, not ignored, returned copy; never commit it.

## Pending dependencies

- DEP-5 eukaryotic inputs; DEP-7 RegulonDB consent before publication.
- Open decisions in `specs/modeling_methodology.md` (for example M-9 cross-study scoring).

## Unrecovered

- Live remote process lists beyond the registry.
- Off-machine backup parity of every ignored output tree.
- A full read of every findings entry; this handover quotes only a few.
