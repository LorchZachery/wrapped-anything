"""GitHub: the account export (zip, folder or .tar.gz with bare repos), `gh api graphql` contribution files and
folders of local git repositories. Every number is checked against the synthetic data."""
import collections
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import unittest

import fakedata as F
from helpers import SCRIPTS, cards_by_label, run, run_json, tmpdir

YEAR = F.YEAR
HAS_GIT = bool(shutil.which("git"))


def gh(out):
    [r] = [x for x in out["recaps"] if x["app"] == "github"]
    return r


def num(s):
    return int(re.sub(r"[^\d]", "", s.split(" ")[0]))


def run_git_env(*args, env_extra=None, check=True):
    """wrapped.py with no global git config (so only --me or the repo's own email count)."""
    env = dict(os.environ, TZ="UTC", PYTHONIOENCODING="utf-8", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    env.update(env_extra or {})
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "wrapped.py"), *args, "--json", "--no-html", "--tz", "UTC"],
                       capture_output=True, text=True, timeout=600, env=env)
    if check and p.returncode != 0:
        raise AssertionError(p.stderr + p.stdout[-2000:])
    return p if not check else json.loads(p.stdout)


def mine_in_year(commits, year=YEAR):
    return [c for c in commits if c["mine"] and c["at"].year == year]


def lines(commits):
    add = dele = 0
    lang = collections.Counter()
    for c in commits:
        for path, (a, d) in c["files"].items():
            if path in ("Cargo.lock", "data/big.json"):
                continue
            add, dele = add + a, dele + d
            lang[path.rsplit(".", 1)[1]] += a + d
    return add, dele, lang


class Export(unittest.TestCase):
    def setUp(self):
        self.files = F.github_export()
        self.zip = F.write_zip(os.path.join(tmpdir(), "github.zip"), self.files)

    def rows(self, kind):
        return self.files[f"github-export/{kind}_000001.json"]

    def test_counts_only_your_own_activity(self):
        r = gh(run_json(self.zip, "--year", str(YEAR)))
        c = cards_by_label(r)
        me = "https://github.com/" + F.GH_ME
        prs = [p for p in self.rows("pull_requests") if p["user"] == me]
        self.assertEqual(c["Pull requests opened"]["value"], f"{len(prs):,}")
        self.assertEqual(c["Pull requests opened"]["sub"], f"{sum(1 for p in prs if p['merged_at'])} merged")
        top = collections.Counter(p["repository"].split("github.com/")[1] for p in prs).most_common(1)[0]
        self.assertEqual(c["Where your PRs went"]["items"][0]["name"], top[0])
        also = c["Also this year"]["text"]
        n_rev = sum(1 for x in self.rows("pull_request_reviews") if x["user"] == me)
        n_iss = sum(1 for x in self.rows("issues") if x["user"] == me)
        self.assertIn(f"{n_rev} reviews", also)
        self.assertIn(f"{n_iss} issues opened", also)
        self.assertIn(f"{len(self.rows('issue_comments'))} comments", also)
        self.assertIn("3 releases shipped", also)
        self.assertIn("1 new repo", also)       # trail-app was made this year; acme/widgets isn't yours

    def test_owner_found_without_me_and_other_users_ignored(self):
        r = gh(run_json(self.zip, "--year", str(YEAR)))
        self.assertFalse(any("Couldn't tell whose" in n for n in r["notes"]))
        self.assertTrue(any("private" in n for n in r["notes"]))

    def test_me_picks_another_account(self):
        r = gh(run_json(self.zip, "--year", str(YEAR), "--me", "helper-bot"))
        c = cards_by_label(r)
        theirs = [p for p in self.rows("pull_requests") if p["user"].endswith("/helper-bot")]
        self.assertEqual(c["Pull requests opened"]["value"], f"{len(theirs):,}")

    def test_unpacked_folder(self):
        d = tmpdir()
        F.build("github", d, as_zip=False)
        r = gh(run_json(d, "--year", str(YEAR)))
        self.assertIn("Pull requests opened", cards_by_label(r))

    def test_email_never_in_output(self):
        p = run("wrapped.py", self.zip, "--year", str(YEAR), "--no-html")
        self.assertNotIn(F.GH_EMAIL, p.stdout + p.stderr)


@unittest.skipUnless(HAS_GIT, "git not installed")
class TarWithRepos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path, cls.files, cls.commits = F.github_tar(os.path.join(tmpdir(), "github-export.tar.gz"))

    def test_commits_from_bare_repo_matched_by_export_email(self):
        r = gh(run_json(self.path, "--year", str(YEAR)))
        c = cards_by_label(r)
        mine = mine_in_year(self.commits)
        self.assertEqual(c["Commits"]["value"], f"{len(mine):,}")
        self.assertEqual(c["Commits"]["sub"], "in octo-dev/trail-app")
        add, dele, lang = lines(mine)
        self.assertEqual(c["Lines changed"]["value"], f"+{add:,}")
        self.assertEqual(c["Lines changed"]["sub"], f"and -{dele:,} removed")
        names = {"py": "Python", "ts": "TypeScript", "css": "CSS", "md": "Markdown"}
        self.assertEqual(c["Your top languages"]["items"][0]["name"], names[lang.most_common(1)[0][0]])
        self.assertIn("Pull requests opened", c)

    def test_temp_repos_cleaned_up(self):
        before = {x for x in os.listdir(tmp_root()) if x.startswith("wrapped-git-")}
        run_json(self.path, "--year", str(YEAR))
        after = {x for x in os.listdir(tmp_root()) if x.startswith("wrapped-git-")}
        self.assertEqual(after - before, set())

    def test_truncated_tar_reads_what_is_there(self):
        data = open(self.path, "rb").read()
        cut = os.path.join(tmpdir(), "cut.tar.gz")
        open(cut, "wb").write(data[: len(data) // 2])
        p = run("wrapped.py", cut, "--no-html", "--json", check=False)
        self.assertNotIn("Traceback", p.stderr)

    def test_hostile_tar_paths_not_written(self):
        evil = os.path.join(tmpdir(), "evil.tar.gz")
        target = os.path.join(tmpdir(), "escaped.txt")
        with tarfile.open(evil, "w:gz") as t:
            for name, data in (("../../escaped.txt", b"x"), (os.path.abspath(target), b"x"),
                               ("repositories/a/b.git/../../../../escaped.txt", b"x")):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
            link = tarfile.TarInfo("repositories/a/b.git/HEAD")
            link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
            t.addfile(link)
            b = json.dumps(self.files["github-export/pull_requests_000001.json"]).encode()
            info = tarfile.TarInfo("pull_requests_000001.json")
            info.size = len(b)
            t.addfile(info, io.BytesIO(b))
        p = run("wrapped.py", evil, "--no-html", "--json", check=False)
        self.assertNotIn("Traceback", p.stderr)
        self.assertFalse(os.path.exists(target))
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(evil), "..", "escaped.txt")))


def tmp_root():
    import tempfile
    return tempfile.gettempdir()


@unittest.skipUnless(HAS_GIT, "git not installed")
class LocalRepos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tmpdir()
        s1, cls.c1 = F.git_history(F.rng(61), n=150)
        s2, cls.c2 = F.git_history(F.rng(62), n=80)
        s_old, cls.c_old = F.git_history(F.rng(63), year=YEAR - 1, n=40)
        F.make_git_repo(os.path.join(cls.root, "work", "app"), s1)
        F.make_git_repo(os.path.join(cls.root, "side", "lib"), s2)
        F.make_git_repo(os.path.join(cls.root, "side", "old"), s_old)
        F.make_git_repo(os.path.join(cls.root, "clones", "app-copy"), s1)   # same commits again: counted once
        nm = os.path.join(cls.root, "work", "app", "node_modules", "dep")
        F.make_git_repo(nm, s2)    # vendored repo inside a repo: never read
        os.makedirs(os.path.join(cls.root, "broken", ".git"))
        open(os.path.join(cls.root, "broken", ".git", "HEAD"), "w").write("garbage")

    def test_counts_across_repos_once(self):
        r = gh(run_git_env(self.root, "--year", str(YEAR), "--me", F.GH_EMAIL))
        c = cards_by_label(r)
        mine = mine_in_year(self.c1) + mine_in_year(self.c2)
        self.assertEqual(c["Commits"]["value"], f"{len(mine):,}")
        self.assertEqual(c["Commits"]["sub"], "across 2 repos")
        add, dele, _ = lines(mine)
        self.assertEqual(c["Lines changed"]["value"], f"+{add:,}")
        top = c["Your top repos"]["items"]
        self.assertIn(top[0]["name"], ("app", "app-copy"))   # the same history twice: one name wins
        self.assertEqual(top[0]["value"], f"{len(mine_in_year(self.c1))} commits")
        self.assertTrue(any("couldn't read" in n for n in r["notes"]))

    def test_name_match_brings_in_the_email(self):
        r = gh(run_git_env(self.root, "--year", str(YEAR), "--me", "Octo Dev"))
        self.assertEqual(num(cards_by_label(r)["Commits"]["value"]), len(mine_in_year(self.c1) + mine_in_year(self.c2)))

    def test_all_time_years(self):
        r = gh(run_git_env(self.root, "--all-time", "--me", F.GH_EMAIL))
        c = cards_by_label(r)
        total = len([x for x in self.c1 + self.c2 + self.c_old if x["mine"]])
        self.assertEqual(c["Commits"]["value"], f"{total:,}")
        self.assertIn("Commits by year", c)

    def test_repo_email_used_without_me(self):
        d = tmpdir()
        s, commits = F.git_history(F.rng(64), n=50)
        repo = F.make_git_repo(os.path.join(d, "proj"), s)
        subprocess.run(["git", "-C", repo, "config", "user.email", F.GH_EMAIL], check=True)
        r = gh(run_git_env(d, "--year", str(YEAR)))
        self.assertEqual(num(cards_by_label(r)["Commits"]["value"]), len(mine_in_year(commits)))

    def test_no_identity_falls_back_to_top_author(self):
        d = tmpdir()
        s, commits = F.git_history(F.rng(65), n=50, me_ratio=0.9)
        F.make_git_repo(os.path.join(d, "proj"), s)
        r = gh(run_git_env(d, "--year", str(YEAR)))
        self.assertEqual(num(cards_by_label(r)["Commits"]["value"]), len(mine_in_year(commits)))
        self.assertTrue(any("most common author (Octo Dev)" in n for n in r["notes"]))

    def test_wrong_me_explains(self):
        p = run_git_env(self.root, "--year", str(YEAR), "--me", "nobody@example.com", check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("matched your git email", p.stderr + p.stdout)

    def test_no_git_installed(self):
        empty = tmpdir()
        p = run_git_env(self.root, "--me", F.GH_EMAIL, env_extra={"PATH": empty}, check=False)
        self.assertIn("git isn't installed", p.stdout + p.stderr)

    def test_hide_names(self):
        p = run("wrapped.py", self.root, "--year", str(YEAR), "--me", F.GH_EMAIL, "--hide-names", "--json", "--no-html")
        out = json.loads(p.stdout)
        text = json.dumps(gh(out)["cards"])
        self.assertNotIn('"app"', text)
        self.assertNotIn("thing ", text)       # commit messages
        self.assertIn("Repo 1", text)


class Contributions(unittest.TestCase):
    def setUp(self):
        self.data = F.github_gql()[f"github-{YEAR}.json"]
        self.path = os.path.join(tmpdir(), f"github-{YEAR}.json")
        json.dump(self.data, open(self.path, "w"))

    def cc(self):
        return self.data["data"]["viewer"]["contributionsCollection"]

    def test_calendar_and_totals(self):
        r = gh(run_json(self.path))
        c = cards_by_label(r)
        days = [d for w in self.cc()["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
        self.assertEqual(c["Contributions"]["value"], f"{sum(d['contributionCount'] for d in days):,}")
        active = sum(1 for d in days if d["contributionCount"])
        self.assertEqual(c["Contributions"]["sub"], f"on {active} days, 150 of them private")
        self.assertEqual(c["Commits"]["value"], "600")
        self.assertEqual(c["Your top repos"]["items"][0]["name"], F.GH_REPOS[0])
        self.assertEqual(c["Your top languages"]["items"][0]["name"], "Python")
        self.assertEqual(c["Pull requests opened"]["value"], "40")
        best = max(days, key=lambda d: d["contributionCount"])
        self.assertIn(str(best["contributionCount"]), c["Busiest day"]["sub"])
        self.assertTrue(any("private" in n for n in r["notes"]))

    def test_quiet_year_is_not_partial(self):
        # a real account active on only two days: the calendar still covers the whole year
        for w in self.cc()["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                d["contributionCount"] = 5 if d["date"] in (f"{YEAR}-12-01", f"{YEAR}-12-02") else 0
        for k, v in self.cc().items():
            if isinstance(v, dict) and "nodes" in v:
                v["nodes"] = []          # no dated PRs or issues either
        json.dump(self.data, open(self.path, "w"))
        r = gh(run_json(self.path))
        self.assertFalse(any("Partial data" in n for n in r["notes"]), r["notes"])
        self.assertTrue(r["sub"].startswith(f"Jan 1, {YEAR}"), r["sub"])

    def test_totals_skipped_for_part_of_year(self):
        r = gh(run_json(self.path, "--from", f"{YEAR}-03-01", "--to", f"{YEAR}-04-30"))
        c = cards_by_label(r)
        self.assertNotIn("Commits", c)                # GitHub's 600 is for the whole year
        self.assertNotIn("private", c["Contributions"]["sub"])
        self.assertIn("Also", c)

    def test_more_than_100_prs_note(self):
        many = F.github_gql(many_prs=True)[f"github-{YEAR}.json"]
        p = os.path.join(tmpdir(), "many.json")
        json.dump(many, open(p, "w"))
        r = gh(run_json(p))
        self.assertEqual(cards_by_label(r)["Pull requests opened"]["value"], "130")
        self.assertTrue(any("first 100" in n for n in r["notes"]))

    def test_two_years_all_time(self):
        other = F.github_gql(F.rng(77), year=YEAR - 1)[f"github-{YEAR - 1}.json"]
        p2 = os.path.join(tmpdir(), f"github-{YEAR - 1}.json")
        json.dump(other, open(p2, "w"))
        r = gh(run_json(self.path, p2, "--all-time"))
        c = cards_by_label(r)
        self.assertEqual(c["Commits"]["value"], "1,200")
        self.assertIn("Contributions by year", c)

    def test_error_response(self):
        p = os.path.join(tmpdir(), "err.json")
        json.dump({"errors": [{"message": "Bad credentials"}]}, open(p, "w"))
        q = run("wrapped.py", p, "--app", "github", "--no-html", check=False)
        self.assertNotEqual(q.returncode, 0)
        self.assertNotIn("Traceback", q.stderr)

    def test_export_and_api_together_dedupe(self):
        d = tmpdir()
        F.build("github", d, as_zip=False)
        me = "https://github.com/" + F.GH_ME
        prs = [x for x in F.github_export()["github-export/pull_requests_000001.json"] if x["user"] == me]
        # The API lists the same PRs again
        nodes = [{"occurredAt": x["created_at"], "pullRequest": {"title": x["title"], "merged": bool(x["merged_at"]),
                  "repository": {"nameWithOwner": x["repository"].split("github.com/")[1]}}} for x in prs]
        self.cc()["pullRequestContributions"] = {"totalCount": len(nodes), "nodes": nodes}
        json.dump(self.data, open(self.path, "w"))
        r = gh(run_json(d, self.path, "--year", str(YEAR)))
        self.assertEqual(cards_by_label(r)["Pull requests opened"]["value"], f"{len(prs):,}")

    def test_query_file_matches_parser(self):
        q = open(os.path.join(SCRIPTS, "..", "references", "github-contributions.graphql")).read()
        for field in ("contributionCalendar", "commitContributionsByRepository", "pullRequestContributions",
                      "issueContributions", "pullRequestReviewContributions", "restrictedContributionsCount"):
            self.assertIn(field, q)
        self.assertIn("gh api graphql -F query=@github-contributions.graphql", q)


if __name__ == "__main__":
    unittest.main()
