import kiln_render as kiln

TWO_CHANNELS = [
    {"name": "DAPI", "color": "#0000ff", "visible": True, "window_center": 0.1, "window_width": 0.2},
    {"name": "GFP", "color": "#00ff00", "visible": True, "window_center": 0.3, "window_width": 0.2},
]


def parts(panel):
    top, single, rows, timeline = panel.children
    return single, rows, timeline


def test_single_channel_contrast_follows_the_view_both_ways():
    v = kiln.view("https://example.org/u")
    single, rows, _ = parts(kiln.controls(v))
    colormap, contrast = single.children
    assert single.layout.display == "flex" and not rows.children

    v.window_center, v.window_width = 0.4, 0.2  # as the browser does after fitting
    assert contrast.value == (0.3, 0.5)
    contrast.value = (0.1, 0.3)
    assert (round(v.window_center, 3), round(v.window_width, 3)) == (0.2, 0.2)
    colormap.value = "hot"
    assert v.colormap == "hot"


def test_one_row_per_channel_and_edits_reach_the_view():
    v = kiln.view("https://example.org/u")
    single, rows, _ = parts(kiln.controls(v))
    writes = []
    v.observe(lambda c: writes.append(c), names="channels")

    v.channels = TWO_CHANNELS  # the browser reports a multichannel dataset
    assert single.layout.display == "none" and len(rows.children) == 2
    shown, color, window = rows.children[1].children
    assert (shown.description, color.value, window.value) == ("GFP", "#00ff00", (0.2, 0.4))

    writes.clear()
    shown.value = False
    color.value = "#ff00ff"
    assert v.channels[1]["visible"] is False and v.channels[1]["color"] == "#ff00ff" and len(writes) == 2

    # The browser fits the contrast: the slider moves without writing back
    writes.clear()
    v.channels = [dict(c, window_center=0.5) for c in v.channels]
    assert rows.children[0].children[2].value == (0.4, 0.6) and len(writes) == 1

    # Another dataset: new rows; single-channel data: the single contrast comes back
    v.channels = [dict(TWO_CHANNELS[0], name="LaminB1")]
    assert [r.children[0].description for r in rows.children] == ["LaminB1"]
    v.channels = []
    assert single.layout.display == "flex" and not rows.children


def test_time_slider_only_for_time_series():
    v = kiln.view("https://example.org/u")
    _, _, timeline = parts(kiln.controls(v))
    assert timeline.layout.display == "none"
    v.timepoints = 40
    play, time = timeline.children
    assert timeline.layout.display == "flex" and time.max == play.max == 39


def test_set_channel_changes_one_field():
    v = kiln.view("https://example.org/u")
    v.channels = TWO_CHANNELS
    v.set_channel(0, visible=False)
    assert v.channels[0]["visible"] is False and v.channels[1] == TWO_CHANNELS[1]
