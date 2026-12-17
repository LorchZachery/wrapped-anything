"""Fuzzing: mutate every synthetic export many ways (drop keys, wrong types, nulls, junk strings, cut files)
and check the scripts either work or fail with a clean message, never a crash."""
import contextlib
import copy
import io
import json
import os
import random
import unittest

import fakedata as F
from helpers import tmpdir
import wrapped
from wrappedkit import WrappedError

INTENSITY = float(os.environ.get("FUZZ_INTENSITY", "1"))
JUNK = [None, "", "null", 0, -1, 1e308, "2026-13-45", "💥" * 3, [], {}, "Ã©", True, "1/1/1", "\x00", "9" * 40]


def mutate_obj(o, r, depth=0):
    if isinstance(o, dict):
        o = dict(o)
        for k in list(o):
            roll = r.random()
            if roll < 0.08 * INTENSITY:
                del o[k]
            elif roll < 0.16 * INTENSITY:
                o[k] = r.choice(JUNK)
            else:
                o[k] = mutate_obj(o[k], r, depth + 1)
        return o
    if isinstance(o, list):
        out = []
        for x in o:
            roll = r.random()
            if roll < 0.05 * INTENSITY:
                continue
            if roll < 0.09 * INTENSITY:
                out.append(r.choice(JUNK))
            else:
                out.append(mutate_obj(x, r, depth + 1) if r.random() < 0.3 * INTENSITY else x)
        return out
    if isinstance(o, str) and r.random() < 0.05:
        return r.choice([s for s in JUNK if isinstance(s, str)])
    return o


def mutate_text(t, r):
    lines = t.split("\n")
    out = []
    for ln in lines:
        roll = r.random()
        if roll < 0.03:
            continue
        if roll < 0.06:
            out.append(str(r.choice(JUNK)))
        elif roll < 0.09 and ln:
            i = r.randrange(len(ln))
            out.append(ln[:i] + r.choice([",", '"', ";", "\t", ":", " - "]) + ln[i:])
        else:
            out.append(ln)
    if r.random() < 0.3:
        out = out[: max(1, int(len(out) * r.random()))]
    return "\n".join(out)


def call(path, *args):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        try:
            return wrapped.main([path, "--no-html", "--tz", "UTC", "--all-time", *args])
        except WrappedError:
            return 1


class Fuzz(unittest.TestCase):
    ROUNDS = int(os.environ.get("FUZZ_ROUNDS", "12"))

    def test_mutated_exports_never_crash(self):
        d = tmpdir()
        base = {n: F.BUILDERS[n](r=F.rng(100 + i)) for i, n in enumerate(F.BUILDERS)}
        # keep fuzz inputs small so many rounds run quickly
        for n, files in base.items():
            for k, v in files.items():
                if isinstance(v, list):
                    files[k] = v[:300]
                elif isinstance(v, str):
                    files[k] = "\n".join(v.split("\n")[:300])
        for seed in range(self.ROUNDS):
            r = random.Random(seed)
            for n, files in base.items():
                mutated = {}
                for k, v in files.items():
                    if isinstance(v, bytes):  # SQLite history: flip bytes past the header, sometimes cut it short
                        b = bytearray(v)
                        for _ in range(r.randint(1, 40)):
                            i = r.randrange(100, len(b))
                            b[i] = r.randrange(256)
                        mutated[k] = bytes(b[: r.randrange(100, len(b))] if r.random() < 0.15 else b)
                    elif isinstance(v, str):
                        mutated[k] = mutate_text(v, r)
                    else:
                        txt = json.dumps(mutate_obj(copy.deepcopy(v), r))
                        if r.random() < 0.1:
                            txt = txt[: r.randrange(1, len(txt) + 1)]
                        mutated[k] = txt
                p = F.write_zip(os.path.join(d, f"{n}-{seed}.zip"), mutated)
                try:
                    call(p)
                    call(p, "--year", str(F.YEAR), "--hide-names")
                except SystemExit as e:  # argparse errors only
                    self.assertIn(e.code, (0, 1, 2))
                except Exception as e:  # noqa: BLE001
                    self.fail(f"{n} seed {seed}: {type(e).__name__}: {e}")

    def test_random_bytes_with_real_names(self):
        d = tmpdir()
        r = random.Random(7)
        names = ["NetflixViewingHistory.csv", "CONTENT_INTERACTION/ViewingActivity.csv", "watch-history.json",
                 "watch-history.html", "Streaming_History_Audio_0.json", "activities.csv", "goodreads_library_export.csv",
                 "diary.csv", "data.json", "matches.json", "your_instagram_activity/messages/inbox/a_1/message_1.json",
                 "your_instagram_activity/likes/liked_posts.json", "user_data_tiktok.json", "WhatsApp Chat with X.txt",
                 "messages/c1/messages.json", "messages/index.json", "random.csv", "Default/History", "places.sqlite",
                 "Library.xml"]
        for i in range(60):
            files = {}
            for n in r.sample(names, 3):
                files[n] = bytes(r.randrange(256) for _ in range(r.randrange(0, 3000)))
            p = F.write_zip(os.path.join(d, f"bytes-{i}.zip"), files)
            try:
                call(p)
            except Exception as e:  # noqa: BLE001
                self.fail(f"round {i}: {type(e).__name__}: {e}")


if __name__ == "__main__":
    unittest.main()
