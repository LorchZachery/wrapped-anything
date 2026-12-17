"""--hide-names must keep real names out of everything it writes, notes included."""
import os
import subprocess
import sys
import unittest

from helpers import SCRIPTS, tmpdir


class HideNames(unittest.TestCase):
    def test_notes_and_outputs_have_no_real_names(self):
        d = tmpdir()
        chat = os.path.join(d, "WhatsApp Chat with Sam Rivera.txt")
        with open(chat, "w", encoding="utf-8") as f:  # ambiguous 03/04/24 dates trigger the date-order note
            f.write("".join(f"0{m}/0{m + 1}/24, 9:1{m} PM - {who}: hi\n" for m in range(1, 8) for who in ("Sam Rivera", "Alex")))
        md, html = os.path.join(d, "out.md"), os.path.join(d, "out.html")
        p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "wrapped.py"), chat, "--hide-names", "--me", "Bob",
                            "--year", "2024", "--out", html], capture_output=True, text=True, timeout=120,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(html, encoding="utf-8") as f:
            text = p.stdout + f.read()
        for name in ("Sam", "Rivera", "Alex"):
            self.assertNotIn(name, text)


if __name__ == "__main__":
    unittest.main()
