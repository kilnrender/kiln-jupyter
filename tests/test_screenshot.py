import kiln_render as kiln


def test_screenshot_writes_the_png_the_browser_sends(tmp_path):
    v = kiln.view("https://example.org/u")
    sent = []
    v.send = sent.append
    target = tmp_path / "view.png"
    v.screenshot(target)
    assert sent == [{"type": "screenshot"}]
    v._receive_screenshot(v, {"type": "screenshot"}, [memoryview(b"\x89PNG fake")])
    assert target.read_bytes() == b"\x89PNG fake"


def test_failed_screenshot_writes_nothing(tmp_path):
    v = kiln.view("https://example.org/u")
    v.send = lambda msg: None
    v.screenshot(tmp_path / "view.png")
    v._receive_screenshot(v, {"type": "screenshot"}, [])
    assert not (tmp_path / "view.png").exists()
