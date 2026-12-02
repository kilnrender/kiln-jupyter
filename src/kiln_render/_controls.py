"""Ready-made ipywidgets controls for a Kiln view."""

import contextlib

import ipywidgets as w


# Kiln windows are centre and width (0–1); the sliders show the range from low to high


def _window(lo_hi):
    lo, hi = lo_hi
    return {"window_center": round((lo + hi) / 2, 4), "window_width": round(max(hi - lo, 0.001), 4)}


def _range(center, width):
    return (round(max(center - width / 2, 0.0), 4), round(min(center + width / 2, 1.0), 4))


def controls(v) -> w.VBox:
    """Controls for ``v``: render mode, contrast and colours, channels, time, auto contrast and reset view.

    Single-channel data gets a colour map and one contrast range; multichannel data one row per
    channel (shown, colour, contrast). The time slider appears for time series. The controls follow
    the view when it opens another dataset.
    """
    syncing = []  # non-empty while one side updates the other, so neither reacts to its own echo

    @contextlib.contextmanager
    def sync():
        syncing.append(1)
        try:
            yield
        finally:
            syncing.pop()

    mode = w.Dropdown(options=v.traits()["mode"].values, description="Mode")
    w.link((v, "mode"), (mode, "value"))
    auto = w.Button(description="Auto contrast")
    auto.on_click(lambda _: v.auto_contrast())
    reset = w.Button(description="Reset view")
    reset.on_click(lambda _: setattr(v, "camera", []))

    colormap = w.Dropdown(options=v.traits()["colormap"].values, description="Colours")
    w.link((v, "colormap"), (colormap, "value"))
    contrast = w.FloatRangeSlider(min=0, max=1, step=0.001, description="Contrast", readout_format=".3f")
    single = w.HBox([colormap, contrast])

    def contrast_from_view(_=None):
        if v.window_center is None or v.window_width is None or syncing:
            return
        with sync():
            contrast.value = _range(v.window_center, v.window_width)

    def contrast_to_view(change):
        if syncing:
            return
        with sync():
            v.window_center, v.window_width = _window(change["new"]).values()

    v.observe(contrast_from_view, names=["window_center", "window_width"])
    contrast.observe(contrast_to_view, names="value")
    contrast_from_view()

    rows = w.VBox()

    def channel_row(index, channel):
        shown = w.Checkbox(value=channel["visible"], description=channel["name"], indent=False, layout={"width": "180px"})
        color = w.ColorPicker(value=channel["color"], concise=True, layout={"width": "36px"})
        window = w.FloatRangeSlider(
            value=_range(channel["window_center"], channel["window_width"]),
            min=0, max=1, step=0.001, readout_format=".3f", layout={"width": "400px"},
        )

        def write(**fields):
            if syncing:
                return
            with sync():
                v.set_channel(index, **fields)

        shown.observe(lambda c: write(visible=c["new"]), names="value")
        color.observe(lambda c: write(color=c["new"]), names="value")
        window.observe(lambda c: write(**_window(c["new"])), names="value")
        return w.HBox([shown, color, window])

    def channels_from_view(_=None):
        if syncing:
            return
        same_channels = [r.children[0].description for r in rows.children] == [c["name"] for c in v.channels]
        if not same_channels:
            rows.children = [channel_row(i, c) for i, c in enumerate(v.channels)]
        else:
            with sync():
                for row, c in zip(rows.children, v.channels):
                    shown, color, window = row.children
                    shown.value, color.value = c["visible"], c["color"]
                    window.value = _range(c["window_center"], c["window_width"])
        single.layout.display = "none" if v.channels else "flex"

    v.observe(channels_from_view, names="channels")
    channels_from_view()

    play = w.Play(interval=400)
    time = w.IntSlider(description="Time")
    w.jslink((play, "value"), (time, "value"))
    w.jslink((v, "timepoint"), (time, "value"))
    timeline = w.HBox([play, time])

    def timeline_from_view(_=None):
        play.max = time.max = max(v.timepoints - 1, 0)
        timeline.layout.display = "flex" if v.timepoints > 1 else "none"

    v.observe(timeline_from_view, names="timepoints")
    timeline_from_view()

    return w.VBox([w.HBox([mode, auto, reset]), single, rows, timeline])
