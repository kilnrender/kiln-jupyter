# kiln-jupyter

Jupyter widget for [Kiln](https://kilnrender.com): stream and explore large OME-Zarr volumes in your notebook with WebGPU.

```bash
pip install git+https://github.com/kilnrender/kiln-jupyter
```

```python
import kiln_render as kiln

v = kiln.view(
    "https://ome-zarr-scivis.s3.us-east-1.amazonaws.com/v0.5/96x2/kingsnake.ome.zarr",
    mode="mip", colormap="hot", up="y",
)
v
```

Every field syncs both ways. Set it from Python to change the view; `camera` also follows the mouse.

```python
v.mode = "dvr"
v.auto_contrast()  # fit the window to the data, e.g. after changing url
v.camera  # [rotation x, rotation y, distance, target x, y, z]
```

| Field | Values |
|---|---|
| `url` | OME-Zarr image URL |
| `mode` | `dvr`, `mip`, `iso`, `slice` |
| `colormap` | `grayscale`, `grayscale-inverted`, `hot`, `cool`, `viridis`, `plasma`, `coolwarm`, `seismic` |
| `window_center`, `window_width` | 0–1; `None` fits it to the data once loaded |
| `up` | volume axis that points up: `x`, `y`, `z`, `-x`, `-y`, `-z` |
| `camera` | orbit state, as in Kiln's `cam` URL parameter |
| `height` | pixels |
| `status` | loading state or error, set by the browser |

See [examples/quickstart.ipynb](examples/quickstart.ipynb).

## Requirements

- A browser with WebGPU, such as Chrome or Edge.
- The browser reads the data, so the URL must be reachable from it and allow cross-origin requests.
- Kiln itself is loaded from jsDelivr at a pinned version (`KILN_URL` in `src/kiln_render/widget.js`), so the browser needs internet access.

## License

Apache-2.0
