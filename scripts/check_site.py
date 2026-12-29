#!/usr/bin/env python3
"""Check the site, which has no build step.

It checks links, absolute addresses, both languages, copied blocks, HTML and Git.

Usage: check_site.py [repository root]. Prints one line per error, exit code 1 if there are any.
"""

import difflib
import posixpath
import re
import subprocess
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

# The server shows 404.html at any path, in both languages: it has no counterpart, no shared
# header and footer and no versioned files (see CLAUDE.md, "URLs").
SPECIAL = "404.html"
BASE_URL = "https://wiebemermans.be/"  # for the URLs that must be absolute
SHARE_IMAGE = f"{BASE_URL}assets/share.png"  # og:image, the same one on every page
SITEMAP = "sitemap.xml"
LIVE_DATA = "/data/"  # served by the server, absent from the repository
VERSIONED = ("css/style.css", "js/main.js")
VOID = set("area base br col embed hr img input link meta source track wbr".split())
TRANSLATED = {"alt", "aria-label", "title"}
DATA_SUFFIXES = set(".csv .db .json .jsonl .ndjson .parquet .pkl .sqlite .sqlite3 .tsv .xlsx".split())
# Private, link-local and carrier-grade NAT (VPN) addresses, also with x or * for a part.
PRIVATE_ADDRESS = re.compile(
  r"(?<![\w.:])(?:"
  r"192\.168\.(?:[\dx*]{1,3}(?:\.[\dx*]{1,3})?)?"
  r"|10\.(?:\d{1,3}(?:\.(?:\d{1,3}|[x*])){2}|x\.x\.x)(?!\.?\d)"
  r"|(?:172\.(?:1[6-9]|2\d|3[01])|169\.254|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))"
  r"(?:(?:\.\d{1,3}){2}|(?:\.\d{1,3})?(?:\.[x*])+)(?!\.?\d)"
  r"|(?:fd[0-9a-f]{2}|fe[89ab][0-9a-f])(?::[0-9a-f]{0,4}){2,}(?!\w)"
  r")",
  re.IGNORECASE,
)
SVG_PATH_DATA = re.compile(r'\sd="[^"]*"')  # compact path numbers can look like addresses


def primary(language):
  """'en' for 'en-GB'."""
  return language.split("-")[0].lower()


def address(name):
  """The public URL of a page, without index.html."""
  return BASE_URL + re.sub(r"(^|/)index\.html$", r"\1", name)


class Page(HTMLParser):
  """A parsed page: its elements, its events (for comparing blocks) and unbalanced tags."""

  def __init__(self, name, text):
    super().__init__()
    self.name = name
    self.lang = "nl" if name.startswith("nl/") else "en"
    self.elements, self.events, self.stack, self.problems = [], [], [], []
    self.feed(text)
    self.close()
    for element in self.stack:
      self.problems.append((element["line"], f"<{element['tag']}> is never closed"))
      element["end"] = len(self.events)

  def handle_starttag(self, tag, attrs):
    element = {
      "tag": tag,
      "attrs": {key: value or "" for key, value in attrs},
      "line": self.getpos()[0],
      "template": any(parent["tag"] == "template" for parent in self.stack),
      "start": len(self.events),
    }
    self.elements.append(element)
    self.events.append(("start", element["line"], element))
    if tag in VOID:
      element["end"] = len(self.events)
    else:
      self.stack.append(element)

  def handle_startendtag(self, tag, attrs):
    in_svg = tag == "svg" or any(parent["tag"] == "svg" for parent in self.stack)
    self.handle_starttag(tag, attrs)
    if tag not in VOID:
      if not in_svg:
        self.problems.append((self.getpos()[0], f"<{tag}/> is not a void element"))
      self.handle_endtag(tag)

  def handle_endtag(self, tag):
    # End tags that HTML lets you omit (</p>, </li>) are required here, on purpose.
    line = self.getpos()[0]
    if not any(element["tag"] == tag for element in self.stack):
      self.problems.append((line, f"unexpected </{tag}>"))
      return
    while True:
      element = self.stack.pop()
      self.events.append(("end", line, element["tag"]))
      element["end"] = len(self.events)
      if element["tag"] == tag:
        return
      self.problems.append((element["line"], f"<{element['tag']}> is not closed"))

  def handle_data(self, data):
    if data.strip():
      self.events.append(("text", self.getpos()[0], " ".join(data.split())))


class Site:
  def __init__(self, root):
    self.root = root
    self.public = root / "public"
    self.errors = []
    self.pages = {}
    for path in sorted(self.public.rglob("*.html")):
      name = path.relative_to(self.public).as_posix()
      if not name.startswith(LIVE_DATA[1:]):
        self.pages[name] = Page(name, self.read(name))
    self.svg_ids = {}

  def error(self, name, line, message):
    self.errors.append((f"public/{name}", line, message))

  def read(self, name):
    data = (self.public / name).read_bytes()
    try:
      return data.decode()
    except UnicodeDecodeError as problem:
      self.error(name, data[: problem.start].count(b"\n") + 1, "not UTF-8")
      return data.decode(errors="replace")

  def resolve(self, name, url):
    """The (file, fragment) in public/ that a URL on a page points to.

    None if it is external, live data or invalid.
    """
    try:
      parts = urlsplit(url)
    except ValueError:
      return None
    if parts.scheme or parts.netloc or parts.path.startswith(LIVE_DATA):
      return None
    path, fragment = unquote(parts.path), unquote(parts.fragment)
    if not path:
      return name, fragment
    base = "" if path.startswith("/") else posixpath.dirname(name)
    target = posixpath.normpath(posixpath.join(base, path.lstrip("/")))
    if (self.public / target).is_dir():
      target = posixpath.normpath(posixpath.join(target, "index.html"))
    elif path.endswith("/"):
      target += "/"
    return target, fragment

  def ids(self, target):
    if target in self.pages:
      return {e["attrs"]["id"] for e in self.pages[target].elements if "id" in e["attrs"]}
    if target not in self.svg_ids:
      try:
        tree = ElementTree.parse(self.public / target)
        self.svg_ids[target] = {e.get("id") for e in tree.iter()}
      except ElementTree.ParseError as problem:
        self.error(target, problem.position[0], f"not well-formed XML: {problem}")
        self.svg_ids[target] = None  # unknown, so don't report every icon as missing
    return self.svg_ids[target]

  def check_links(self, page):
    for element in page.elements:
      for key in ("href", "src"):
        url = element["attrs"].get(key)
        if url is not None and (message := self.link_problem(page.name, element["tag"], url)):
          self.error(page.name, element["line"], message)

  def link_problem(self, name, tag, url):
    try:
      parts = urlsplit(url)
    except ValueError:
      return f"invalid URL '{url}'"
    if not (parts.scheme or parts.netloc) and parts.path and not parts.path.startswith(LIVE_DATA):
      if name == SPECIAL and not parts.path.startswith("/"):
        return f"'{url}' is relative, but this page is shown at any path"
      if name != SPECIAL and parts.path.startswith("/"):
        return f"'{url}' is root-absolute, use a relative URL"
    if not (found := self.resolve(name, url)):
      return None
    target, fragment = found
    if target.startswith("..") or not (self.public / target).is_file():
      return f"'{url}' does not exist"
    if tag == "use" and not fragment:
      return f"'{url}' names no icon (#name)"
    if target.endswith(".html") and fragment.lower() in ("", "top"):
      return None  # the top of the page
    if fragment and target.endswith((".html", ".svg")):
      ids = self.ids(target)
      if ids is not None and fragment not in ids:
        kind = "icon" if target.endswith(".svg") else "anchor"
        return f"{kind} '#{fragment}' not found in {target}"
    return None

  def check_html(self, page):
    for line, message in page.problems:
      self.error(page.name, line, message)
    # Without any <h1> that is the one error to report, not the headings after it.
    has_h1 = any(e["tag"] == "h1" and not e["template"] for e in page.elements)
    seen, level, h1_count = {}, 0 if has_h1 else 1, 0
    html = next((e for e in page.elements if e["tag"] == "html"), None)
    lang = html["attrs"].get("lang") if html else None
    if not lang:
      self.error(page.name, html["line"] if html else 1, "<html> has no lang")
    elif page.name != SPECIAL and primary(lang) != page.lang:
      self.error(page.name, html["line"], f"lang is '{lang}', expected '{page.lang}'")
    for element in page.elements:
      tag, attrs, line = element["tag"], element["attrs"], element["line"]
      if "id" in attrs:
        if attrs["id"] in seen:
          self.error(page.name, line, f"duplicate id '{attrs['id']}' (first on line {seen[attrs['id']]})")
        seen.setdefault(attrs["id"], line)
      if tag == "img" and "alt" not in attrs:
        self.error(page.name, line, "<img> has no alt")
      if re.fullmatch("h[1-6]", tag) and not element["template"]:
        if tag == "h1":
          h1_count += 1
          if h1_count > 1:
            self.error(page.name, line, "more than one <h1>")
        if int(tag[1]) > level + 1:
          self.error(page.name, line, f"<{tag}> skips a heading level")
        level = int(tag[1])
    if not h1_count:
      self.error(page.name, 1, "no <h1>")

  def check_counterpart(self, page):
    other = page.name[3:] if page.lang == "nl" else f"nl/{page.name}"
    if other not in self.pages:
      self.error(page.name, 1, f"no counterpart public/{other}")
      return
    other_lang = "en" if page.lang == "nl" else "nl"
    links = [e for e in page.elements if e["tag"] == "a" and primary(e["attrs"].get("hreflang", "")) == other_lang]
    if not any(self.resolve(page.name, e["attrs"].get("href", "")) == (other, "") for e in links):
      line = links[0]["line"] if links else 1
      self.error(page.name, line, f"no link with hreflang='{other_lang}' to {other}")
    for missing in self.ids(page.name) - self.ids(other):  # duplicates: check_html
      line = next(e["line"] for e in page.elements if e["attrs"].get("id") == missing)
      self.error(page.name, line, f"id '{missing}' is missing in {other}")
    self.check_data_names(page, self.pages[other])

  def check_addresses(self, page):
    """The absolute URLs in the <head>, for search engines and link previews."""
    english = page.name[3:] if page.lang == "nl" else page.name
    for tag, attrs, value, url in (
      ("link", {"rel": "canonical"}, "href", address(page.name)),
      ("meta", {"property": "og:url"}, "content", address(page.name)),
      ("link", {"rel": "alternate", "hreflang": "en"}, "href", address(english)),
      ("link", {"rel": "alternate", "hreflang": "nl"}, "href", address(f"nl/{english}")),
      ("link", {"rel": "alternate", "hreflang": "x-default"}, "href", address(english)),
      ("meta", {"property": "og:image"}, "content", SHARE_IMAGE),
    ):
      label = f"<{tag} {' '.join(f'{key}={text!r}' for key, text in attrs.items())}>"
      found = [e for e in page.elements if e["tag"] == tag and attrs.items() <= e["attrs"].items()]
      if len(found) != 1:
        line = found[1]["line"] if found else 1
        self.error(page.name, line, f"{len(found)} times {label}, expected once")
        continue
      line, actual = found[0]["line"], found[0]["attrs"].get(value, "")
      if actual != url:
        self.error(page.name, line, f"{label} has '{actual}', expected '{url}'")
      elif url == SHARE_IMAGE and not (self.public / url.removeprefix(BASE_URL)).is_file():
        self.error(page.name, line, f"{label} has '{actual}', which does not exist")

  def check_sitemap(self):
    """The sitemap lists every page exactly once, and nothing else."""
    if not (self.public / SITEMAP).is_file():
      self.error(SITEMAP, 1, "does not exist")
      return
    text = self.read(SITEMAP)
    try:
      ElementTree.fromstring(text)
    except ElementTree.ParseError as problem:
      self.error(SITEMAP, problem.position[0], f"not well-formed XML: {problem}")
      return
    # ElementTree has no line numbers, so find the entries in the text, without the comments.
    text = re.sub(r"<!--.*?-->", lambda match: "\n" * match[0].count("\n"), text, flags=re.DOTALL)
    missing = {address(name) for name in self.pages if name != SPECIAL}
    seen = set()
    for match in re.finditer(r"<loc>\s*(.*?)\s*</loc>", text, re.DOTALL):
      line, url = text.count("\n", 0, match.start()) + 1, match[1]
      if url in seen:
        self.error(SITEMAP, line, f"'{url}' is listed twice")
      elif url not in missing:
        self.error(SITEMAP, line, f"'{url}' is not the address of a page")
      seen.add(url)
      missing.discard(url)
    for url in missing:
      self.error(SITEMAP, 1, f"no entry for '{url}'")

  def check_data_names(self, page, other):
    """Both languages use the same data-* attributes, equally often."""
    mine, theirs = (
      [
        (token, element["line"])
        for element in p.elements
        for token in [element["tag"], *sorted(k for k in element["attrs"] if k.startswith("data-"))]
      ]
      for p in (page, other)
    )
    names, other_names = ([token for token, _ in tokens] for tokens in (mine, theirs))
    surplus = Counter(names) - Counter(other_names)
    # Align both sequences (with the tags, to tell repeats apart) to find which one is extra.
    matcher = difflib.SequenceMatcher(None, names, other_names, autojunk=False)
    unmatched = [i for op, start, end, *_ in matcher.get_opcodes() if op != "equal" for i in range(start, end)]
    for name, count in surplus.items():
      if name.startswith("data-"):
        everywhere = [i for i, token in enumerate(names) if token == name]
        for i in ([i for i in unmatched if names[i] == name] or everywhere[::-1])[:count]:
          self.error(page.name, mine[i][1], f"attribute '{name}' is missing in {other.name}")

  def check_versions(self):
    found = []
    for page in self.pages.values():
      if page.name == SPECIAL:
        continue
      linked = set()
      for element in page.elements:
        url = element["attrs"].get("href") or element["attrs"].get("src") or ""
        target = self.resolve(page.name, url)
        if target and target[0] in VERSIONED:
          linked.add(target[0])
          version = re.fullmatch(r"v=(\d+)", urlsplit(url).query)
          if version:
            found.append((page.name, element["line"], target[0], version[1]))
          else:
            self.error(page.name, element["line"], f"'{url}' has no version number (?v=N)")
      for missing in set(VERSIONED) - linked:
        self.error(page.name, 1, f"no link to {missing}")
    if found:
      expected = Counter(version for *_, version in found).most_common(1)[0][0]
      for name, line, target, version in found:
        if version != expected:
          self.error(name, line, f"{target} has version {version}, elsewhere it is {expected}")

  def block(self, page, tag, translate):
    """The header or footer as comparable (line, token) pairs.

    Link targets are resolved and made independent of the page's place and language. With
    translate, the text is left out too, to compare the two languages.
    """
    element = next(
      (e for e in page.elements if e["tag"] == tag and f"site-{tag}" in e["attrs"].get("class", "").split()),
      None,
    )
    if not element:
      return None
    tokens = []
    for kind, line, value in page.events[element["start"] : element["end"]]:
      if kind == "text":
        value = "text" if translate else f"text '{value}'"
      elif kind == "end":
        value = f"</{value}>"
      else:
        attrs = dict(value["attrs"])
        attrs.pop("aria-current", None)
        is_language_link = primary(attrs.get("hreflang", page.lang)) != page.lang
        for key in attrs:
          if key in ("href", "src") and is_language_link:
            attrs[key] = "(counterpart)"  # where it points to is checked in check_counterpart
          elif key in ("href", "src") and (found := self.resolve(page.name, attrs[key])):
            target, fragment = found
            if page.lang == "nl":
              in_other = target.endswith(".html") and not target.startswith("nl/")
              target = f"(en) {target}" if in_other else target.removeprefix("nl/")
            attrs[key] = f"{target}#{fragment}" if fragment else target
          elif key in ("hreflang", "lang") and primary(attrs[key]) != page.lang:
            attrs[key] = "(other)"
          elif key in TRANSLATED and translate:
            attrs[key] = "(text)"
        value = f"<{value['tag']}{''.join(f' {k}={v!r}' for k, v in sorted(attrs.items()))}>"
      tokens.append((line, value))
    return tokens

  def check_blocks(self):
    """Compare each page with its language's home page, and the two home pages."""
    pages = [p for name, p in self.pages.items() if name != SPECIAL]
    homes = {}
    for lang, name in (("en", "index.html"), ("nl", "nl/index.html")):
      if name in self.pages:
        homes[lang] = self.pages[name]
      else:
        self.error(name, 1, "home page is missing, so headers and footers can't be compared with it")
    pairs = [(p, homes[p.lang], False) for p in pages if p.lang in homes and p is not homes[p.lang]]
    if len(homes) == 2:
      pairs.append((homes["nl"], homes["en"], True))
    for tag in ("header", "footer"):
      for page in pages:
        if self.block(page, tag, False) is None:
          self.error(page.name, 1, f"no <{tag} class='site-{tag}'>")
      for page, reference, translate in pairs:
        mine = self.block(page, tag, translate)
        theirs = self.block(reference, tag, translate)
        if mine is None or theirs is None:
          continue
        for i in range(max(len(mine), len(theirs))):
          line, got = mine[i] if i < len(mine) else (mine[-1][0], "nothing")
          expected = theirs[i][1] if i < len(theirs) else "nothing"
          if got != expected:
            self.error(page.name, line, f"{tag} differs from {reference.name}: {got}, expected {expected}")
            break

  def check_git(self):
    try:
      listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=self.root, capture_output=True, check=True
      ).stdout.decode()
    except (OSError, subprocess.CalledProcessError) as problem:
      lines = getattr(problem, "stderr", b"").decode().splitlines()
      reason = lines[0] if lines else str(problem)
      self.errors.append((".", 1, f"cannot list tracked files with git: {reason}"))
      return
    for name in filter(None, listed.split("\0")):
      if name.startswith("public/data/") or Path(name).suffix.lower() in DATA_SUFFIXES:
        self.errors.append((name, 1, "data file tracked by Git"))
      path = self.root / name
      if not path.is_file():
        continue
      lines = path.read_bytes().decode(errors="replace").splitlines()
      for number, line in enumerate(lines, 1):
        if found := PRIVATE_ADDRESS.search(SVG_PATH_DATA.sub("", line)):
          self.errors.append((name, number, f"private address '{found[0]}'"))

  def check(self):
    if not self.pages:
      self.errors.append(("public", 1, "no pages found"))
    for page in self.pages.values():
      self.check_html(page)
      self.check_links(page)
      if page.name != SPECIAL:
        self.check_counterpart(page)
        self.check_addresses(page)
    self.check_sitemap()
    self.check_versions()
    self.check_blocks()
    self.check_git()
    return sorted(set(self.errors))


def main(argv):
  root = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent
  site = Site(root)
  errors = site.check()
  for path, line, message in errors:
    print(f"{path}:{line}: {message}")
  print(f"{len(errors)} error(s), {len(site.pages)} pages checked")
  return 1 if errors else 0


if __name__ == "__main__":
  sys.exit(main(sys.argv))
