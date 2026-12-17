"""Story videos: the in-page recorder is present, and ffmpeg videos have the right size, codec and length."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

import fakedata as F
from helpers import SCRIPTS, run, tmpdir

import render

HAVE = bool(render.find_ffmpeg() and render.find_browser() and shutil.which("ffprobe"))


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_name",
                          "-of", "json", path], capture_output=True, text=True).stdout
    return json.loads(out)


class Filter(unittest.TestCase):
    def test_one_slide_per_card_change(self):
        f = render.video_filter(5, 3.0)
        self.assertEqual(f.count("xfade="), 4)
        offs = [float(x) for x in re.findall(r"offset=([\d.]+)", f)]
        self.assertEqual(offs, [round(i * (3.0 - render.VIDEO_FADE), 3) for i in range(1, 5)])
        self.assertAlmostEqual(render.video_length(5, 3.0), 5 * 3.0 - 4 * render.VIDEO_FADE)

    def test_single_card(self):
        f = render.video_filter(1)
        self.assertNotIn("xfade", f)
        self.assertIn("[c0]format=yuv420p[out]", f)

    def test_gif_is_small_and_still(self):
        f = render.video_filter(3, fmt="gif")
        self.assertIn("palettegen", f)
        self.assertIn("zoompan=z='1'", f)


class Page(unittest.TestCase):
    def test_every_recap_has_a_video_button(self):
        d = tmpdir()
        p = F.write_zip(os.path.join(d, "t.zip"), F.tinder())
        q = F.write_zip(os.path.join(d, "h.zip"), F.hinge())
        out = os.path.join(d, "page.html")
        run("wrapped.py", p, q, "--tz", "UTC", "-o", out)
        page = open(out, encoding="utf-8").read()
        self.assertIn("function makeVideo", page)
        self.assertIn("MediaRecorder", page)
        for app in ("tinder", "hinge"):
            self.assertIn(f"id='b-r-{app}'", page)
            self.assertIn(f"id='v-r-{app}'", page)


class NoTools(unittest.TestCase):
    def test_missing_ffmpeg_is_a_warning_not_a_crash(self):
        d = tmpdir()
        p = F.write_zip(os.path.join(d, "t.zip"), F.tinder())
        code = ("import sys; sys.path.insert(0, %r); import render; render.find_ffmpeg = lambda: None; "
                "import wrapped; sys.exit(wrapped.main(sys.argv[1:]))" % SCRIPTS)
        r = subprocess.run([sys.executable, "-c", code, p, "--tz", "UTC", "--no-html", "--json", "--video-dir", os.path.join(d, "v")],
                           capture_output=True, text=True, env=dict(os.environ, TZ="UTC"))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(any("ffmpeg" in w or "Chrome" in w for w in out["warnings"]), out["warnings"])
        self.assertNotIn("videos", out["outputs"])


@unittest.skipUnless(HAVE, "needs ffmpeg, ffprobe and Chrome/Chromium")
class Videos(unittest.TestCase):
    def test_mp4_story(self):
        d = tmpdir()
        p = F.write_zip(os.path.join(d, "t.zip"), F.tinder())
        out = json.loads(run("wrapped.py", p, "--tz", "UTC", "--no-html", "--json", "--video-dir", os.path.join(d, "v"),
                             "--seconds-per-card", "2").stdout)
        self.assertEqual(out["warnings"], [])
        [v] = out["outputs"]["videos"]
        self.assertTrue(v.endswith("tinder-2026-story.mp4"))
        info = probe(v)
        st = info["streams"][0]
        self.assertEqual((st["codec_name"], st["width"], st["height"]), ("h264", 1080, 1920))
        self.assertAlmostEqual(float(info["format"]["duration"]), out["outputs"]["video_seconds"][0], delta=0.2)
        self.assertLess(float(info["format"]["duration"]), 60, "Instagram stories cut at 60 seconds")

    def test_gif_story_and_png_dir_kept(self):
        d = tmpdir()
        p = F.write_zip(os.path.join(d, "t.zip"), F.goodreads())
        out = json.loads(run("wrapped.py", p, "--tz", "UTC", "--no-html", "--json", "--video-dir", os.path.join(d, "v"),
                             "--video-format", "gif", "--png-dir", os.path.join(d, "png")).stdout)
        [v] = out["outputs"]["videos"]
        self.assertTrue(v.endswith(".gif"))
        self.assertEqual(probe(v)["streams"][0]["width"], 360)
        self.assertEqual(out["outputs"]["png_count"], len([f for f in os.listdir(os.path.join(d, "png")) if f.endswith(".png")]))


if __name__ == "__main__":
    unittest.main()
