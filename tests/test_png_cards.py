"""A browser that fails must not leave an old card counted as a new one."""
import os
import unittest

from helpers import tmpdir
import render  # noqa: E402  (helpers puts scripts/ on the path)


class StalePng(unittest.TestCase):
    def test_failed_browser_is_not_success(self):
        d = tmpdir()
        svg, png = os.path.join(d, "card.svg"), os.path.join(d, "card.png")
        with open(svg, "w", encoding="utf-8") as f:
            f.write("<svg xmlns='http://www.w3.org/2000/svg'/>")
        with open(png, "wb") as f:
            f.write(b"old card from last year")
        self.assertFalse(render.svg_to_png(svg, png, "/usr/bin/false"))


if __name__ == "__main__":
    unittest.main()
