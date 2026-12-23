import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SCRIPTS = os.path.join(ROOT, "skills", "wrapped-anything", "scripts")
TESTS = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(TESTS, "fixtures")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, TESTS)


def run(script, *args, check=True):
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], capture_output=True, text=True,
                       timeout=600, env=dict(os.environ, TZ="UTC", PYTHONIOENCODING="utf-8"))
    if check and p.returncode != 0:
        raise AssertionError(f"{script} {args} failed ({p.returncode}):\n{p.stderr}\n{p.stdout[-2000:]}")
    return p


def run_json(*args):
    p = run("wrapped.py", "--tz", "UTC", *args, "--json", "--no-html")  # a test can pass its own --tz
    return json.loads(p.stdout)


def cards_by_label(recap):
    return {c["label"]: c for c in recap["cards"]}


def tmpdir():
    return tempfile.mkdtemp(prefix="wrapped-test-")
