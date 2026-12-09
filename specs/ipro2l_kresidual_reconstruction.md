# iPro2L-Kresidual: clean-room reconstruction from the article

Reconstruction of the stage-1 (promoter versus non-promoter) model of Li, Li, Sheng and Chen
(2025), *iPro2L-Kresidual: a high-performance promoter identification model for sequence
nonlinearity and context mining*, Genes 16(12):1412, doi:10.3390/genes16121412, read at
https://www.mdpi.com/2073-4425/16/12/1412 on 2026-12-09.

## Provenance and licence

- Written from the article text only. The authors' repository
  (github.com/lsc-csl/iPro2L-Kresidual) has no licence, and the authors removed its model code on
  2026-06-12. No code from it, including its git history, was read or used.
- Status: reference implementation and candidate future baseline. It is not a contract arm, and
  no result from it has been produced.
- It is not a reproduction of the published numbers. The article leaves most sizes unstated
  (below), so any score from this code is a score of this reconstruction.

## What the article states

| Part | Stated | Source |
| --- | --- | --- |
| Encoding | one-hot (4) and NCP (3: purine, amino, weak H-bond) "hybrid" | 2.2 |
| Multi-scale block | four parallel 1D convolutions, kernels 3, 5, 7, 9; merged; batch norm; max pooling; then Conv1d k=3, 128 filters, ReLU | 2.3.1 |
| Kresidual block | main path Conv1d → BN → ReLU → KANLinear (B-spline + linear base); shortcut 1×1 Conv1d → BN; output ReLU(main + shortcut); 4 blocks | 2.3.2, Fig. 4 |
| KAN grid | adaptive grid update disabled in the final model (it did not converge) | Conclusions |
| Encoder | Q, K, V from GRU-style gated updates, run forward and backward, combined linearly; scaled dot-product attention; 4 heads; then parallel convolutions, linear, layer norm; 4 encoder blocks | 2.3.3, Alg. 1, Table 3 |
| Pooling | "parallel pooling" before the output | Fig. 1 |
| Loss | binary cross-entropy with label smoothing ε plus λ‖ŷ‖² | 2.3.4 |
| Training | Adam, batch 30, dropout and batch norm, early stopping on the loss | 2.4, Conclusions |
| Benchmark | Xiao et al. 2019: 3,382 promoters, 3,382 non-promoters, 81 bp, CD-HIT 85 % | 2.1 |
| Reported stage 1, 5-fold CV | Sn 0.9385, Sp 0.9473, Acc 0.9428, MCC 0.8858 | Table 4 |

## Choices for what the article leaves open

Each is a default of `IPro2LKresidualConfig` and can be changed.

| Open point | Choice | Reason |
| --- | --- | --- |
| Hybrid encoding | concatenation, 7 channels per base | implied by "hybrid" |
| Filters per multi-scale branch | 32 each, `same` padding, concatenated (128) | "different numbers" unstated; equal counts keep the merge simple |
| Pooling | max pool 2, stride 2 | unstated |
| KANLinear | B-spline order 3, 5 grid intervals on [−1, 1], SiLU base (efficient-KAN form, Liu et al. 2024), applied per position over channels; width 128 → 128 | unstated; standard KAN defaults |
| Kresidual conv | kernel 3, 128 filters | unstated |
| GRU for Q/K/V | one bidirectional `nn.GRU` per Q, K and V, hidden 64 per direction, directions combined by a linear map to d_model | Algorithm 1: forward and backward passes, linear combination |
| d_model, FFN | 128; "parallel convolutions" as Conv1d k=1 and k=3 summed, then linear | unstated |
| Residuals and norm in the encoder | post-norm residual after attention and after the FFN | "standard steps" |
| Dropout | 0.1 in the encoder, 0.3 before the output | unstated |
| Parallel pooling | global average and global max, concatenated | Fig. 1 label |
| Head | Linear(256, 64), ReLU, Linear(64, 1), logit | unstated |
| ε, λ | 0.1 and 1e-4 | unstated |
| Learning rate, epochs | not fixed here (trainer's choice) | unstated |

## Use

```python
from capsprom.models.ipro2l_kresidual import IPro2LKresidual, encode_hybrid, regularized_smooth_bce
model = IPro2LKresidual()
logits = model(encode_hybrid(["ACGT" * 20 + "A"]))
```

Using it as a baseline in a study needs that study's own contract, with these choices fixed and a
search over the open sizes if wanted.
