# RegulonDB License Compliance

Terms read on 2026-11-06 at
<https://regulondb.ccg.unam.mx/manual/aboutUs/terms-conditions> (EULA version 2.0,
April 2006). This note is an engineering reading, not legal advice.

## What the terms say

The earlier project note that the license "forbids redistribution, so raw responses
stay ignored" was too narrow. The agreement covers more than raw files:

- Use is limited to academic, noncommercial end users, for internal purposes.
- Third parties may not get access to the database or to partial copies without
  UNAM's explicit consent, unless they hold their own valid agreement (clause 2.3).
- The user may not distribute the database, install it on a server or network, or
  let third parties access it (3.1).
- The user may not modify it or create derivative works (3.2).
- The user may not disclose, or let others reach, any data contained in it (3.5).
- Expanding it or integrating it into another databank needs prior written consent
  from CCG-UNAM.
- Copyright notices stay unchanged in copies (2.2).
- The term is one year from receipt, and partial contents must be deleted on leaving
  the current academic address.
- Works that use it cite the publication named in the terms.

## How this repository handles it

| Content | Treatment |
| --- | --- |
| Raw responses and the TSS union | Local, under the ignored data root |
| Placement ledgers and pair ledgers with support classes | Local, ignored |
| Row-level facts: TSS support class or distance per record, resolved locus, offsets | Local, ignored; tracked files hold redacted copies |
| Dataset identifiers, file hashes, query text, code | Tracked; these describe the acquisition and hold no database records |
| Aggregate counts, such as union size and class totals | Tracked; review them before any publication |
| ECK identifiers, promoter names, and coordinates in CNNProm headers | Tracked as CNNProm source data, which is not this acquisition |

Files kept local: the pilot contracts v1 and v2, the manual review configuration, the
placement summaries, and the filled review sheet. Each has a `.public` or summary
counterpart, and hash pins always name the local original. A clean clone therefore
cannot rerun the pilot without a licensed acquisition and those originals, which is
the intended limit.

## Rules for new work

1. Never commit a value read from the acquired RegulonDB files for a named record.
2. Never put such a value in a log, finding, test, figure, or report that is tracked.
3. Current rule (owner decision of 2026-12-11, R-884): RegulonDB data, acquired or
   derived, may be stored on any project server (`bioserver01` to `bioserver04`,
   `bionas01`, `homegpu01`). It may not go to a cloud or external service, and rules 1
   and 2 still hold. This replaces the per-host limits recorded below, which stay as
   history. The decision is the owner's statement; no agreement from UNAM is recorded
   here, and owner actions 1 to 3 below remain open.
   Earlier rule: keep the acquired data off remote servers unless UNAM agrees, since
   clause 3.1 covers servers and networks. Log R-085 records one owner decision: pilot training
   panels, which hold no acquired file but used the exclusion set, went to bioserver03
   for inner folds while owner action 2 is unanswered. The owner removed them after those
   folds (R-087). Log R-091 records a second owner decision that resent the same training
   panels for the CNNProm inner folds. Log R-099 restored them in the CapsProm folder for
   the authorized final fits. Log R-152 records the owner's choice to run the G3 screening
   on bioserver03 with all 13 datasets, CNNProm *E. coli* training folds included; nothing
   is sent before that run is authorized.
   Log R-172 extends the same choice to the G1 CNNProm *E. coli* runs. Log R-198 extends
   it to the `recon` training and test panels of CNNProm *E. coli* and iPro-MP 10, built
   on this machine; the exclusion intervals stay here.
   Log R-357 extends the same choice to `homegpu01`, the owner's home GPU worker, for the
   CNNProm *E. coli* training rows of pilot Q v2; no acquired file goes there.
   Log R-558 extends it, on the same terms, to the training-partition rows of
   `cnnprom-ecoli-sigma70.orig-common-v1` for pilot U (`configs/modeling_pilot_u_v1.yaml`).
   Log R-571 extends it, on the same terms, to the same rows for pilot W
   (`configs/modeling_pilot_w_v1.yaml`).
   Log R-674 extends it, on the same terms, to the same rows for pilot V
   (`configs/modeling_pilot_v_v1.yaml`) on `homegpu01`, with that dataset's divergent-TSS
   exclusion list, which comes from the CNNProm headers and not from the acquisition (R-663).
   Log R-764 extends it, on the same terms, to the same rows for the content-pooling stage 3
   search (`configs/sparse_capsprom_search_study_v1.yaml`, release v2) on `homegpu01`.
   Log R-801 extends it, on the same terms, to the same rows for the PGCaps trio pilot
   (`configs/pgcaps_trio_pilot_v1.yaml`, release v1) on `homegpu01`.
   Log R-817 extends it, on the same terms, to the same rows for the content-pooling stage 3
   readout (`configs/sparse_capsprom_search_readout_v1.yaml`) on `homegpu01`.
   Log R-415 records the owner's release of the six files kept local (listed above) to
   `bioserver04` only, in the scratch copy that `make check-remote` keeps there. They
   hold row-level facts derived from the acquisition; no acquired file, placement
   ledger, or exclusion interval goes there, and no other host receives them.
   Log R-844 widens that release to one panel: the CNNProm *E. coli* test panel of the
   materialization record may go to `bioserver04` for the G0 grid v2 test release
   (`configs/g0_local_grid_v2.yaml`, `test_evaluation_enabled`).
   Log R-856 widens it again to the RegulonDB-derived CNNProm *E. coli* `recon` rows, for
   the recon-panel reading on `bioserver04`
   (`configs/g0_local_grid_v2_recon_test_release_v1.yaml`). Both are panel rows; the two
   *E. coli* build manifests stay on this machine (R-172, R-198), and no acquired file,
   placement ledger, or exclusion interval goes to `bioserver04`.
4. `tests/test_regulondb_restricted.py` fails if a restricted file becomes tracked.

## Owner actions

These need the project owner and cannot be settled in the repository:

1. Confirm that the acquisition falls under an accepted agreement, and record the
   date, since the term is one year.
2. Ask CCG-UNAM in writing whether the thesis and any data release may use the
   controls, because they were selected with an exclusion set built from RegulonDB
   and clause 3.2 restricts derivative works.
3. Ask the same contact whether aggregate statistics and TSS-support results may be
   published.
4. Cite the RegulonDB publication named in the terms in the thesis and papers.
