"""Kiln in Jupyter: stream and explore large OME-Zarr volumes with WebGPU."""

import importlib.metadata
import os
import pathlib

import anywidget
import traitlets

from ._serve import local_url

try:
    __version__ = importlib.metadata.version("kiln-render")
except importlib.metadata.PackageNotFoundError:
    __version__ = "unknown"

__all__ = ["Viewer", "view"]

MODES = ("dvr", "mip", "iso", "slice")
COLORMAPS = ("grayscale", "grayscale-inverted", "hot", "cool", "viridis", "plasma", "coolwarm", "seismic")
UP_AXES = ("x", "y", "z", "-x", "-y", "-z")


class Viewer(anywidget.AnyWidget):
    """A Kiln view of one OME-Zarr dataset.

    All fields sync both ways: set them from Python to change the view.
    ``camera`` also follows the mouse, and ``status`` is set by the browser.
    """

    _esm = pathlib.Path(__file__).parent / "widget.js"

    url = traitlets.Unicode(help="URL or local path of an OME-Zarr image").tag(sync=True)
    mode = traitlets.Enum(MODES, default_value="dvr").tag(sync=True)
    colormap = traitlets.Enum(COLORMAPS, default_value="grayscale").tag(sync=True)
    window_center = traitlets.Float(None, allow_none=True, help="0–1; None fits it to the data").tag(sync=True)
    window_width = traitlets.Float(None, allow_none=True, help="0–1; None fits it to the data").tag(sync=True)
    up = traitlets.Enum(UP_AXES, default_value="-y", help="Volume axis that points up").tag(sync=True)
    camera = traitlets.List(
        traitlets.Float(), default_value=[], help="[rotation x, rotation y, distance, target x, y, z]"
    ).tag(sync=True)
    height = traitlets.Int(480, help="Height in pixels").tag(sync=True)
    status = traitlets.Unicode("", help="Loading state or error, set by the browser").tag(sync=True)

    def __init__(self, url, **kwargs):
        super().__init__(url=os.fspath(url), **kwargs)

    @traitlets.validate("url")
    def _serve_local_paths(self, proposal):
        # The browser can't read local files, so a local path is served over 127.0.0.1
        url = proposal["value"]
        return url if not url or "://" in url else local_url(url)

    def auto_contrast(self) -> None:
        """Fit the window to the data: the 0.5–99.5th percentile of the coarsest level."""
        self.send({"type": "auto-contrast"})

    _screenshot_paths = None

    def screenshot(self, path="kiln.png") -> None:
        """Save the view as a PNG file.

        The browser sends the image once this cell has finished, so the file appears right after it.
        The view must be shown in the notebook.
        """
        if self._screenshot_paths is None:
            self._screenshot_paths = []
            self.on_msg(self._receive_screenshot)
        self._screenshot_paths.append(str(path))
        self.send({"type": "screenshot"})

    def _receive_screenshot(self, _widget, content, buffers):
        if content.get("type") != "screenshot" or not self._screenshot_paths:
            return
        path = self._screenshot_paths.pop(0)
        if buffers:
            pathlib.Path(path).write_bytes(bytes(buffers[0]))


def view(url, **kwargs) -> Viewer:
    """Open an OME-Zarr URL or local path in Kiln. Keyword arguments set the fields of :class:`Viewer`."""
    return Viewer(url, **kwargs)
