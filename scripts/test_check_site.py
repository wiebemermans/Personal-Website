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
SITEMAP = "public/sitemap.xml"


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

  def list_in_sitemap(self, *addresses):
    entries = "".join(f"  <url><loc>{address}</loc></url>\n" for address in addresses)
    self.edit(SITEMAP, "</urlset>", f"{entries}</urlset>")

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

  def test_invalid_url(self):
    line = self.edit(HOME, 'href="projects/f1-predictor/"', 'href="http://[abc"')
    self.assertError(HOME, line, "invalid URL 'http://[abc'")

  def test_root_absolute_url(self):
    line = self.edit(HOME, 'href="css/style.css', 'href="/css/style.css')
    self.assertError(HOME, line, "is root-absolute")

  def test_relative_url_on_the_404_page(self):
    line = self.edit(NOT_FOUND, 'href="/assets/favicon.svg"', 'href="assets/favicon.svg"')
    self.assertError(NOT_FOUND, line, "is relative")

  def test_valid_urls_and_languages(self):
    self.edit(HOME, 'href="#main"', 'href="#%6Dain"')
    self.edit(HOME, "</main>", '<p><a href="#top">a</a> <a href="#">b</a> <a href="/data/x">c</a></p></main>')
    self.edit(HOME, '<html lang="en">', '<html lang="en-GB">')
    self.edit(HOME_NL, '<html lang="nl">', '<html lang="nl-BE">')
    self.assertEqual(self.check(), (0, []))

  def test_not_utf8(self):
    file = self.root / NOT_FOUND
    line = self.line(NOT_FOUND, "or it has moved")
    file.write_bytes(file.read_bytes().replace(b"or it has moved", b"or it has moved \xff"))
    self.assertError(NOT_FOUND, line, "not UTF-8")

  def test_broken_anchor(self):
    line = self.edit(HOME, 'href="#main"', 'href="#nothing"')
    self.assertError(HOME, line, "anchor '#nothing' not found")

  def test_missing_icon(self):
    line = self.edit(HOME, "icons.svg#python", "icons.svg#nothing")
    self.assertError(HOME, line, "icon '#nothing' not found")

  def test_use_without_icon_name(self):
    line = self.edit(HOME, "icons.svg#python", "icons.svg")
    self.assertError(HOME, line, "names no icon")

  def test_broken_icon_sprite(self):
    line = self.edit("public/assets/icons.svg", "<symbol", "<!-- a -- b --><symbol")
    self.assertError("public/assets/icons.svg", line, "not well-formed XML")

  def test_missing_counterpart(self):
    page = "public/projects/extra.html"
    text = (self.root / PROJECTS).read_text(encoding="utf-8")
    self.write(page, text.replace('projects/">\n', 'projects/extra.html">\n'))
    self.list_in_sitemap("https://wiebemermans.be/projects/extra.html")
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

  def test_missing_data_name_is_reported_where_it_is(self):
    line = self.line(WRC, 'data-wrc="prediction"')
    # The first of the two blocks, and one of a row of equal names.
    self.edit("public/nl/projects/wrc-predictor/index.html", "data-msg-loading=", "title=")
    self.assertError(WRC, line, "attribute 'data-msg-loading' is missing")
    self.edit("public/nl/projects/wrc-predictor/index.html", "title=", "data-msg-loading=")
    line = self.line(WRC, 'data-col="make"')
    self.edit("public/nl/projects/wrc-predictor/index.html", ' data-col="make"', "")
    self.assertError(WRC, line, "attribute 'data-col' is missing")

  def test_no_link_to_versioned_file(self):
    for tag, name in (('<link rel="stylesheet"', "css/style.css"), ("<script ", "js/main.js")):
      with self.subTest(name):
        text = (self.root / WRC).read_text(encoding="utf-8")
        start = text.index(tag)
        self.edit(WRC, text[start : text.index("\n", start)], "<!-- gone -->")
        self.assertError(WRC, 1, f"no link to {name}")
        (self.root / WRC).write_text(text, encoding="utf-8")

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

  def test_missing_header_and_footer(self):
    for tag in ("header", "footer"):
      with self.subTest(tag):
        self.edit(PROJECTS, f'class="site-{tag}"', 'class="other"')
        self.assertError(PROJECTS, 1, f"no <{tag} class='site-{tag}'>")
        self.edit(PROJECTS, 'class="other"', f'class="site-{tag}"')

  def test_new_page_is_compared_with_the_home_page(self):
    for folder, link, new_link in (("public", "nl/", "nl/about.html"), ("public/nl", "../", "../about.html")):
      home = (self.root / folder / "index.html").read_text(encoding="utf-8")
      page = home.replace('href="#', 'href="./#').replace(f'href="{link}" hreflang', f'href="{new_link}" hreflang')
      for address in ("https://wiebemermans.be/nl/", "https://wiebemermans.be/"):
        page = page.replace(f'"{address}"', f'"{address}about.html"')
      self.write(f"{folder}/about.html", page)
    self.list_in_sitemap("https://wiebemermans.be/about.html", "https://wiebemermans.be/nl/about.html")
    self.assertEqual(self.check(), (0, []))
    line = self.edit("public/about.html", ">Skills</a>", ">Skill</a>")
    self.assertError("public/about.html", line, "header differs from index.html")

  def test_missing_home_page(self):
    (self.root / HOME).unlink()
    code, errors = self.check()
    self.assertEqual(code, 1)
    self.assertTrue(any(e.startswith(f"{HOME}:1: home page is missing") for e in errors), errors)

  def test_wrong_absolute_address(self):
    for path, start, url, wrong in (
      (PROJECTS, '<link rel="canonical" href="', "projects/", ""),
      (PROJECTS, '<meta property="og:url" content="', "projects/", "projects/index.html"),
      (PROJECTS, '<link rel="alternate" hreflang="en" href="', "projects/", "nl/projects/"),
      (PROJECTS, '<link rel="alternate" hreflang="nl" href="', "nl/projects/", "projects/"),
      (PROJECTS, '<link rel="alternate" hreflang="x-default" href="', "projects/", "nl/projects/"),
      (HOME_NL, '<link rel="canonical" href="', "nl/", ""),
      (HOME_NL, '<link rel="alternate" hreflang="x-default" href="', "", "nl/"),
    ):
      with self.subTest(path=path, start=start):
        right, fault = (f'{start}https://wiebemermans.be/{end}"' for end in (url, wrong))
        line = self.edit(path, right, fault)
        self.assertError(path, line, f"expected 'https://wiebemermans.be/{url}'")
        self.edit(path, fault, right)

  def test_missing_or_repeated_absolute_address(self):
    lines = (self.root / PROJECTS).read_text(encoding="utf-8").splitlines(keepends=True)
    for fragment in (
      'rel="canonical"', 'property="og:url"', 'property="og:image"',
      'rel="alternate" hreflang="en"', 'rel="alternate" hreflang="nl"', 'hreflang="x-default"',
    ):
      with self.subTest(fragment):
        line = self.line(PROJECTS, fragment)
        element = lines[line - 1]
        self.edit(PROJECTS, element, "")
        self.assertError(PROJECTS, 1, "0 times <")
        self.edit(PROJECTS, "".join(lines[:line - 1]), "".join(lines[:line - 1]) + element * 2)
        self.assertError(PROJECTS, line + 1, "2 times <")
        self.edit(PROJECTS, element * 2, element)

  def test_share_image(self):
    right = 'property="og:image" content="https://wiebemermans.be/assets/share.png"'
    for url in ("../assets/share.png", "https://wiebemermans.be/css/style.css"):
      with self.subTest(url):
        fault = f'property="og:image" content="{url}"'
        line = self.edit(PROJECTS, right, fault)
        self.assertError(PROJECTS, line, f"has '{url}', expected 'https://wiebemermans.be/assets/share.png'")
        self.edit(PROJECTS, fault, right)

  def test_missing_share_image(self):
    (self.root / "public/assets/share.png").unlink()
    code, errors = self.check()
    self.assertEqual(code, 1)
    pages = list((self.root / "public").rglob("index.html"))
    self.assertEqual(len(errors), len(pages), errors)  # one on every page except 404.html
    for error in errors:
      self.assertIn("share.png', which does not exist", error)

  def test_page_missing_from_the_sitemap(self):
    self.edit(SITEMAP, "  <url><loc>https://wiebemermans.be/nl/projects/</loc></url>\n", "")
    self.assertError(SITEMAP, 1, "no entry for 'https://wiebemermans.be/nl/projects/'")

  def test_page_only_in_a_sitemap_comment(self):
    entry = "<url><loc>https://wiebemermans.be/nl/projects/</loc></url>"
    self.edit(SITEMAP, entry, f"<!-- {entry} -->")
    self.assertError(SITEMAP, 1, "no entry for 'https://wiebemermans.be/nl/projects/'")

  def test_unknown_page_in_the_sitemap(self):
    for name in ("about/", "404.html", "projects/index.html"):
      with self.subTest(name):
        url = f"https://wiebemermans.be/{name}"
        line = self.line(SITEMAP, "</urlset>")
        self.list_in_sitemap(url)
        self.assertError(SITEMAP, line, f"'{url}' is not the address of a page")
        self.edit(SITEMAP, f"  <url><loc>{url}</loc></url>\n", "")

  def test_page_twice_in_the_sitemap(self):
    line = self.line(SITEMAP, "</urlset>")
    self.list_in_sitemap("https://wiebemermans.be/projects/")
    self.assertError(SITEMAP, line, "'https://wiebemermans.be/projects/' is listed twice")

  def test_broken_sitemap(self):
    line = self.edit(SITEMAP, "</loc></url>", "</url>")
    self.assertError(SITEMAP, line, "not well-formed XML")

  def test_missing_sitemap(self):
    (self.root / SITEMAP).unlink()
    self.assertError(SITEMAP, 1, "does not exist")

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

  def test_tag_never_closed(self):
    line = self.line(NOT_FOUND, "<html")
    self.edit(NOT_FOUND, "</html>", "")
    self.assertError(NOT_FOUND, line, "<html> is never closed")

  def test_self_closed_element(self):
    line = self.edit(NOT_FOUND, "<main>", "<main>\n    <div/>")
    self.assertError(NOT_FOUND, line + 1, "<div/> is not a void element")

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
                  ("100", "64", "0", "1"), ("192", "168", "x", "x"), ("192", "168", ""),
                  ("192", "168", "*"), ("192", "168", "1", "x"), ("10", "0", "0", "x"),
                  ("172", "16", "x"), ("fd12", "3456", "", "1"), ("fe80", "", "1")):
      address = (":" if parts[0].startswith("f") else ".").join(parts)
      with self.subTest(address):
        self.write("notes.txt", f"first\nserver: {address}.\n")
        self.assertError("notes.txt", 2, f"private address '{address}'")

  def test_similar_numbers_are_not_private_addresses(self):
    public = ".".join(("172", "32", "0", "1"))
    path_data = ".".join(("10", "1", "2", "3"))
    versions = "10.x, 10.4.1, 172.16.1, 10.814.049, feed::before and de:ad:be:ef"
    self.write("notes.txt", f'{public}, {versions}\n<path d="M3 {path_data}z"/>\n')
    self.assertEqual(self.check(), (0, []))

  def test_fails_without_git(self):
    # Renamed, not deleted: Git's object files are read-only, which stops rmtree on Windows.
    (self.root / ".git").rename(self.root / "no-git")
    self.assertError(".", 1, "cannot list tracked files with git")


if __name__ == "__main__":
  unittest.main()
