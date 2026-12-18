"""GitHub: commits, pull requests, issues, reviews, top repos and languages. Three sources, any mix:

1. Folders of git repositories on this computer (same day, no download). Runs `git log` on every repo
   found and keeps your commits (matched by your git email; pass --me to set it).
2. GitHub's own contribution numbers (same day): save the output of
       gh api graphql -F query=@references/github-contributions.graphql -f from=2026-01-01T00:00:00Z -f to=2026-12-31T23:59:59Z > github-2026.json
   It has the contribution calendar GitHub shows on your profile (private work too, as counts), PRs,
   issues and reviews. One year per file (GitHub's limit); give several files for several years.
3. The account export (Settings > Account > Export account data): a .tar.gz with repositories_*.json,
   pull_requests_*.json, issues_*.json, issue_comments_*.json, pull_request_reviews_*.json,
   releases_*.json and the repositories themselves as bare git repos (read with git when it is installed).
"""
import collections
import datetime as dt
import os
import re
import shutil
import subprocess

import recap as R
from wrappedkit import clean, dct, event, lst, parse_iso, txt

ID = "github"
LABEL = "GitHub"
COLORS = ("#2ea043", "#0d1117")
PEOPLE = False
GIT_TIMEOUT = 300
EXPORT_KINDS = ("pull_requests", "issues", "issue_comments", "pull_request_reviews", "releases", "repositories",
                "users", "commit_comments", "pull_request_review_comments")
EXT_LANG = {
    "py": "Python", "pyi": "Python", "ipynb": "Jupyter", "js": "JavaScript", "mjs": "JavaScript", "cjs": "JavaScript",
    "jsx": "JavaScript", "ts": "TypeScript", "tsx": "TypeScript", "go": "Go", "rs": "Rust", "java": "Java",
    "kt": "Kotlin", "kts": "Kotlin", "swift": "Swift", "m": "Objective-C", "mm": "Objective-C", "c": "C", "h": "C",
    "cc": "C++", "cpp": "C++", "cxx": "C++", "hpp": "C++", "hh": "C++", "cs": "C#", "fs": "F#", "rb": "Ruby",
    "php": "PHP", "scala": "Scala", "clj": "Clojure", "ex": "Elixir", "exs": "Elixir", "erl": "Erlang",
    "hs": "Haskell", "lua": "Lua", "dart": "Dart", "r": "R", "rmd": "R", "jl": "Julia", "pl": "Perl", "sh": "Shell",
    "bash": "Shell", "zsh": "Shell", "fish": "Shell", "ps1": "PowerShell", "sql": "SQL", "html": "HTML",
    "htm": "HTML", "css": "CSS", "scss": "CSS", "sass": "CSS", "less": "CSS", "vue": "Vue", "svelte": "Svelte",
    "md": "Markdown", "mdx": "Markdown", "rst": "reStructuredText", "tex": "TeX", "yml": "YAML", "yaml": "YAML",
    "toml": "TOML", "tf": "Terraform", "hcl": "Terraform", "nix": "Nix", "zig": "Zig", "sol": "Solidity",
    "groovy": "Groovy", "gradle": "Gradle", "ml": "OCaml", "elm": "Elm", "vim": "Vim script", "asm": "Assembly",
    "s": "Assembly", "cmake": "CMake", "proto": "Protocol Buffers", "graphql": "GraphQL", "gd": "GDScript",
}
NAME_LANG = {"dockerfile": "Dockerfile", "makefile": "Makefile", "cmakelists.txt": "CMake", "gemfile": "Ruby"}
# Lockfiles and generated output would drown out the code you wrote.
SKIP_FILE = re.compile(r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|Cargo\.lock|go\.sum|"
                       r"Gemfile\.lock|composer\.lock|Podfile\.lock|uv\.lock|bun\.lockb)$|(^|/)(dist|build|vendor|"
                       r"node_modules|third_party)/|\.min\.(js|css)$|\.(map|snap|svg|json|lock|csv|tsv|txt)$", re.I)
VERB = re.compile(r"^\W*([A-Za-z]+)")
STOP_VERBS = {"merge", "revert", "the", "a", "an", "wip", "initial", "and", "to", "in", "on", "for", "of", "i", "this"}


def detect(src):
    out = []
    for f in src.find(r"(^|/)(" + "|".join(EXPORT_KINDS) + r")_\d+\.json$"):
        if _export_root(src) is not None:
            out.append(f)
    for f in src.find(r"\.json$"):
        if f in out or src.sizes.get(f, 0) > 64 * 1024 ** 2:
            continue
        head = src.head(f, 2000).decode("utf-8", "ignore")
        if "contributionsCollection" in head or ('"contributionCalendar"' in head and '"data"' in head):
            out.append(f)
    if getattr(src, "git_repos", None):
        out.append(f"git: {R.plural(len(src.git_repos), 'repository', 'repositories')} (read with git log)")
    return out


def _export_root(src):
    """The export folder: where schema.json or the *_000001.json files live."""
    hits = src.find(r"(^|/)(repositories|pull_requests|issues)_0+1\.json$")
    if not hits:
        return None
    return hits[0].rsplit("/", 1)[0] + "/" if "/" in hits[0] else ""


def _login(url):
    m = re.match(r"https?://[^/]+/([^/?#]+)/?$", txt(url))
    return m.group(1) if m else ""


def _repo(url):
    m = re.match(r"https?://[^/]+/([^/?#]+/[^/?#]+)", txt(url))
    return m.group(1) if m else ""


def _me_terms(ctx):
    raw = ctx.get("me") or ""
    return [t.strip() for t in re.split(r"[,;]", raw) if t.strip()]


# --- account export ---------------------------------------------------------------------------------------------

def _read_export(src, files, notes):
    by = collections.defaultdict(list)
    for f in files:
        m = re.search(r"(?:^|/)([a-z_]+)_\d+\.json$", f)
        if not m or m.group(1) not in EXPORT_KINDS:
            continue
        try:
            data = src.read_json(f)
        except Exception:
            notes.append(f"Skipped {f}: not readable JSON.")
            continue
        by[m.group(1)].extend(x for x in lst(data) if isinstance(x, dict))
    return by


def _owner(by, me_terms):
    """Who 'you' are in the export: the --me login, else the user who owns the most repositories."""
    logins = {_login(u.get("url")) or txt(u.get("login")) for u in by["users"]}
    for t in me_terms:
        if t.lstrip("@").lower() in {x.lower() for x in logins if x}:
            return next(x for x in logins if x and x.lower() == t.lstrip("@").lower())
    owners = collections.Counter(_login(r.get("owner")) for r in by["repositories"])
    owners.pop("", None)
    for login, _ in owners.most_common():
        if not logins or login in logins:
            return login
    return ""


def _export_events(by, owner, emails):
    evs = []
    me = owner.lower()

    def mine(x, key="user"):
        return _login(x.get(key)).lower() == me

    for p in by["pull_requests"]:
        at = parse_iso(p.get("created_at"))
        if at and mine(p):
            merged = bool(p.get("merged_at"))
            evs.append(event(ID, "pr", at, clean(p.get("title")), _repo(p.get("repository") or p.get("url")),
                             extra={"merged": merged, "repo_private": None}))
    for i in by["issues"]:
        at = parse_iso(i.get("created_at"))
        if at and mine(i):
            evs.append(event(ID, "issue", at, clean(i.get("title")), _repo(i.get("repository") or i.get("url"))))
    for c in by["issue_comments"] + by["commit_comments"] + by["pull_request_review_comments"]:
        at = parse_iso(c.get("created_at"))
        if at and mine(c):
            evs.append(event(ID, "comment", at, "", _repo(c.get("url"))))
    for r in by["pull_request_reviews"]:
        at = parse_iso(r.get("submitted_at") or r.get("created_at"))
        if at and mine(r):
            evs.append(event(ID, "review", at, "", _repo(r.get("pull_request") or r.get("url"))))
    for r in by["releases"]:
        at = parse_iso(r.get("published_at") or r.get("created_at"))
        if at and mine(r):
            evs.append(event(ID, "release", at, clean(r.get("name") or r.get("tag_name")), _repo(r.get("repository"))))
    for r in by["repositories"]:
        at = parse_iso(r.get("created_at"))
        if at and _login(r.get("owner")).lower() == me:
            evs.append(event(ID, "repo", at, clean(r.get("name")), _repo(r.get("url")),
                             extra={"repo_private": bool(r.get("private"))}))
    for u in by["users"]:
        if (_login(u.get("url")) or txt(u.get("login"))).lower() == me:
            for e in lst(u.get("emails")):
                if dct(e).get("address"):
                    emails.add(dct(e)["address"].lower())
    return evs


# --- GraphQL contributions (gh api graphql) ---------------------------------------------------------------------

def _gql_events(src, f, notes, facts):
    try:
        data = src.read_json(f)
    except Exception:
        notes.append(f"Skipped {f}: not readable JSON.")
        return []
    if isinstance(data, dict) and data.get("errors") and not data.get("data"):
        msg = "; ".join(txt(dct(e).get("message")) for e in lst(data["errors"]))[:200]
        notes.append(f"{f} holds an error from GitHub instead of data ({msg}). Run the gh command again.")
        return []
    d = dct(dct(data).get("data"))
    who = dct(d.get("viewer")) or dct(d.get("user"))
    cc = dct(who.get("contributionsCollection"))
    if not cc:
        notes.append(f"Skipped {f}: no contributionsCollection in it.")
        return []
    if who.get("login"):
        facts["login"] = txt(who["login"])
    evs = []
    for w in lst(dct(cc.get("contributionCalendar")).get("weeks")):
        for day in lst(dct(w).get("contributionDays")):
            n = dct(day).get("contributionCount")
            try:
                date = dt.date.fromisoformat(txt(dct(day).get("date"))[:10])
            except ValueError:
                continue
            # the calendar lists empty days too, so it says which days the data covers
            c = facts.get("covers")
            facts["covers"] = (min(c[0], date), max(c[1], date)) if c else (date, date)
            if isinstance(n, int) and n > 0:
                at = dt.datetime(date.year, date.month, date.day, 12, tzinfo=dt.timezone.utc)
                evs.append(event(ID, "contribution", at, "", "", count=n, date_only=True))
    year = (parse_iso(cc.get("startedAt")) or dt.datetime(1970, 1, 1)).year
    tot = facts.setdefault("totals", {}).setdefault(year, collections.Counter())
    for k, name in (("totalCommitContributions", "commits"), ("totalPullRequestContributions", "prs"),
                    ("totalIssueContributions", "issues"), ("totalPullRequestReviewContributions", "reviews"),
                    ("restrictedContributionsCount", "private"), ("totalRepositoryContributions", "repos")):
        if isinstance(cc.get(k), int):
            tot[name] += cc[k]
    repo_commits = facts.setdefault("repo_commits_by_year", {}).setdefault(year, collections.Counter())
    repo_lang = facts.setdefault("repo_lang", {})
    private = facts.setdefault("private_repos", set())
    for r in lst(cc.get("commitContributionsByRepository")):
        repo = dct(dct(r).get("repository"))
        name = txt(repo.get("nameWithOwner"))
        n = dct(dct(r).get("contributions")).get("totalCount")
        if name and isinstance(n, int):
            repo_commits[name] += n
            lang = txt(dct(repo.get("primaryLanguage")).get("name"))
            if lang:
                repo_lang[name] = lang
            if repo.get("isPrivate"):
                private.add(name)
    capped = []
    for key, kind, inner in (("pullRequestContributions", "pr", "pullRequest"), ("issueContributions", "issue", "issue"),
                             ("pullRequestReviewContributions", "review", "pullRequest"),
                             ("repositoryContributions", "repo", None)):
        block = dct(cc.get(key))
        nodes = lst(block.get("nodes"))
        for node in nodes:
            node = dct(node)
            at = parse_iso(node.get("occurredAt"))
            if not at:
                continue
            obj = dct(node.get(inner)) if inner else {}
            repo = dct(obj.get("repository")) or dct(node.get("repository"))
            name = txt(repo.get("nameWithOwner"))
            if repo.get("isPrivate"):
                private.add(name)
            extra = {}
            if kind == "pr":
                extra = {"merged": bool(obj.get("merged")), "additions": obj.get("additions") or 0,
                         "deletions": obj.get("deletions") or 0}
            evs.append(event(ID, kind, at, clean(obj.get("title")) if kind in ("pr", "issue") else "", name,
                             extra=extra, date_only=kind == "repo" and len(txt(node.get("occurredAt"))) <= 10))
        total = block.get("totalCount")
        if isinstance(total, int) and total > len(nodes):
            capped.append(f"{total} {kind}s")
    if capped:
        notes.append("GitHub returns at most 100 items of each kind per query, so details cover the first 100 of "
                     + ", ".join(capped) + ". Totals still count them all.")
    return evs


# --- git repositories -------------------------------------------------------------------------------------------

def _git(args, cwd=None, timeout=GIT_TIMEOUT):
    exe = shutil.which("git")
    if not exe:
        return None
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", LC_ALL="C", GIT_PAGER="cat")
    try:
        r = subprocess.run([exe, "-c", "core.fsmonitor=false", "-c", "core.quotepath=off", "-c", "log.showSignature=false",
                            "-c", "safe.directory=*"] + args, cwd=cwd, env=env, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", "replace")


def _repo_name(path):
    url = (_git(["-C", path, "config", "--get", "remote.origin.url"], timeout=20) or "").strip()
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
    if m and "@" not in m.group(1):
        return m.group(1)
    m = re.search(r"(?:^|/)repositories/([^/]+)/([^/]+)\.git$", os.path.normpath(path).replace(os.sep, "/"))
    if m:   # GitHub's export keeps repositories/<owner>/<name>.git
        return f"{m.group(1)}/{m.group(2)}"
    base = os.path.basename(os.path.normpath(path))
    if base == ".git":
        base = os.path.basename(os.path.dirname(os.path.normpath(path)))
    return base[:-4] if base.endswith(".git") else base


def _identities(src, ctx, emails):
    terms = set(emails)
    for t in _me_terms(ctx):
        terms.add(t.lower())
    if not ctx.get("me"):
        g = (_git(["config", "--global", "--get-all", "user.email"], timeout=20) or "").split()
        terms.update(x.lower() for x in g)
        for r in src.git_repos:
            terms.update(x.lower() for x in (_git(["-C", r, "config", "--get-all", "user.email"], timeout=20) or "").split())
    return {t for t in terms if t}


def _lang(path):
    base = path.rsplit("/", 1)[-1].lower()
    if base in NAME_LANG:
        return NAME_LANG[base]
    if "." in base:
        return EXT_LANG.get(base.rsplit(".", 1)[1])
    return None


def _is_me(email, name, ids):
    email, name = email.lower(), name.lower()
    return email in ids or name in ids or any(i.startswith("+") and email.endswith(i) for i in ids)


def _git_events(src, ctx, ids, notes, facts):
    if not shutil.which("git"):
        notes.append("Found git repositories but git isn't installed, so commits were skipped. Install git "
                     "(on a Mac: xcode-select --install) and run again.")
        return []
    since = ctx.get("since")
    when = ["--since=" + since] if since else []
    # Pass 1 (fast, no diffs): who wrote what, to match you and to explain a miss.
    authors, names, failed = collections.Counter(), {}, []
    for path in src.git_repos:
        out = _git(["-C", path, "log", "--all", "--no-color", "--format=%ae%x1f%an"] + when)
        if out is None:
            failed.append(path)
            continue
        names[path] = _repo_name(path)
        for ln in out.splitlines():
            e, _, n = ln.partition("\x1f")
            authors[(e.lower(), n)] += 1
    if failed:
        shown = [os.path.basename(os.path.normpath(p)) for p in failed[:5]]
        notes.append(f"git couldn't read {R.plural(len(failed), 'repository', 'repositories')} ({', '.join(shown)}"
                     f"{' ...' if len(failed) > 5 else ''}); those were skipped.")
    facts["git_repos"] = len(names)
    if not authors:
        return []
    if not ids:
        (email, name), _ = authors.most_common(1)[0]
        ids = {email, name.lower()}
        notes.append(f"No git email is set on this computer, so this counts commits by the most common author ({name}). "
                     "Pass --me with your git email (comma-separate several) if that isn't you.")
    # Same email = same person: a name match also brings in that person's other spellings of their name.
    ids = set(ids) | {e for (e, n) in authors if _is_me(e, n, ids)}
    pats = sorted({e for (e, n) in authors if _is_me(e, n, ids)} | {n for (e, n) in authors if _is_me(e, n, ids)})
    if not pats:
        notes.append(f"None of the {R.plural(sum(authors.values()), 'commit')} matched your git email. Pass --me with the "
                     "email or name your commits use (comma-separate several).")
        return []
    # Pass 2: only your commits, with line counts.
    fmt = "%x1e%H%x1f%aI%x1f%ae%x1f%an%x1f%P%x1f%s"
    seen, evs = set(), []
    for path, name in names.items():
        args = ["-C", path, "log", "--all", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames",
                "--numstat", "-F", "--format=" + fmt] + when + ["--author=" + p for p in pats]
        out = _git(args)
        if out is None:
            continue
        for chunk in out.split("\x1e")[1:]:
            head, _, body = chunk.partition("\n")
            parts = head.split("\x1f")
            if len(parts) < 6:
                continue
            sha, stamp, email, author, parents, subject = parts[:5] + ["\x1f".join(parts[5:])]
            if sha in seen or not _is_me(email, author, ids):
                continue
            at = parse_iso(stamp)
            if not at:
                continue
            seen.add(sha)
            added = deleted = 0
            langs = collections.Counter()
            for ln in body.splitlines():
                cols = ln.split("\t")
                if len(cols) != 3 or not cols[0].isdigit() or not cols[1].isdigit() or SKIP_FILE.search(cols[2]):
                    continue
                a, d = int(cols[0]), int(cols[1])
                added, deleted = added + a, deleted + d
                lang = _lang(cols[2])
                if lang:
                    langs[lang] += a + d
            evs.append(event(ID, "commit", at, clean(subject), name,
                             amount={"lines_added": added, "lines_deleted": deleted},
                             extra={"langs": dict(langs), "merge": len(parents.split()) > 1}))
    return evs


# --- parse and cards ---------------------------------------------------------------------------------------------

def parse(src, files, ctx):
    notes, facts = [], {}
    evs, emails = [], set()
    export_files = [f for f in files if re.search(r"_\d+\.json$", f) and not f.startswith("git:")]
    gql_files = [f for f in files if f not in export_files and not f.startswith("git:")]
    if export_files:
        by = _read_export(src, export_files, notes)
        owner = _owner(by, _me_terms(ctx))
        if owner:
            facts["login"] = owner
            ex = _export_events(by, owner, emails)
            evs += ex
            facts["from_export"] = len(ex)
        else:
            notes.append("Couldn't tell whose GitHub export this is. Pass --me with your GitHub username.")
    for f in gql_files:
        evs += _gql_events(src, f, notes, facts)
    if any(f.startswith("git:") for f in files):
        ids = _identities(src, ctx, emails)
        if facts.get("login"):
            login = facts["login"].lower()
            ids |= {f"{login}@users.noreply.github.com", f"+{login}@users.noreply.github.com"}
        evs += _git_events(src, ctx, ids, notes, facts)
    # The export and the API both list your PRs and issues: keep one of each.
    seen, kept = set(), []
    for e in evs:
        key = (e["kind"], e["group"].lower(), e["title"], e["at"].replace(second=0, microsecond=0)) \
            if e["kind"] in ("pr", "issue") else None
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        kept.append(e)
    evs = kept
    if facts.get("private_repos") or any(e["extra"].get("repo_private") for e in evs):
        notes.append("Some of these repos are private, and the cards show repo names and titles. Add --hide-names "
                     "to show them as Repo 1, Repo 2 before you share.")
    facts.pop("private_repos", None)
    # Commits from git and from the API calendar describe the same work: cards use one or the other, never both.
    return {"events": evs, "notes": notes, "facts": facts}


VERBS = ("fix", "add", "update", "remove", "refactor", "bump", "clean", "change", "move", "rename", "improve",
         "implement", "use", "support", "handle", "make", "test", "document", "tweak", "allow", "drop", "delete",
         "create", "build", "upgrade", "replace", "simplify", "polish", "release", "revert", "merge", "ship")


def _verb(subject):
    m = VERB.match(subject or "")
    w = m.group(1).lower() if m else ""
    for v in VERBS:
        stem = v[:-1] if v.endswith("e") else v
        if w in (v, v + "s", v + "es", stem + "ed", stem + "ing", v + v[-1] + "ed"):
            w = v
            break
    return "" if w in STOP_VERBS or len(w) < 3 else w


def whole_year_period(ctx):
    s, e = ctx.get("period_start"), ctx.get("period_end")
    return bool(s and e and s.year == e.year and (s.month, s.day, e.month, e.day) == (1, 1, 12, 31))


def _pct(x):
    return "<1%" if 0 < x < 0.005 else f"{x:.0%}"


def cards(ev, ctx, parsed):
    facts = parsed.get("facts") or {}
    cs = []
    commits = [e for e in ev if e["kind"] == "commit"]
    contrib = [e for e in ev if e["kind"] == "contribution"]
    prs = [e for e in ev if e["kind"] == "pr"]
    issues = [e for e in ev if e["kind"] == "issue"]
    reviews = [e for e in ev if e["kind"] == "review"]
    comments = [e for e in ev if e["kind"] == "comment"]
    releases = [e for e in ev if e["kind"] == "release"]
    new_repos = [e for e in ev if e["kind"] == "repo"]
    # The API's totals cover whole years (one per file): use them only when the recap is those years.
    years = sorted((facts.get("totals") or {}))
    start = ctx.get("period_start")
    if ctx.get("all_time"):
        use = years
    elif whole_year_period(ctx):
        use = [y for y in years if y == start.year]
    else:
        use = []
    whole_year = bool(use)
    totals = collections.Counter()
    for y in use:
        totals.update(facts["totals"][y])
    rc = collections.Counter()
    for y in use:
        rc.update((facts.get("repo_commits_by_year") or {}).get(y) or {})
    facts["repo_commits"] = rc

    if commits:
        repos = {e["group"] for e in commits}
        where = f"across {R.plural(len(repos), 'repo')}" if len(repos) > 1 else f"in {next(iter(repos))}"
        cs.append(R.big("Commits", R.n(len(commits)), where, "💾"))
    elif contrib and totals.get("commits") and whole_year:
        cs.append(R.big("Commits", R.n(totals["commits"]), "counted by GitHub", "💾"))
    if contrib:
        tot = sum(e["count"] for e in contrib)
        sub = f"on {R.plural(len(R.days(contrib)), 'day')}"
        if totals.get("private") and whole_year:
            sub += f", {R.n(totals['private'])} of them private"
        cs.append(R.big("Contributions", R.n(tot), sub, "🟩"))

    if commits:
        added = R.total(commits, "lines_added")
        deleted = R.total(commits, "lines_deleted")
        if added or deleted:
            cs.append(R.big("Lines changed", f"+{R.n(added)}", f"and -{R.n(deleted)} removed", "✍️"))
        top = R.counter(commits, "group").most_common(5)
        if len(top) > 1:
            cs.append(R.top("Your top repos", [(k, R.plural(v, "commit"), v / len(commits)) for k, v in top]))
        langs = collections.Counter()
        for e in commits:
            langs.update(e["extra"].get("langs") or {})
        if langs:
            tot = sum(langs.values())
            cs.append(R.top("Your top languages", [(k, _pct(v / tot) + " of lines", v / tot) for k, v in langs.most_common(5)],
                            "By lines added and removed, lockfiles and data files left out"))
    else:
        if len(rc) > 1 and whole_year:
            tot = sum(rc.values())
            cs.append(R.top("Your top repos", [(k, R.plural(v, "commit"), v / tot) for k, v in rc.most_common(5)]))
            langs = collections.Counter()
            for k, v in rc.items():
                if (facts.get("repo_lang") or {}).get(k):
                    langs[facts["repo_lang"][k]] += v
            if langs:
                lt = sum(langs.values())
                cs.append(R.top("Your top languages", [(k, _pct(v / lt) + " of commits", v / lt) for k, v in langs.most_common(5)],
                                "By each repo's main language"))

    if prs:
        merged = sum(1 for e in prs if e["extra"].get("merged"))
        n_prs = totals.get("prs") if (totals.get("prs") and whole_year and not facts.get("from_export")) else len(prs)
        sub = f"{R.n(merged)} merged" if merged else ""
        cs.append(R.big("Pull requests opened", R.n(max(n_prs, len(prs))), sub, "🔀"))
        tp = R.counter(prs, "group").most_common(3)
        if len(tp) > 1:
            cs.append(R.top("Where your PRs went", [(k, R.plural(v, "PR"), v / len(prs)) for k, v in tp]))
    small = []
    if reviews:
        small.append(R.plural(len(reviews), "review"))
    if issues:
        small.append(R.plural(len(issues), "issue") + " opened")
    if comments:
        small.append(R.plural(len(comments), "comment"))
    if releases:
        small.append(R.plural(len(releases), "release") + " shipped")
    if new_repos:
        small.append(R.plural(len(new_repos), "new repo", "new repos"))
    if small:
        cs.append(R.line("Also this year" if whole_year_period(ctx) else "Also", ", ".join(small) + ".", "🛠️"))

    timed = commits or [e for e in ev if not e.get("date_only")]
    if len(timed) >= 5:
        cs.append(R.heat("When you code", timed))
    days_src = commits or contrib or timed
    if days_src:
        bd = R.biggest_day(days_src)
        if bd and bd[1] > 1:
            what = "commits" if commits else "contributions"
            cs.append(R.big("Busiest day", R.day_text(bd[0]), f"{R.n(bd[1])} {what}", "📈"))
        s = R.streak(days_src)
        if s[0] >= 2:
            cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
        months = R.by_month(days_src)
        if sum(1 for v in months if v) > 1:
            cs.append(R.bars("Commits by month" if commits else "Contributions by month", R.MONTHS, months))
    if commits:
        verbs = collections.Counter(v for v in (_verb(e["title"]) for e in commits) if v)
        if verbs and verbs.most_common(1)[0][1] >= 3:
            w, n = verbs.most_common(1)[0]
            cs.append(R.line("Your favorite commit word", f"\"{w}\", {R.n(n)} times.", "💬"))
        ws = R.weekend_share(commits)
        if ws and ws >= 0.25:
            cs.append(R.line("Weekend warrior", f"{ws:.0%} of your commits landed on a Saturday or Sunday.", "🏖️"))
    if ctx.get("all_time"):
        y = R.years_card(days_src, {})
        if y:
            y["label"] = "Commits by year" if commits else "Contributions by year"
            cs.append(y)
    for name, text in R.time_personality(timed, "coding"):
        cs.append(R.line(name, text))
    return cs
