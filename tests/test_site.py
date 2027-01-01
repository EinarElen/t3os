"""Keep the Fedora setup prompt in sync."""
import html
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text()
PAGE = (ROOT / "site/public/index.html").read_text()


class SiteTests(unittest.TestCase):
    def test_fedora_setup(self):
        clone = re.search(r"^git clone .*", README, re.M).group()
        self.assertIn("--branch fedora", clone)
        self.assertIn(clone, (ROOT / "docs/setup-by-hand.md").read_text())
        self.assertNotIn("pingdotgg/t3os/releases", PAGE)

    def test_prompts_are_the_one_in_the_readme(self):
        prompt = re.search(r"```text\n(.*?)\n```", README, re.S).group(1)
        shown = re.search(r'<pre id="prompt">(.*?)</pre>', PAGE, re.S).group(1)
        self.assertEqual(html.unescape(shown), prompt)
        # Without a repo in the link, T3 Code opens a draft with no project.
        link = html.unescape(re.search(r'<a class="open" href="([^"]+)"', PAGE).group(1))
        self.assertEqual(link.split("?")[0], "https://app.t3.codes/new")
        self.assertEqual(parse_qs(urlsplit(link).query), {"prompt": [prompt]})

    def test_files_on_the_page_exist(self):
        for path in re.findall(r'(?:href="|url\(|t3os\.dev)(/[\w./-]+\.\w+)', PAGE):
            self.assertTrue((ROOT / "site/public" / path[1:]).is_file(), path)


if __name__ == "__main__":
    unittest.main()
