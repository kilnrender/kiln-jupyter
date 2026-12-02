import pathlib

import pytest
import traitlets

import kiln_render as kiln


def test_defaults():
    v = kiln.view("https://example.org/data.ome.zarr")
    assert v.url == "https://example.org/data.ome.zarr"
    assert (v.mode, v.colormap, v.up) == ("dvr", "grayscale", "-y")
    assert v.window_center is None and v.window_width is None
    assert v.camera == []
    assert (v.timepoint, v.timepoints) == (0, 1)


def test_keyword_arguments_set_fields():
    v = kiln.view("https://example.org/u", mode="mip", colormap="hot", window_center=0.4, camera=[0, 1, 2, 0, 0, 0])
    assert (v.mode, v.colormap, v.window_center, v.camera) == ("mip", "hot", 0.4, [0, 1, 2, 0, 0, 0])


def test_rejects_unknown_mode():
    with pytest.raises(traitlets.TraitError):
        kiln.view("https://example.org/u", mode="volume")


def test_frontend_module_ships_with_package():
    source = (pathlib.Path(kiln.__file__).parent / "widget.js").read_text()
    assert "export default" in source and "kiln-render@" in source


def test_auto_contrast_asks_the_browser():
    v = kiln.view("https://example.org/u")
    sent = []
    v.send = sent.append
    v.auto_contrast()
    assert sent == [{"type": "auto-contrast"}]


def test_local_path_is_served_with_ranges_and_cors(tmp_path):
    import urllib.error
    import urllib.request

    dataset = tmp_path / "cells.ome.zarr"
    dataset.mkdir()
    (dataset / "zarr.json").write_text('{"zarr_format": 3}')
    (tmp_path / "secret.txt").write_text("not part of the dataset")

    v = kiln.view(dataset)
    assert v.url.startswith("http://127.0.0.1:") and v.url.endswith("/cells.ome.zarr")

    with urllib.request.urlopen(v.url + "/zarr.json") as r:
        assert r.read() == b'{"zarr_format": 3}'
        assert r.headers["Access-Control-Allow-Origin"] == "*"
    with urllib.request.urlopen(urllib.request.Request(v.url + "/zarr.json", headers={"Range": "bytes=2-6"})) as r:
        assert r.status == 206 and r.read() == b"zarr_"

    base = v.url.rsplit("/", 2)[0]
    for bad in (v.url + "/../secret.txt", base + "/wrong-token/cells.ome.zarr/zarr.json"):
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(bad)


def test_missing_local_path_raises():
    with pytest.raises(FileNotFoundError):
        kiln.view("/no/such/dataset.ome.zarr")
