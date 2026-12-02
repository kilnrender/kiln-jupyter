import json
import urllib.error
import urllib.request

import numpy as np
import pytest

import kiln_render as kiln


def fetch(url):
    with urllib.request.urlopen(url) as r:
        return r.read()


def fetch_json(url):
    return json.loads(fetch(url))


def test_array_is_served_as_ome_zarr_with_a_pyramid():
    data = np.arange(300 * 130 * 20, dtype=np.uint16).reshape(300, 130, 20)
    v = kiln.view(data, scale=(2.0, 0.5, 0.5), unit="micrometer", name="cells")
    assert v.url.endswith("/cells")

    group = fetch_json(v.url + "/zarr.json")
    multiscales = group["attributes"]["ome"]["multiscales"][0]
    assert group["attributes"]["ome"]["version"] == "0.5"
    assert [a["unit"] for a in multiscales["axes"]] == ["micrometer"] * 3

    shapes = [fetch_json(f"{v.url}/{d['path']}/zarr.json")["shape"] for d in multiscales["datasets"]]
    # Axes longer than a brick halve until everything fits one brick; short axes stay
    assert shapes == [[300, 130, 20], [150, 65, 20], [75, 33, 20], [38, 33, 20]]
    scales = [d["coordinateTransformations"][0]["scale"] for d in multiscales["datasets"]]
    assert scales == [[2.0, 0.5, 0.5], [4.0, 1.0, 0.5], [8.0, 2.0, 0.5], [16.0, 2.0, 0.5]]


def test_chunks_hold_the_array_and_edge_chunks_are_padded():
    data = np.random.default_rng(0).integers(0, 255, (150, 140, 30), dtype=np.uint8)
    v = kiln.view(data)
    meta = fetch_json(v.url + "/0/zarr.json")
    assert meta["chunk_grid"]["configuration"]["chunk_shape"] == [128, 128, 30]
    assert meta["data_type"] == "uint8"

    first = np.frombuffer(fetch(v.url + "/0/c/0/0/0"), np.uint8).reshape(128, 128, 30)
    assert np.array_equal(first, data[:128, :128])
    edge = np.frombuffer(fetch(v.url + "/0/c/1/1/0"), np.uint8).reshape(128, 128, 30)
    assert np.array_equal(edge[:22, :12], data[128:, 128:]) and not edge[22:].any()

    with pytest.raises(urllib.error.HTTPError):
        fetch(v.url + "/0/c/2/0/0")


@pytest.mark.parametrize(
    ("dtype", "served"),
    [(bool, "uint8"), (np.int8, "int16"), (np.int32, "float32"), (">u2", "uint16"), (np.float64, "float64")],
)
def test_types_kiln_cannot_read_are_converted(dtype, served):
    data = np.ones((4, 4, 4), dtype=dtype)
    v = kiln.view(data)
    assert fetch_json(v.url + "/0/zarr.json")["data_type"] == served
    assert np.frombuffer(fetch(v.url + "/0/c/0/0/0"), "<" + np.dtype(served).str[1:])[0] == 1


def test_only_3d_arrays():
    with pytest.raises(ValueError, match="3D"):
        kiln.view(np.zeros((2, 4, 4, 4)))


def test_scale_is_for_arrays_only():
    with pytest.raises(TypeError):
        kiln.view("https://example.org/u", scale=(1, 1, 1))


def test_closing_or_replacing_the_url_stops_serving_the_array():
    v = kiln.view(np.zeros((8, 8, 8), np.uint8))
    url = v.url
    fetch(url + "/zarr.json")
    v.url = "https://example.org/other.ome.zarr"
    with pytest.raises(urllib.error.HTTPError):
        fetch(url + "/zarr.json")

    w = kiln.view(np.zeros((8, 8, 8), np.uint8))
    url = w.url
    w.close()
    with pytest.raises(urllib.error.HTTPError):
        fetch(url + "/zarr.json")
