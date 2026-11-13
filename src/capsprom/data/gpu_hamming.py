"""Exact cross-dataset Hamming pairs on either strand, computed as one-hot matrix products.

For one-hot windows of length L, ``q @ t.T`` counts matching positions, so the Hamming
distance is ``L - matches``. Counts are integers at most L and are exact in float16 as
well as float32. Only pairs ``i < j`` from different groups are returned, matching
``homology_grouping.hamming_edges`` restricted to cross-group pairs.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence

import numpy as np
import torch

_CODE = np.full(256, 255, dtype=np.uint8)
for _index, _base in enumerate(b"ACGT"):
    _CODE[_base] = _index


def _encode(sequences: Sequence[str]) -> np.ndarray:
    lengths = {len(s) for s in sequences}
    if len(lengths) != 1:
        raise ValueError("sequences must be non-empty and of equal length")
    codes = _CODE[np.frombuffer("".join(sequences).encode("ascii"), dtype=np.uint8)].reshape(len(sequences), -1)
    if (codes == 255).any():
        raise ValueError("sequences must contain only A, C, G, T")
    return codes


def _one_hot(codes: np.ndarray, device: torch.device, dtype: torch.dtype) -> torch.Tensor:
    tensor = torch.as_tensor(codes, dtype=torch.long, device=device)
    return torch.nn.functional.one_hot(tensor, 4).reshape(len(codes), -1).to(dtype)


def cross_group_hamming_pairs(
    sequences: Sequence[str],
    groups: Sequence[int],
    max_distance: int,
    *,
    block: int = 4096,
    column_block: int = 32768,
    row_start: int = 0,
    row_stop: int | None = None,
    device: str | torch.device | None = None,
) -> Iterator[tuple[int, int, int, np.ndarray]]:
    """Yield ``(begin, end, rows, pairs)`` per row block; ``pairs`` holds ``(i, j, distance)`` with ``i < j``.

    The distance is the smaller of the forward and reverse-complement distances of ``j``.
    ``row_start`` and ``row_stop`` select row blocks so that a caller can resume.
    """

    if len(groups) != len(sequences):
        raise ValueError("groups and sequences differ in length")
    codes = _encode(sequences)
    device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
    dtype = torch.float16 if device.type == "cuda" else torch.float32
    length = codes.shape[1]
    forward = _one_hot(codes, device, dtype)
    reverse = _one_hot((3 - codes)[:, ::-1].copy(), device, dtype)
    group = torch.as_tensor(np.asarray(groups), device=device)
    stop = len(sequences) if row_stop is None else min(row_stop, len(sequences))
    total = len(sequences)
    for begin in range(row_start, stop, block):
        end = min(begin + block, stop)
        query = forward[begin:end]
        rows = torch.arange(begin, end, device=device)[:, None]
        found = []
        for left in range(begin, total, column_block):
            right = min(left + column_block, total)
            matches = torch.maximum(query @ forward[left:right].T, query @ reverse[left:right].T)
            distance = length - matches.round().to(torch.int16)
            cols = torch.arange(left, right, device=device)[None, :]
            keep = (distance <= max_distance) & (cols > rows) & (group[begin:end, None] != group[None, left:right])
            r, c = torch.nonzero(keep, as_tuple=True)
            found.append(torch.stack((r + begin, c + left, distance[r, c].to(torch.long)), dim=1).cpu())
        yield begin, end, end - begin, torch.cat(found).numpy()
