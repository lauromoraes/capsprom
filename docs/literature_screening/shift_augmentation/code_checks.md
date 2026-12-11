# Shift augmentation in genomic models: code checks

Read on 2026-12-11 (UTC) from shallow clones, because the papers' Methods pages were not reachable (Kelley et al. 2018
and the BPNet preprint returned HTTP 403; the Nature Genetics page requires a login). Values are code defaults or
configuration files, not statements of what each paper used. Archived copies (owner approval 2026-12-11):
bioserver04 `/mnt/data/dprom/external_code/<owner>__<repo>@<commit>/`, each with `SOURCE.txt` and `SHA256SUMS`.

| Repository | Commit | File:line | Value read |
|---|---|---|---|
| https://github.com/kundajelab/bpnet (MIT) | f4593eedca51741f25b8c5cc0c0d647faf8c8a3c | `bpnet/cli/argparsers.py:112-115` | `--max-jitter` default 128 (random offset of the peak from the window centre, up to ±128 bp) |
| same | same | `bpnet/cli/argparsers.py:118-120` | `--reverse-complement-augmentation`, off unless the flag is given |
| https://github.com/calico/basenji (Apache-2.0) | 06ce5d387e20b47184d05433b3983163c5f923cd | `manuscripts/basset/params_basset.json:15-16` | `augment_rc` true, `augment_shift` 3 |
| same | same | `manuscripts/enformer/params_enformer.json:18-19` | `augment_rc` true, `augment_shift` 3 (Calico reimplementation, not the DeepMind original) |
| same | same | `manuscripts/saluki/params.json:18` | `augment_shift` 3 |
| same | same | `manuscripts/akita/params.json:16-17` | `augment_rc` true, `augment_shift` 11 |
| same | same | `manuscripts/genome_research2018/params.txt`, `manuscripts/cross2020/params_human.json` | no augmentation keys: the Basenji (2018) and Basenji2 settings are not recorded in the repository |

Not checked in code: ChromBPNet `--max-jitter` default 500, read only from its wiki
(https://github.com/kundajelab/chrombpnet/wiki/ChromBPNet-training).
