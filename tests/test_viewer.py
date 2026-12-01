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


def test_keyword_arguments_set_fields():
    v = kiln.view("u", mode="mip", colormap="hot", window_center=0.4, camera=[0, 1, 2, 0, 0, 0])
    assert (v.mode, v.colormap, v.window_center, v.camera) == ("mip", "hot", 0.4, [0, 1, 2, 0, 0, 0])


def test_rejects_unknown_mode():
    with pytest.raises(traitlets.TraitError):
        kiln.view("u", mode="volume")


def test_frontend_module_ships_with_package():
    source = (pathlib.Path(kiln.__file__).parent / "widget.js").read_text()
    assert "export default" in source and "kiln-render@" in source


def test_auto_contrast_asks_the_browser():
    v = kiln.view("u")
    sent = []
    v.send = sent.append
    v.auto_contrast()
    assert sent == [{"type": "auto-contrast"}]
