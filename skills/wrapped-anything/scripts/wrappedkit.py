"""Shared plumbing for wrapped-anything: reading exports, the Event record, time handling.

Python 3.9+ standard library only. Nothing here touches the network.

An Event is a plain dict:
    source   app id, e.g. "netflix"
    kind     what happened: watch, listen, activity, read, message, like, swipe, match, ...
    at       timezone-aware datetime (converted to the user's zone before stats)
    title    the thing (episode, song, video, book, chat name...), may be ""
    group    what it belongs to (show, artist, channel, author, chat, activity type...), may be ""
    seconds  duration in seconds, or None when the export has none
    amount   dict of numbers with units, e.g. {"distance_m": 5012.3}, may be empty
    count    how many things this record stands for (default 1; daily totals use more)
    extra    small dict of app-specific fields
    date_only  True when the export gives a date but no time of day
"""
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import zipfile

VERSION = "1.9.0"
UTC = dt.timezone.utc
MAX_NESTED_ZIP_BYTES = 4 * 1024 ** 3
MAX_TAR_MEMBER_BYTES = 256 * 1024 ** 2
# Folders that hold dependencies or build output, never an app export. Skipped to keep big code folders fast.
SKIP_DIRS = {"node_modules", ".venv", "venv", "__pycache__", ".tox", ".gradle", ".idea", "Pods", "DerivedData",
             ".next", ".cache", ".mypy_cache", ".pytest_cache"}
_TEMP_DIRS = []


class WrappedError(Exception):
    """Bad input: shown to the user; the script exits with code 1."""


def event(source, kind, at, title="", group="", seconds=None, amount=None, count=1, extra=None, date_only=False):
    """date_only=True: the export has a calendar date but no time of day (kept as that date in any zone)."""
    return {"source": source, "kind": kind, "at": at, "title": clean(title), "group": clean(group),
            "seconds": seconds, "amount": amount or {}, "count": count, "extra": extra or {},
            "date_only": bool(date_only)}


def lst(v):
    """v if it is a list, else [] (exports sometimes put null, a number or a string where a list belongs)."""
    return v if isinstance(v, list) else []


def dct(v):
    return v if isinstance(v, dict) else {}


def txt(v):
    """Text for a value that should be a string: numbers become text, anything else ''."""
    if isinstance(v, str):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(v)
    return ""


def clean(s):
    if not isinstance(s, str):
        s = txt(s)
    if not s:
        return ""
    s = str(s).replace("\u200e", "").replace("\u200f", "").replace("\u202f", " ").replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


# --------------------------------------------------------------------------- time zones and dates

def get_tz(name):
    """'local' (default), 'UTC', 'America/Denver', '+02:00' or '-7'. Returns a tzinfo."""
    if not name or name.lower() == "local":
        # The system's named zone keeps daylight saving; a fixed offset would put half the year an hour off.
        key = (os.environ.get("TZ") or "").lstrip(":") or os.path.realpath("/etc/localtime").partition("zoneinfo/")[2]
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(key)
        except Exception:  # Windows or an unusual setup: today's offset is the best we know
            return dt.datetime.now().astimezone().tzinfo
    if name.upper() in ("UTC", "Z", "GMT"):
        return UTC
    m = re.fullmatch(r"([+-])(\d{1,2})(?::?(\d{2}))?", name.strip())
    if m:
        sign = -1 if m.group(1) == "-" else 1
        return dt.timezone(sign * dt.timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0)))
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        raise WrappedError(f"Unknown time zone '{name}'. Use a name like America/New_York or Europe/London, "
                           "or a fixed offset like -05:00. (On Windows, named zones need `pip install tzdata`.)")


_MONTHS = {m.lower(): i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def parse_iso(s, assume=UTC):
    """ISO 8601-ish text ('2024-01-02T03:04:05Z', '2024-01-02 03:04:05', '... UTC', '+00:00', ms)."""
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    s = re.sub(r"\s*(UTC|GMT|Z)$", "+00:00", s)
    s = s.replace("T", " ", 1)
    s = re.sub(r"(\.\d{1,6})\d*", r"\1", s)  # Python <3.11 accepts at most 6 fraction digits
    m = re.match(r"^(\d{4}-\d{2}-\d{2}(?: \d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?)?)\s*([+-]\d{2}:?\d{2})?$", s)
    if not m:
        return None
    body, off = m.group(1), m.group(2)
    if off and ":" not in off:
        off = off[:3] + ":" + off[3:]
    if re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{1,2}:\d{2}", body):
        body += ":00"
    if re.match(r"^\d{4}-\d{2}-\d{2} \d:", body):
        body = body[:11] + "0" + body[11:]
    try:
        t = dt.datetime.fromisoformat(body + (off or ""))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=assume)
    return t


def parse_epoch(v):
    """Seconds or milliseconds since 1970 (number or numeric string)."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    if x <= 0:
        return None
    if x > 1e11:  # milliseconds
        x /= 1000.0
    try:
        return dt.datetime.fromtimestamp(x, UTC)
    except (OverflowError, OSError, ValueError):
        return None


def parse_loose_date(s, order=None, assume=UTC):
    """Dates people's exports actually use. Returns (datetime or None, order_used).

    Handles ISO, '2023/01/15', '1/31/23', '31/01/2023', '31.01.23', 'Jan 5, 2023, 3:04:05 PM',
    '5 Jan 2023', 'Sun, 20 Jun 2021 03:08:16 GMT'. For numeric day/month dates `order` is 'mdy' or 'dmy';
    when it is None, 'mdy' is used unless the first number is over 12.
    """
    if s is None:
        return None, order
    s = clean(s)
    if not s:
        return None, order
    t = parse_iso(s, assume)
    if t:
        return t, order
    m = re.match(r"^(\d{4})[/.](\d{1,2})[/.](\d{1,2})(?:[ ,T]+(.*))?$", s)
    if m:
        return _combine(int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4), assume), order
    m = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})(?:[ ,T]+(.*))?$", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000 if y < 70 else 1900
        use = order or ("dmy" if a > 12 else "mdy")
        if use == "mdy" and a > 12:
            use = "dmy"
        mo, d = (a, b) if use == "mdy" else (b, a)
        return _combine(y, mo, d, m.group(4), assume), order
    # 'Sun, 20 Jun 2021 03:08:16 GMT' / '20 Jun 2021' / 'Jan 5, 2023, 3:04:05 PM' / 'Jan 5 2023'
    s2 = re.sub(r"^[A-Za-z]{3,9},\s*", "", s)
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})(?:[ ,T]+(.*))?$", s2)
    if m and m.group(2)[:3].lower() in _MONTHS:
        return _combine(int(m.group(3)), _MONTHS[m.group(2)[:3].lower()], int(m.group(1)), m.group(4), assume), order
    m = re.match(r"^([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})(?:[ ,T]+(?:at\s+)?(.*))?$", s2)
    if m and m.group(1)[:3].lower() in _MONTHS:
        return _combine(int(m.group(3)), _MONTHS[m.group(1)[:3].lower()], int(m.group(2)), m.group(4), assume), order
    return None, order


def _combine(y, mo, d, rest, assume):
    try:
        day = dt.date(y, mo, d)
    except ValueError:
        return None
    hh = mm = ss = 0
    tz = assume
    if rest:
        rest = rest.strip()
        m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*([AaPp]\.?[Mm]\.?)?\s*(.*)$", rest)
        if m:
            hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
            ap = (m.group(4) or "").lower().replace(".", "")
            if ap == "pm" and hh < 12:
                hh += 12
            elif ap == "am" and hh == 12:
                hh = 0
            z = (m.group(5) or "").strip()
            if z.upper() in ("UTC", "GMT", "Z"):
                tz = UTC
            else:
                zm = re.match(r"^(?:UTC|GMT)?([+-])(\d{1,2}):?(\d{2})?$", z)
                if zm:
                    sign = -1 if zm.group(1) == "-" else 1
                    tz = dt.timezone(sign * dt.timedelta(hours=int(zm.group(2)), minutes=int(zm.group(3) or 0)))
    if hh > 23 or mm > 59 or ss > 59:
        return None
    return dt.datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=tz)


def guess_dmy(samples):
    """Look at numeric day/month dates and decide 'mdy' or 'dmy' (None when no evidence)."""
    mdy = dmy = 0
    for s in samples:
        m = re.match(r"^\s*\[?(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2,4}", s or "")
        if not m:
            continue
        a, b = int(m.group(1)), int(m.group(2))
        if a > 12 >= b:
            dmy += 1
        elif b > 12 >= a:
            mdy += 1
    if dmy and not mdy:
        return "dmy"
    if mdy and not dmy:
        return "mdy"
    if dmy or mdy:
        return "dmy" if dmy > mdy else "mdy"
    return None


def parse_duration(s):
    """'01:02:03', '2:03', '45', '1h 2m', 'PT1H2M3S' -> seconds (float) or None."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s) if s >= 0 else None
    s = str(s).strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d+):(\d{1,2}):(\d{1,2})(?:\.\d+)?", s)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    m = re.fullmatch(r"(\d+):(\d{1,2})", s)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", s, re.I)
    if m and any(m.groups()):
        return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + float(m.group(3) or 0)
    m = re.fullmatch(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*m(?:in)?)?\s*(?:(\d+)\s*s)?", s, re.I)
    if m and any(m.groups()):
        return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
    try:
        x = float(s.replace(",", ""))
        return x if x >= 0 else None
    except ValueError:
        return None


def to_float(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("\u202f", "").replace(" ", "")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+,\d+", s):  # 1.234,5
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d+,\d+", s):  # 12,5
        s = s.replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


# --------------------------------------------------------------------------- reading exports

class Source:
    """All files inside the paths the user gave: zips (also zips inside zips or folders), folders, files.

    Files are listed by a normalized relative path ('/'-separated) and read lazily.
    """

    def __init__(self, paths):
        self.files = {}   # rel path -> opener() returning a binary file object
        self.sizes = {}
        self.notes = []
        self._zips = []
        self.git_repos = []   # folders that are git repositories (work trees or bare), for the GitHub adapter
        for p in paths:
            self._add(p)
        if not self.files and not self.git_repos:
            raise WrappedError("No files found in " + ", ".join(paths) + ".")

    def _put(self, rel, opener, size):
        rel = rel.replace("\\", "/").lstrip("/")
        if "__MACOSX/" in rel or rel.split("/")[-1].startswith("._") or rel.endswith("/.DS_Store"):
            return
        base, n = rel, 2
        while rel in self.files:
            rel = f"{base} ({n})"
            n += 1
        self.files[rel] = opener
        self.sizes[rel] = size

    def _add(self, p, prefix=""):
        p = os.path.expanduser(p)
        if not os.path.exists(p):
            raise WrappedError(f"Not found: {p}")
        if os.path.isfile(p):
            try:
                open(p, "rb").close()
            except PermissionError:
                # macOS guards Safari's History.db and other apps' folders even when ls can see them.
                raise WrappedError(f"Can't read {p}: permission denied. On a Mac, copy the file somewhere else in "
                                   "Finder first (Cmd+Shift+G opens the folder), or give your terminal app Full Disk Access in System "
                                   "Settings > Privacy & Security, then run this on the copy.")
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                kind = git_repo_kind(root)
                if kind:
                    if root not in self.git_repos:
                        self.git_repos.append(root)
                    if kind == "bare" or root != p:
                        dirs[:] = []    # a repo inside the folder: read it with git, not file by file
                        continue
                dirs[:] = sorted(d for d in dirs if d != ".git" and d not in SKIP_DIRS)
                for f in sorted(files):
                    full = os.path.join(root, f)
                    rel = prefix + os.path.relpath(full, p).replace(os.sep, "/")
                    if f.lower().endswith(".zip"):
                        self._add_zip_file(full, rel + "/")
                    else:
                        self._put(rel, lambda full=full: open(full, "rb"), os.path.getsize(full))
        elif p.lower().endswith(".zip") or zipfile.is_zipfile(p):
            self._add_zip_file(p, prefix + os.path.basename(p) + "/")
        elif re.search(r"\.(tar|tar\.gz|tgz)$", p, re.I) or _is_tar(p):
            self._add_tar(p, prefix + os.path.basename(p) + "/")
        else:
            self._put(prefix + os.path.basename(p), lambda p=p: open(p, "rb"), os.path.getsize(p))

    def _add_tar(self, path, prefix):
        """A .tar/.tar.gz (GitHub's account export). Read in one pass: small files go to memory, git
        repositories (bare '<name>.git' folders) are unpacked to a temp folder so git can read them."""
        try:
            t = tarfile.open(path, "r:*")
        except (tarfile.TarError, OSError, EOFError):
            raise WrappedError(f"{path} is not a valid .tar.gz file (download interrupted?). Download it again.")
        tmp, repos = None, set()
        with t:
            try:
                for m in t:
                    name = m.name.replace("\\", "/")
                    parts = [x for x in name.split("/") if x not in ("", ".")]
                    if not parts or ".." in parts or name.startswith("/"):
                        continue
                    rel = "/".join(parts)
                    git = next((i for i, x in enumerate(parts[:-1]) if x.endswith(".git")), None)
                    if git is not None:
                        if not (m.isfile() or m.isdir()):
                            continue    # links and devices: never unpack
                        if tmp is None:
                            tmp = tempfile.mkdtemp(prefix="wrapped-git-")
                            _TEMP_DIRS.append(tmp)
                        dest = os.path.join(tmp, *parts)
                        repos.add(os.path.join(tmp, *parts[:git + 1]))
                        if m.isdir():
                            os.makedirs(dest, exist_ok=True)
                            continue
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        with t.extractfile(m) as fin, open(dest, "wb") as fout:
                            shutil.copyfileobj(fin, fout)
                        continue
                    if not m.isfile():
                        continue
                    if m.size > MAX_TAR_MEMBER_BYTES:
                        self.notes.append(f"Skipped {prefix}{rel}: too large to read from inside the .tar.gz; unpack it first.")
                        continue
                    data = t.extractfile(m).read()
                    if rel.lower().endswith(".zip"):
                        try:
                            self._add_zip(zipfile.ZipFile(io.BytesIO(data)), prefix + rel + "/")
                            continue
                        except zipfile.BadZipFile:
                            pass
                    self._put(prefix + rel, lambda data=data: io.BytesIO(data), len(data))
            except (tarfile.TarError, OSError, EOFError, zlib_error()) as e:
                self.notes.append(f"{os.path.basename(path)} ended early ({e.__class__.__name__}); read what was there. "
                                  "If numbers look low, download it again.")
        for r in sorted(repos):
            if git_repo_kind(r):
                self.git_repos.append(r)

    def _add_zip_file(self, path, prefix):
        try:
            z = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError):
            raise WrappedError(f"{path} is not a valid zip file (download interrupted?). Download it again.")
        self._add_zip(z, prefix)

    def _add_zip(self, z, prefix):
        self._zips.append(z)
        for info in z.infolist():
            if info.is_dir():
                continue
            if info.flag_bits & 0x1:
                raise WrappedError(f"{prefix.rstrip('/')} is password protected. Unzip it yourself first, "
                                   "then point the script at the folder.")
            name = prefix + info.filename
            if info.filename.lower().endswith(".zip"):
                if info.file_size > MAX_NESTED_ZIP_BYTES:
                    self.notes.append(f"Skipped {name}: nested zip too large to read in place; unzip it first.")
                    continue
                try:
                    inner = zipfile.ZipFile(io.BytesIO(z.read(info)))
                except (zipfile.BadZipFile, RuntimeError, OSError):
                    self.notes.append(f"Skipped {name}: not a readable zip.")
                    continue
                self._add_zip(inner, name + "/")
                continue
            self._put(name, lambda z=z, info=info: z.open(info), info.file_size)

    # --- queries

    def names(self):
        return list(self.files)

    def find(self, pattern, flags=re.I):
        """Paths whose full relative path matches the regex (search, not fullmatch)."""
        rx = re.compile(pattern, flags)
        return [n for n in self.files if rx.search(n)]

    def open(self, rel):
        return self.files[rel]()

    def read_bytes(self, rel, limit=None):
        with self.open(rel) as f:
            return f.read(limit) if limit else f.read()

    def head(self, rel, n=4096):
        try:
            return self.read_bytes(rel, n)
        except Exception:
            return b""

    def read_text(self, rel):
        return decode(self.read_bytes(rel))

    def read_json(self, rel):
        txt = self.read_text(rel)
        try:
            return json.loads(txt)
        except json.JSONDecodeError as e:
            # Some exports wrap JSON in a JavaScript assignment (old Twitter style) or add junk.
            m = re.match(r"^\s*[\w.\[\]'\"]+\s*=\s*", txt)
            if m:
                try:
                    return json.loads(txt[m.end():].rstrip().rstrip(";"))
                except json.JSONDecodeError:
                    pass
            raise WrappedError(f"{rel} is not valid JSON ({e.msg} at line {e.lineno}). The file may be cut off; "
                               "download the export again.")

    def read_csv(self, rel):
        """List of rows (lists). Sniffs ',', ';' and tab."""
        txt = self.read_text(rel)
        return csv_rows(txt)


def zlib_error():
    import zlib
    return zlib.error


def _is_tar(p):
    try:
        return tarfile.is_tarfile(p)
    except (OSError, tarfile.TarError):
        return False


def git_repo_kind(path):
    """'work' for a folder with a .git inside, 'bare' for a bare repository (GitHub's export has these), else None."""
    try:
        if os.path.exists(os.path.join(path, ".git", "HEAD")) or os.path.isfile(os.path.join(path, ".git")):
            return "work"
        if os.path.isfile(os.path.join(path, "HEAD")) and os.path.isdir(os.path.join(path, "objects")) \
                and os.path.isdir(os.path.join(path, "refs")):
            return "bare"
    except OSError:
        pass
    return None


def _cleanup_temp():
    for d in _TEMP_DIRS:
        shutil.rmtree(d, ignore_errors=True)


import atexit  # noqa: E402
atexit.register(_cleanup_temp)


def decode(b):
    if b.startswith(b"\xef\xbb\xbf"):
        b = b[3:]
    if b.startswith(b"\xff\xfe") or b.startswith(b"\xfe\xff"):
        return b.decode("utf-16")
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1252", errors="replace")


def csv_rows(txt):
    sample = txt[:20000]
    first = sample.split("\n", 1)[0]
    delim = max([",", ";", "\t"], key=lambda d: first.count(d))
    if first.count(delim) == 0:
        delim = ","
    return [r for r in csv.reader(io.StringIO(txt, newline=""), delimiter=delim) if any(c.strip() for c in r)]


def dict_rows(rows):
    """Header row + data rows -> (header list, list of dicts). Duplicate headers get ' #2' suffixes."""
    if not rows:
        return [], []
    head = []
    seen = {}
    for h in rows[0]:
        h = clean(h)
        if h in seen:
            seen[h] += 1
            h = f"{h} #{seen[h]}"
        else:
            seen[h] = 1
        head.append(h)
    out = []
    for r in rows[1:]:
        out.append({head[i]: (r[i] if i < len(r) else "") for i in range(len(head))})
    return head, out


def fix_mojibake(obj):
    """Meta (Instagram, Facebook) exports write UTF-8 bytes as \\u00XX escapes. Repair recursively."""
    if isinstance(obj, str):
        if not obj or all(ord(c) < 0x80 for c in obj) or any(ord(c) > 0xFF for c in obj):
            return obj
        try:
            return obj.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return obj
    if isinstance(obj, list):
        return [fix_mojibake(x) for x in obj]
    if isinstance(obj, dict):
        return {fix_mojibake(k): fix_mojibake(v) for k, v in obj.items()}
    return obj


# --------------------------------------------------------------------------- output helpers

def md_table(head, rows):
    def esc(x):
        return str(x).replace("|", "\\|").replace("\n", " ")
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(esc(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def dumps(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False, default=_json_default)


def _json_default(o):
    if isinstance(o, (dt.datetime, dt.date)):
        return o.isoformat()
    if isinstance(o, set):
        return sorted(o)
    return str(o)


def run(main):
    try:
        sys.exit(main() or 0)
    except WrappedError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
