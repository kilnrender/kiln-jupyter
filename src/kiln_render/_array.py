"""A NumPy array as an in-memory OME-Zarr v0.5 store, laid out for Kiln.

Level 0 is the array itself; each further level halves every axis that is still longer than one
brick (box filter), down to a single brick. Chunks are cut from the levels when the browser asks
for them, so nothing is written to disk.
"""

import json

import numpy as np

BRICK = 64  # Kiln's logical brick size
CHUNK = 128  # a brick plus its border touches at most 8 chunks of this size
AXES = ("z", "y", "x")

def _kiln_dtype(dtype):
    """Kiln reads uint8, uint16, int16, float32 and float64; other numbers are converted."""
    dtype = np.dtype(dtype)
    if dtype.name in ("uint8", "uint16", "int16", "float32", "float64"):
        return dtype
    if dtype.kind == "b":
        return np.dtype(np.uint8)
    if dtype.name == "int8":
        return np.dtype(np.int16)
    if dtype.kind in "iuf":
        return np.dtype(np.float32)
    raise TypeError(f"Can't show an array of {dtype}; Kiln needs numbers")


def _halve(level, axes):
    """Box-filter ``level`` by 2 along ``axes``, repeating the last plane of odd axes."""
    out = level.astype(np.float32)
    for axis in axes:
        if out.shape[axis] % 2:
            out = np.concatenate([out, out.take([-1], axis=axis)], axis=axis)
        shape = list(out.shape)
        shape[axis : axis + 1] = [shape[axis] // 2, 2]
        out = out.reshape(shape).mean(axis=axis + 1)
    if level.dtype.kind in "iu":
        info = np.iinfo(level.dtype)
        out = np.clip(np.rint(out), info.min, info.max)
    return out.astype(level.dtype)


class ArrayStore:
    def __init__(self, array, scale=(1.0, 1.0, 1.0), unit=None, name="array"):
        array = np.asarray(array)
        if array.ndim != 3:
            raise ValueError(
                f"Expected a 3D array (z, y, x), got shape {array.shape}. "
                "Pick one channel or timepoint first, e.g. array[0]."
            )
        if len(scale) != 3 or not all(s > 0 for s in scale):
            raise ValueError(f"scale must be three positive voxel sizes (z, y, x), got {scale}")
        self.name = name
        self.levels = [np.ascontiguousarray(array, dtype=_kiln_dtype(array.dtype).newbyteorder("<"))]
        factors = [np.ones(3)]
        while True:
            shape = self.levels[-1].shape
            axes = [a for a in range(3) if shape[a] > BRICK]
            if not axes:
                break
            self.levels.append(_halve(self.levels[-1], axes))
            factors.append(factors[-1] * [2 if a in axes else 1 for a in range(3)])

        scale = np.asarray(scale, dtype=float)
        datasets = [
            {
                "path": str(i),
                "coordinateTransformations": [
                    {"type": "scale", "scale": (scale * f).tolist()},
                    # Box filtering moves each coarse voxel's centre by half its extent minus half a fine voxel
                    {"type": "translation", "translation": ((f - 1) / 2 * scale).tolist()},
                ],
            }
            for i, f in enumerate(factors)
        ]
        axes = [{"name": a, "type": "space", **({"unit": unit} if unit else {})} for a in AXES]
        ome = {"version": "0.5", "multiscales": [{"name": name, "axes": axes, "datasets": datasets}]}
        self._docs = {"zarr.json": {"zarr_format": 3, "node_type": "group", "attributes": {"ome": ome}}}
        for i, level in enumerate(self.levels):
            self._docs[f"{i}/zarr.json"] = {
                "zarr_format": 3,
                "node_type": "array",
                "shape": list(level.shape),
                "data_type": level.dtype.name,
                "chunk_grid": {"name": "regular", "configuration": {"chunk_shape": self._chunk_shape(level)}},
                "chunk_key_encoding": {"name": "default", "configuration": {"separator": "/"}},
                "fill_value": 0,
                "codecs": [{"name": "bytes", "configuration": {"endian": "little"}}],
                "dimension_names": list(AXES),
            }

    @staticmethod
    def _chunk_shape(level):
        return [min(CHUNK, n) for n in level.shape]

    def get(self, key):
        """Bytes of ``key`` in the store, or None if there is no such key."""
        if key in self._docs:
            return json.dumps(self._docs[key]).encode()
        parts = key.split("/")
        if len(parts) != 5 or parts[1] != "c" or not parts[0].isdigit() or int(parts[0]) >= len(self.levels):
            return None
        level = self.levels[int(parts[0])]
        chunk = self._chunk_shape(level)
        try:
            index = [int(p) for p in parts[2:]]
        except ValueError:
            return None
        if any(i < 0 or i * c >= n for i, c, n in zip(index, chunk, level.shape)):
            return None
        block = level[tuple(slice(i * c, (i + 1) * c) for i, c in zip(index, chunk))]
        if list(block.shape) != chunk:
            # Edge chunks are stored at full size, padded with the fill value
            padded = np.zeros(chunk, dtype=level.dtype)
            padded[tuple(slice(0, n) for n in block.shape)] = block
            block = padded
        return block.tobytes()
