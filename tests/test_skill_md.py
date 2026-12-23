"""SKILL.md frontmatter must load in strict YAML parsers (Codex, npx skills, Claude.ai, ChatGPT); repo files match."""
import json
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SKILL_DIR = os.path.join(ROOT, "skills", "wrapped-anything")
SKILL = os.path.join(SKILL_DIR, "SKILL.md")
FOOTER = ("<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · "
          "[admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>")
VERSION = "1.9.0"


def front():
    with open(SKILL, encoding="utf-8") as f:
        return f.read().split("---")[1]


class Frontmatter(unittest.TestCase):
    def test_name_and_description_follow_the_agent_skills_spec(self):
        fm = front()
        self.assertRegex(fm, r"(?m)^name: wrapped-anything$")
        desc = re.search(r"(?m)^description: (.*)$", fm).group(1)
        if desc[0] in "'\"":
            self.assertEqual(desc[-1], desc[0])
            desc = desc[1:-1]
            self.assertNotIn(desc[0] if desc else '"', '"')
        else:
            self.assertNotIn(": ", desc)
            self.assertNotIn(" #", desc)
        self.assertNotIn('"', desc)
        self.assertLessEqual(len(desc), 1024)
        self.assertNotRegex(desc, "[<>]")

    def test_metadata(self):
        fm = front()
        self.assertRegex(fm, r"(?m)^license: MIT$")
        self.assertRegex(fm, r"(?m)^compatibility: ")
        self.assertRegex(fm, r"(?m)^  author: Lorch Labs LLC$")
        self.assertRegex(fm, rf'(?m)^  version: "{VERSION}"$')


class Links(unittest.TestCase):
    def test_every_script_and_reference_named_in_skill_md_exists(self):
        with open(SKILL, encoding="utf-8") as f:
            body = f.read()
        scripts = set(re.findall(r"scripts/([a-z_]+\.py)\b", body))
        refs = set(re.findall(r"references/[\w-]+\.(?:md|graphql|json)", body))
        self.assertEqual(scripts, {"detect.py", "wrapped.py"})
        for name in scripts:
            self.assertTrue(os.path.exists(os.path.join(SKILL_DIR, "scripts", name)), name)
        for rel in refs:
            self.assertTrue(os.path.exists(os.path.join(SKILL_DIR, rel)), rel)
        for f in os.listdir(os.path.join(SKILL_DIR, "references")):
            self.assertIn("references/" + f, refs, f"{f} is not listed in SKILL.md")

    def test_every_adapter_is_documented(self):
        import sys
        sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))
        import adapters
        with open(os.path.join(SKILL_DIR, "references", "apps.md"), encoding="utf-8") as f:
            apps_md = f.read()
        with open(SKILL, encoding="utf-8") as f:
            skill = f.read()
        for a in adapters.ALL:
            self.assertIn(f"**{a.LABEL}", apps_md.replace("**YouTube / YouTube Music", "**YouTube** **YouTube Music"), a.LABEL)
            self.assertIn(a.ID, skill, a.ID)


class RepoFiles(unittest.TestCase):
    def test_plugin_manifests(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            plugin = json.load(f)
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
            market = json.load(f)
        self.assertEqual(plugin["name"], "wrapped-anything")
        self.assertEqual(plugin["version"], VERSION)
        self.assertEqual(market["metadata"]["version"], VERSION)
        self.assertEqual(market["plugins"][0]["version"], VERSION)
        self.assertEqual(plugin["repository"], "https://github.com/LorchZachery/wrapped-anything")
        self.assertEqual(market["plugins"][0]["name"], "wrapped-anything")
        self.assertIn("netflix wrapped", plugin["keywords"])

    def test_scripts_report_the_same_version(self):
        with open(os.path.join(SKILL_DIR, "scripts", "wrappedkit.py"), encoding="utf-8") as f:
            self.assertIn(f'VERSION = "{VERSION}"', f.read())

    def test_readme_footer_license_and_examples(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertEqual(readme.rstrip("\n").split("\n")[-1], FOOTER)
        self.assertIn("/plugin marketplace add LorchZachery/wrapped-anything", readme)
        self.assertIn("npx skills add LorchZachery/wrapped-anything", readme)
        for img in re.findall(r"\]\((examples/[^)]+\.png)\)", readme):
            self.assertTrue(os.path.exists(os.path.join(ROOT, img)), img)
        with open(os.path.join(ROOT, "LICENSE"), encoding="utf-8") as f:
            self.assertIn("Copyright (c) 2026 Lorch Labs LLC", f.read())

    def test_standard_library_only(self):
        import ast
        import sys
        allowed = set(sys.stdlib_module_names) | {"adapters", "recap", "render", "wrappedkit", "wrapped", "detect", "compare", "find_files"}
        for root, _, files in os.walk(os.path.join(SKILL_DIR, "scripts")):
            for fn in files:
                if fn.endswith(".py"):
                    tree = ast.parse(open(os.path.join(root, fn), encoding="utf-8").read())
                    for node in ast.walk(tree):
                        names = []
                        if isinstance(node, ast.Import):
                            names = [a.name for a in node.names]
                        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                            names = [node.module]
                        for n in names:
                            self.assertIn(n.split(".")[0], allowed, f"{fn} imports {n}")

    def test_html_page_loads_nothing_from_the_internet(self):
        import sys
        sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))
        import render
        page = render.html_page([], "t")
        self.assertNotRegex(page, r"(src|href)=['\"]?(https?:)?//(?!lorchlabs\.com)")
        self.assertNotRegex(page, r"@import|url\(http")
        self.assertNotRegex(page, r"<(script|img|link|iframe)[^>]+(src|href)=")


if __name__ == "__main__":
    unittest.main()
