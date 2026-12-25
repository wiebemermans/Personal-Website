"""Each test puts one fault in a copy of the site and expects exactly that error."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "check_site.py"
PUBLIC = SCRIPT.parent.parent / "public"
# Keep the user's and the system's Git configuration out of the copy.
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

HOME = "public/index.html"
HOME_NL = "public/nl/index.html"
PROJECTS = "public/projects/index.html"
WRC = "public/projects/wrc-predictor/index.html"
NOT_FOUND = "public/404.html"


class CheckSiteTest(unittest.TestCase):
  def setUp(self):
    directory = tempfile.TemporaryDirectory()
    self.addCleanup(directory.cleanup)
    self.root = Path(directory.name)
    shutil.copytree(PUBLIC, self.root / "public", ignore=shutil.ignore_patterns("data"))
    self.git("init", "--quiet")
    self.git("add", ".")

  def git(self, *args):
    subprocess.run(["git", *args], cwd=self.root, env=ENV, check=True)

  def edit(self, path, old, new, count=1):
    """Replace text in the copy and return the line number of the first occurrence."""
    file = self.root / path
    text = file.read_text(encoding="utf-8")
    self.assertIn(old, text)
    file.write_text(text.replace(old, new, count), encoding="utf-8")
    return text[: text.index(old)].count("\n") + 1

  def line(self, path, fragment):
    text = (self.root / path).read_text(encoding="utf-8")
    return text[: text.index(fragment)].count("\n") + 1

  def write(self, path, text):
    file = self.root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    self.git("add", path)

  def check(self):
    result = subprocess.run(
      [sys.executable, "-B", SCRIPT, self.root], env=ENV, capture_output=True, text=True
    )
    self.assertEqual(result.stderr, "")
    return result.returncode, result.stdout.splitlines()[:-1]

  def assertError(self, path, line, message):
    code, errors = self.check()
    self.assertEqual(code, 1)
    self.assertEqual(len(errors), 1, errors)
    self.assertTrue(errors[0].startswith(f"{path}:{line}: "), errors[0])
    self.assertIn(message, errors[0])

  def test_unchanged_copy_passes(self):
    self.assertEqual(self.check(), (0, []))

  def test_broken_link(self):
    line = self.edit(HOME, 'href="projects/f1-predictor/"', 'href="projects/f2-predictor/"')
    self.assertError(HOME, line, "'projects/f2-predictor/' does not exist")

  def test_missing_file(self):
    line = self.edit(HOME, "assets/favicon.svg", "assets/nothing.svg")
    self.assertError(HOME, line, "'assets/nothing.svg' does not exist")

  def test_broken_anchor(self):
    line = self.edit(HOME, "projects/#oxward", "projects/#nothing")
    self.assertError(HOME, line, "anchor '#nothing' not found")

  def test_missing_icon(self):
    line = self.edit(HOME, "icons.svg#python", "icons.svg#nothing")
    self.assertError(HOME, line, "icon '#nothing' not found")

  def test_missing_counterpart(self):
    page = "public/projects/extra.html"
    self.write(page, (self.root / PROJECTS).read_text(encoding="utf-8"))
    self.assertError(page, 1, "no counterpart public/nl/projects/extra.html")

  def test_wrong_language_link(self):
    line = self.edit(HOME, 'href="nl/" hreflang', 'href="nl/projects/" hreflang')
    self.assertError(HOME, line, "no link with hreflang='nl' to nl/index.html")

  def test_id_missing_in_counterpart(self):
    self.edit(HOME_NL, '<section id="about" ', "<section ")
    self.assertError(HOME, self.line(HOME, 'id="about"'), "id 'about' is missing")

  def test_data_name_missing_in_counterpart(self):
    self.edit("public/nl/projects/wrc-predictor/index.html", "data-msg-leader=", "title=")
    line = self.line(WRC, 'data-wrc="prediction"')
    self.assertError(WRC, line, "attribute 'data-msg-leader' is missing")

  def test_other_version_number(self):
    for name in ("style.css", "main.js"):
      with self.subTest(name):
        line = self.edit(HOME, f"{name}?v=", f"{name}?v=9")
        self.assertError(HOME, line, "has version 9")
        self.edit(HOME, f"{name}?v=9", f"{name}?v=")

  def test_no_version_number(self):
    line = self.edit(HOME, "style.css?v=", "style.css?")
    self.assertError(HOME, line, "has no version number")

  def test_header_link_differs(self):
    line = self.edit(PROJECTS, 'href="../#skills"', 'href="../#education"')
    self.assertError(PROJECTS, line, "header differs from index.html")

  def test_header_text_differs_within_a_language(self):
    line = self.edit(PROJECTS, ">Skills</a>", ">Skill</a>")
    self.assertError(PROJECTS, line, "header differs from index.html")

  def test_header_differs_between_languages(self):
    pages = list((self.root / "public/nl").rglob("*.html"))
    for page in pages:
      self.edit(page.relative_to(self.root), "<ul>", '<ul class="x">')
    self.assertError(HOME_NL, self.line(HOME_NL, '<ul class="x">'), "header differs from index.html")

  def test_footer_differs(self):
    line = self.edit(PROJECTS, "Wiebe Mermans</p>\n  </footer>", "W. Mermans</p>\n  </footer>")
    self.assertError(PROJECTS, line, "footer differs from index.html")

  def test_no_h1(self):
    self.edit(NOT_FOUND, "<h1>Page not found</h1>", "<p>Page not found</p>")
    self.assertError(NOT_FOUND, 1, "no <h1>")

  def test_two_h1(self):
    line = self.edit(NOT_FOUND, "<h2>Pagina niet gevonden</h2>", "<h1>Pagina niet gevonden</h1>")
    self.assertError(NOT_FOUND, line, "more than one <h1>")

  def test_skipped_heading_level(self):
    line = self.edit(NOT_FOUND, "<h2>Pagina niet gevonden</h2>", "<h3>Pagina niet gevonden</h3>")
    self.assertError(NOT_FOUND, line, "<h3> skips a heading level")

  def test_no_lang(self):
    line = self.edit(NOT_FOUND, '<html lang="en">', "<html>")
    self.assertError(NOT_FOUND, line, "<html> has no lang")

  def test_wrong_lang(self):
    line = self.edit(HOME_NL, '<html lang="nl">', '<html lang="en">')
    self.assertError(HOME_NL, line, "expected 'nl'")

  def test_image_without_alt(self):
    line = self.edit(NOT_FOUND, "<main>", '<main>\n    <img src="/assets/favicon.svg">')
    self.assertError(NOT_FOUND, line + 1, "<img> has no alt")

  def test_duplicate_id(self):
    line = self.edit(NOT_FOUND, "<main>", '<main id="a">\n    <p id="a">x</p>')
    self.assertError(NOT_FOUND, line + 1, "duplicate id 'a'")

  def test_tag_not_closed(self):
    line = self.edit(NOT_FOUND, "or it has moved.</p>", "or it has moved.")
    self.assertError(NOT_FOUND, line, "<p> is not closed")

  def test_unexpected_end_tag(self):
    line = self.edit(NOT_FOUND, "or it has moved.</p>", "or it has moved.</span></p>")
    self.assertError(NOT_FOUND, line, "unexpected </span>")

  def test_data_file_in_git(self):
    for path in ("public/data/latest.txt", "results.csv"):
      with self.subTest(path):
        self.write(path, "x\n")
        self.assertError(path, 1, "data file tracked by Git")
        self.git("rm", "--quiet", "--force", path)

  def test_private_address(self):
    # Built from parts, so that this file passes the check itself.
    for parts in (("192", "168", "1", "20"), ("10", "0", "0", "5"), ("172", "31", "0", "1"),
                  ("100", "64", "0", "1"), ("192", "168", "x", "x")):
      address = ".".join(parts)
      with self.subTest(address):
        self.write("notes.txt", f"first\nserver: {address}.\n")
        self.assertError("notes.txt", 2, f"private address '{address}'")

  def test_similar_numbers_are_not_private_addresses(self):
    public = ".".join(("172", "32", "0", "1"))
    self.write("notes.txt", f"{public} and path data 10.814.049\n")
    self.assertEqual(self.check(), (0, []))

  def test_fails_without_git(self):
    shutil.rmtree(self.root / ".git")
    self.assertError(".", 1, "cannot list tracked files with git")


if __name__ == "__main__":
  unittest.main()
