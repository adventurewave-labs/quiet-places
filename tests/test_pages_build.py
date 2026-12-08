from html.parser import HTMLParser
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urljoin
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]


class HeaderLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_header = False
        self.links = {}
        self.anchor = None
        self.label = ""

    def handle_starttag(self, tag, attrs):
        if tag == "header":
            self.in_header = True
        if self.in_header and tag == "a":
            self.anchor = dict(attrs)
            self.label = ""

    def handle_data(self, data):
        if self.anchor is not None:
            self.label += data

    def handle_endtag(self, tag):
        if tag == "a" and self.anchor is not None:
            self.links[self.label.strip()] = self.anchor
            self.anchor = None
        if tag == "header":
            self.in_header = False


class PagesBuildTests(unittest.TestCase):
    def test_shared_discovery_links_resolve_under_site_base(self):
        links = {
            "About Quiet Places": "",
            "Presentación en español": "es/",
            "English directory": "directory/",
            "Directorio en español": "directory/es/",
            "Relocation guides": "directory/guides/",
            "Guías de reubicación": "directory/es/guias/",
            "Residency program": "directory/match/",
            "Programa de residencias": "directory/es/vinculacion/",
            "Directory sources and context": "directory/llms.txt",
            "Full directory context": "directory/llms-full.txt",
        }
        for base in ("https://example.test/", "https://example.test/qp-preview/"):
            with self.subTest(base=base), tempfile.TemporaryDirectory() as directory:
                out = Path(directory) / "pages"
                subprocess.run(
                    [sys.executable, str(ROOT / "scripts/build_pages.py"),
                     "--out", str(out), "--base-url", base],
                    check=True, capture_output=True,
                )
                discovery = out / "llms.txt"
                content = discovery.read_text(encoding="utf-8")
                for label, path in links.items():
                    with self.subTest(label=label):
                        self.assertIn(f"- [{label}]({base}{path})", content.splitlines())
                        target = out / path
                        if not path or path.endswith("/"):
                            target /= "index.html"
                        self.assertTrue(target.is_file(), target)
                for path in ("", "es/"):
                    with self.subTest(landing=path):
                        landing = (out / path / "index.html").read_text(encoding="utf-8")
                        refs = re.findall(r'<link rel="describedby" type="text/plain" href="([^"]+)">',
                                          landing)
                        for entry in ("", "index.html"):
                            self.assertEqual(
                                [urljoin(base + path + entry, href) for href in refs],
                                [base + discovery.name],
                            )

    def test_residency_cards_link_to_localized_matching_pages(self):
        base = "https://adventurewave-labs.github.io/quiet-places/"
        for path, heading, href, label, destination, destination_heading in (
            ("", "Residencies", "directory/match/", "Explore residency matching",
             "directory/match/", "Residency match"),
            ("es/", "Residencias", "../directory/es/vinculacion/",
             "Explora la vinculación de residencias", "directory/es/vinculacion/",
             "Vinculación de residencias"),
        ):
            with self.subTest(landing=path):
                landing = (ROOT / "docs" / path / "index.html").read_text(encoding="utf-8")
                card = landing.split(f"<h3>{heading}</h3>", 1)[1].split("</li>", 1)[0]
                self.assertEqual(card.count("<a "), 1)
                self.assertIn(f'<a class="text-link" href="{href}">{label}</a>', card)
                for entry in ("", "index.html"):
                    self.assertEqual(urljoin(base + path + entry, href), base + destination)
                target = (ROOT / "docs" / destination / "index.html").read_text(encoding="utf-8")
                self.assertIn(f"<h1>{destination_heading}</h1>", target)

    def test_landing_navigation_resolves_to_clean_urls(self):
        for path, switch_label, switch_lang, target, guide_label, guide_href in (
            ("", "Español", "es", "es/", "Guides", "directory/guides/"),
            ("es/", "English", "en", "", "Guías", "../directory/es/guias/"),
        ):
            header = HeaderLinks()
            header.feed((ROOT / "docs" / path / "index.html").read_text(encoding="utf-8"))
            switch = header.links[switch_label]
            self.assertEqual(switch["lang"], switch_lang)
            self.assertEqual(switch["hreflang"], switch_lang)
            self.assertEqual(header.links[guide_label]["href"], guide_href)
            for base in (
                "https://adventurewave-labs.github.io/quiet-places/",
                "https://preview.example.test/staging/quiet-places/",
            ):
                for entry in ("", "index.html"):
                    with self.subTest(url=base + path + entry):
                        source = base + path + entry
                        self.assertEqual(urljoin(source, header.links["Quiet Places"]["href"]), base + path)
                        self.assertEqual(urljoin(source, switch["href"]), base + target)

    def test_project_subpath_supports_place_and_language_navigation(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "pages"
            subprocess.run(
                [sys.executable, str(ROOT / "scripts/build_pages.py"), "--out", str(out),
                 "--base-url", "https://adventurewave-labs.github.io/quiet-places/"],
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                check=True, capture_output=True,
            )
            home = (out / "directory/index.html").read_text()
            self.assertIn('href="/quiet-places/directory/es/"', home)
            self.assertIn('href="/quiet-places/directory/assets/style.css"', home)
            self.assertTrue((out / "directory/es/index.html").is_file())
            place = (out / "directory/places/bacalar/index.html").read_text()
            self.assertIn('href="https://adventurewave-labs.github.io/quiet-places/directory/places/bacalar/"', place)
            self.assertTrue((out / "directory/guides/bacalar/index.html").is_file())
            self.assertTrue((out / "directory/match/index.html").is_file())
            self.assertFalse((out / "directory/.quiet-places-build").exists())
            for path, title, badge, heading, guide_href, guide_label in (
                ("index.html", "Directory and releases", "Releases", "Release notes",
                 "directory/guides/", "Guides"),
                ("es/index.html", "Directorio y versiones", "Versiones", "Notas de versión",
                 "../directory/es/guias/", "Guías"),
            ):
                with self.subTest(landing=path):
                    landing = (out / path).read_text(encoding="utf-8")
                    header = landing.partition("<header ")[2].partition("</header>")[0]
                    nav = header.partition("<nav ")[2].partition("</nav>")[0]
                    self.assertIn(f'<a href="{guide_href}">{guide_label}</a>', nav)
                    self.assertTrue(
                        ((out / path).parent / guide_href / "index.html").is_file(),
                        f"Missing built guide index for {path}",
                    )
                    self.assertIn(f"<title>Quiet Places | {title}</title>", landing)
                    self.assertIn(f'<p class="status">{badge}</p>', landing)
                    self.assertIn(f'<h2 id="version">{heading}</h2>', landing)
                    self.assertIn(
                        'href="https://github.com/adventurewave-labs/quiet-places/releases"',
                        landing,
                    )
            namespace = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
            root = ElementTree.parse(out / "sitemap.xml")
            urls = [node.text for node in root.iter(namespace + "loc")]
            base = "https://adventurewave-labs.github.io/quiet-places/"
            self.assertIn(base, urls)
            self.assertIn(base + "es/", urls)
            self.assertIn(base + "directory/places/bacalar/", urls)
            self.assertEqual(len(urls), len(set(urls)))
            for name in ("sitemap.xml", "llms.txt"):
                self.assertEqual((out / name).read_bytes(), (ROOT / "docs" / name).read_bytes())
            live = ROOT / "docs/directory"
            generated = out / "directory"
            expected = {path.relative_to(generated): path.read_bytes()
                        for path in generated.rglob("*") if path.is_file()}
            committed = {path.relative_to(live): path.read_bytes()
                         for path in live.rglob("*") if path.is_file()}
            self.assertEqual(committed, expected, "Regenerate docs/directory from the release build")
