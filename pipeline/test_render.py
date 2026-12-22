import unittest
import json
import re
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

import render


class PageStructure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []
        self.meta = {}
        self.headings = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a":
            self.links.append(attrs.get("href"))
        if tag == "meta" and attrs.get("name"):
            self.meta[attrs['name']] = attrs.get('content')
        if tag == "h1":
            self.headings += 1


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.item = {
            "source": "πηγή", "url": "https://example.com/?a=1&b=2",
            "greek_title": "Νέα & έρευνα", "greek_summary": "Ελληνική περίληψη",
            "topics": ["μοντέλα"], "published_at": "2026-09-24T12:00:00+00:00",
        }
        self.issue = {
            "number": 3, "week": "2026-W36",
            "date_from": "2026-08-30T21:00:00+00:00",
            "date_to": "2026-09-06T21:00:00+00:00",
            "editorial": "Εβδομαδιαία επισκόπηση", "items": [self.item],
        }
        self.daily = {
            "number": 1, "day": "2026-09-24",
            "editorial": "Σημερινή επισκόπηση", "items": [self.item],
        }

    def check_page(self, content):
        structure = PageStructure()
        structure.feed(content)
        self.assertIn("content", structure.ids)
        self.assertIn("#content", structure.links)
        self.assertIn("/foundation.css", content)
        self.assertIn("/style.css", content)
        self.assertNotIn("/site.js", content)

    def test_footer_toolbout_link_is_source_tagged(self):
        page = render.render_issue_html(self.issue, 1)
        self.assertIn(
            "href='https://toolbout.com/?utm_source=argus&amp;utm_medium=referral&amp;utm_campaign=footer'",
            page,
        )
        self.assertNotIn("href='https://toolbout.com'", page)

    def test_house_link_closes_each_edition_once(self):
        pages = [
            ("home", render.render_index([self.daily], self.issue, 1)),
            ("home", render.render_index([], self.issue, 1)),
            ("daily", render.render_daily_page(self.daily)),
            ("weekly", render.render_issue_html(self.issue, 1)),
        ]
        for campaign, content in pages:
            with self.subTest(page=content.split("<title>")[1].split("</title>")[0]):
                block = (
                    "<aside class='house-link' aria-labelledby='house-link-label'>"
                    "<p class='house-label' id='house-link-label'>Από την ίδια ομάδα</p>"
                    "<p>Διαλέγετε εργαλείο AI; Το toolbout συγκρίνει εργαλεία ένα προς ένα, "
                    "με πηγές και ημερομηνία σε κάθε σύγκριση.</p>"
                    "<a href='https://toolbout.com/?utm_source=argus&amp;utm_medium=referral"
                    f"&amp;utm_campaign={campaign}' target='_blank' rel='noopener'>"
                    "Δείτε τις συγκρίσεις (στα αγγλικά)</a></aside>"
                )
                self.assertEqual(content.count(block), 1)
                self.assertEqual(content.count("class='house-link'"), 1)
                self.assertEqual(len(re.findall(r"utm_campaign=(?:home|daily|weekly)", content)), 1)
                self.assertLess(content.rindex("<article"), content.index(block))
                self.assertLess(content.rindex("</article>"), content.index(block))
                self.assertLess(content.index(block), content.index("<footer"))
                story_list = content.split("id='story-list'")[1].split("id='no-stories'")[0]
                self.assertNotIn("toolbout", story_list)

    def test_house_link_follows_the_weekly_tease_on_the_home_page(self):
        content = render.render_index([self.daily], self.issue, 1)
        self.assertLess(content.index("class='editorial weekly-tease'"), content.index("class='house-link'"))

    def test_house_link_stays_off_index_and_process_pages(self):
        pages = [
            render.render_daily_index([self.daily]),
            render.render_archive([self.issue], [self.daily]),
            render.render_about(),
        ]
        for content in pages:
            with self.subTest(page=content.split("<title>")[1].split("</title>")[0]):
                self.assertNotIn("house-link", content)
                self.assertIsNone(re.search(r"utm_campaign=(?:home|daily|weekly)", content))

    def test_feeds_do_not_mention_the_house_link(self):
        for feed in [render.render_rss(self.issue),
                     render.render_rss_daily(self.daily),
                     render.render_jsonfeed(self.issue)]:
            self.assertNotIn("toolbout", feed.lower())

    def test_weekly_and_daily_story_routes(self):
        pages = [
            render.render_index([], self.issue, 1),
            render.render_index([self.daily], self.issue, 1),
            render.render_issue_html(self.issue, 1),
            render.render_daily_page(self.daily),
        ]
        for content in pages:
            with self.subTest(page=content.split("<title>")[1].split("</title>")[0]):
                self.check_page(content)
                structure = PageStructure()
                structure.feed(content)
                self.assertIn("stories", structure.ids)
                self.assertIn("story-1", structure.ids)
                self.assertIn("#stories", structure.links)
                self.assertIn("#story-1", structure.links)
                self.assertIn("https://example.com/?a=1&amp;b=2", content)
                self.assertIn("Νέα &amp; έρευνα", content)

    def story_issue(self):
        long_text = "λέξη " * render.INDEX_MIN_WORDS
        items = [dict(self.item, id=f"{n:016x}", url=f"https://www.example.com/{n}?a=1&b=2", title=f"Story {n}",
                      greek_title=f"Θέμα <{n}>", greek_summary=long_text if n == 1 else "Σύντομο") for n in range(1, 4)]
        items[2]["topics"] = ["άλλο"]
        return dict(self.issue, items=items, published_at="2026-09-07T06:00:00Z")

    def test_story_page_names_its_source_and_its_issue(self):
        issue = self.story_issue()
        content = render.render_story(issue["items"][0], 1, issue, [issue])
        self.check_page(content)
        page = PageStructure()
        page.feed(content)
        self.assertEqual(page.headings, 1)
        self.assertIn("https://www.example.com/1?a=1&b=2", page.links)
        self.assertIn("/issues/2026-W36.html#story-1", page.links)
        self.assertIn("/about.html", page.links)
        self.assertNotIn("/stories/0000000000000001.html", page.links, "a story must not suggest itself")
        self.assertLess(page.links.index("/stories/0000000000000002.html"), page.links.index("/stories/0000000000000003.html"),
                        "the story with a shared topic comes first")
        self.assertNotIn("<1>", content)
        data = json.loads(re.search(r"application/ld\+json'>(.*?)</script>", content).group(1))
        self.assertEqual((data["isBasedOn"], data["datePublished"]), ("https://www.example.com/1?a=1&b=2", "2026-09-07T06:00:00Z"))

    def test_short_stories_stay_out_of_search(self):
        issue = self.story_issue()
        robots = []
        for n, it in enumerate(issue["items"], 1):
            page = PageStructure()
            page.feed(render.render_story(it, n, issue, [issue]))
            robots.append(page.meta["robots"])
        self.assertEqual(robots, ["index,follow", "noindex,follow", "noindex,follow"])
        sitemap = render.render_sitemap([issue], [])
        self.assertIn("/stories/0000000000000001.html", sitemap)
        self.assertNotIn("/stories/0000000000000002.html", sitemap)

    def test_a_summary_guessed_from_a_title_is_not_shown(self):
        issue = self.story_issue()
        issue["items"][0].update(source="hackernews", greek_summary="ΜΑΝΤΕΨΙΑ " * 80)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "2026-W36.json"
            path.write_text(json.dumps(issue), encoding="utf-8")
            before = path.read_bytes()
            loaded = render.load_edition(path)
            self.assertEqual(path.read_bytes(), before)
        page = render.render_issue_html(loaded, 1)
        self.assertNotIn("ΜΑΝΤΕΨΙΑ", page + render.render_rss(loaded))
        self.assertIn("<h2><a href='https://www.example.com/1?a=1&amp;b=2'>Θέμα &lt;1&gt;</a></h2>", page)
        self.assertIn("Σύντομο", page)
        self.assertNotIn("/stories/0000000000000001.html", page + render.render_sitemap([loaded], []))

    def test_a_story_id_that_is_not_a_hash_gets_no_page(self):
        for bad in (None, "", "../../index", "0" * 15, "0" * 16 + "\n"):
            self.assertIsNone(render.story_path({"id": bad, "greek_summary": "Π"}), bad)
        content = render.render_issue_html(self.issue, 1)
        self.assertNotIn("/stories/", content)

    def test_only_the_weekly_edition_links_to_story_pages(self):
        issue = self.story_issue()
        self.assertIn("<h2><a href='/stories/0000000000000001.html'>", render.render_issue_html(issue, 1))
        self.assertNotIn("/stories/", render.render_daily_page(dict(self.daily, items=issue["items"])))

    def english_site(self, change=lambda issue: None):
        """Render a site with one Greek issue and one that is also in English; returns {path: text}."""
        old, new = self.story_issue(), self.story_issue()
        old.update(number=2, week="2026-W35")
        for it in old["items"]:
            it["id"] = "a" + it["id"][1:]
        new["editorial_en"] = "The English introduction."
        for it in new["items"]:
            it.update(en_title="Story <in> English", en_summary="An English summary. " * 25, topics=["models"], source="openai")
        change(new)
        with tempfile.TemporaryDirectory() as folder:
            data, site = Path(folder) / "issues", Path(folder) / "site"
            data.mkdir()
            for issue in (old, new):
                (data / f"{issue['week']}.json").write_text(json.dumps(issue), encoding="utf-8")
            with mock.patch.multiple(render, ISSUES=data, DAILY=data / "none", SITE=site), mock.patch("sys.stderr"):
                render.main()
            self.addCleanup(render.BILINGUAL.clear)
            return {"/" + p.relative_to(site).as_posix(): p.read_text(encoding="utf-8")
                    for p in site.rglob("*") if p.suffix in (".html", ".xml", ".json")}

    def test_english_pages_hold_no_greek_and_link_to_their_greek_page(self):
        site = self.english_site()
        english = {path: text for path, text in site.items() if path.startswith("/en/")}
        self.assertEqual(sorted(p for p in english if "/stories/" not in p),
                         ["/en/about.html", "/en/archive.html", "/en/feed.json", "/en/feed.xml", "/en/index.html",
                          "/en/issues/2026-W36.html"])
        for path, text in english.items():
            with self.subTest(path):
                rest = text.replace("aria-label='Ελληνικά'>ΕΛ<", "")
                self.assertEqual(re.findall(r"[Ά-ώ]+", rest), [])
                if path.endswith(".html"):
                    self.assertIn("<html lang='en'>", text)
                    greek = path[3:].replace("/index.html", "/")
                    self.assertIn(f"hreflang='el' href='{render.BASE}{greek}'", text)
                    self.assertIn(f"hreflang='en' href='{render.BASE}/en{greek}'", site[greek if greek != "/" else "/index.html"])
        self.assertFalse(render.PREFIX, "the renderer must be back on Greek")

    def test_every_internal_link_of_both_languages_exists(self):
        site = self.english_site()
        assets = {p.name for p in (Path(render.__file__).parent.parent / "assets").iterdir()} | {"style.css", "m.js"}
        for path, text in site.items():
            for link in re.findall(r"(?:href|src)='(/[^'#?]*)", text) if path.endswith(".html") else []:
                target = link + "index.html" if link.endswith("/") else link
                self.assertTrue(target in site or link.lstrip("/") in assets, f"{path} -> {link}")

    def test_an_issue_without_english_stays_greek_only(self):
        site = self.english_site()
        self.assertNotIn("/en/issues/2026-W35.html", site)
        self.assertNotIn("rel='alternate' hreflang", site["/issues/2026-W35.html"])
        self.assertIn("class='language' href='/en/'", site["/issues/2026-W35.html"])
        self.assertNotIn("/en/issues/2026-W35.html", site["/sitemap.xml"])
        self.assertIn("/en/issues/2026-W36.html", site["/sitemap.xml"])
        no_english = self.english_site(lambda issue: issue.pop("editorial_en"))
        self.assertFalse([path for path in no_english if path.startswith("/en/")])
        self.assertFalse([path for path, text in no_english.items() if "class='language'" in text or "/en/" in text])

    def test_week_span(self):
        def span(start, end):
            return render.week_span({"week": "W", "date_from": start, "date_to": end})
        self.assertEqual(span("2026-12-14T09:00:00Z", "2026-12-21T09:00:00Z"), "14–21 Δεκ 2026")
        self.assertEqual(span("2026-11-30T09:00:00Z", "2026-12-07T09:00:00Z"), "30 Νοέ–7 Δεκ 2026")
        self.assertEqual(span("2026-12-28T09:00:00Z", "2027-01-04T09:00:00Z"), "28 Δεκ 2026–4 Ιαν 2027")
        self.assertEqual(span(None, "bad"), "W")

    def test_index_routes(self):
        for content in [render.render_daily_index([self.daily]),
                        render.render_archive([self.issue], [self.daily])]:
            with self.subTest(page=content.split("<title>")[1].split("</title>")[0]):
                self.check_page(content)
                self.assertIn("1 θέματα", content)

    def test_description_attribute_and_structured_data_are_safe(self):
        content = render._head('Title', "O'Reilly <AI> & news")
        parsed = PageStructure()
        parsed.feed(content)
        self.assertEqual(parsed.meta['description'], "O'Reilly <AI> & news")
        data = json.loads(re.search(r"application/ld\+json'>(.*?)</script>", content).group(1))
        self.assertEqual(data['name'], 'Argus')

    def test_reader_controls_leave_the_story_in_static_html(self):
        content = render.render_issue_html(self.issue, 1)
        parsed = PageStructure()
        parsed.feed(content)
        self.assertEqual(parsed.headings, 1)
        self.assertIn('story-search', parsed.ids)
        self.assertIn('story-topic', parsed.ids)
        self.assertIn('Ελληνική περίληψη', content)
        self.assertIn('/about.html', parsed.links)

    def test_sitemap_uses_publication_date_and_daily_title_is_historical(self):
        self.issue['published_at'] = '2026-09-07T06:00:00Z'
        sitemap = render.render_sitemap([self.issue], [])
        self.assertIn('<lastmod>2026-09-07</lastmod>', sitemap)
        self.assertNotIn('<lastmod>2026-09-06</lastmod>', sitemap)
        self.assertEqual(render._lastmod('invalid-date'), '')
        self.assertNotIn('Σημερινή', render.daily_title(self.daily))

    def test_every_page_loads_pull_to_refresh_before_the_reader_script(self):
        pages = [
            render.render_index([self.daily], self.issue, 1),
            render.render_issue_html(self.issue, 1),
            render.render_daily_page(self.daily),
            render.render_daily_index([self.daily]),
            render.render_archive([self.issue], [self.daily]),
            render.render_about(),
            (render._REPO / "assets" / "404.html").read_text(encoding="utf-8"),
        ]
        for content in pages:
            with self.subTest(page=content.split("<title>")[1].split("</title>")[0]):
                self.assertEqual(len(re.findall(r"<link rel='stylesheet' href='/pull-logo-refresh\.css(?:\?v=[0-9a-f]{12})?'>", content)), 1)
                module = re.search(r"<script src='/pull-logo-refresh\.global\.js(?:\?v=[0-9a-f]{12})?' defer></script>", content)
                self.assertIsNotNone(module)
                self.assertLess(module.start(), content.index("<script src='/reader.js"))
                self.assertIn("<header data-plr-refreshing='Ανανέωση σελίδας'>", content)
                self.assertEqual(content.count("data-plr-logo"), 1)
                self.assertIn("<div class='identity' data-plr-logo>", content)

    def test_feeds_do_not_carry_pull_to_refresh(self):
        for feed in [render.render_rss(self.issue),
                     render.render_rss_daily(self.daily),
                     render.render_jsonfeed(self.issue)]:
            self.assertNotIn("plr", feed)

    def test_render_ships_the_pull_to_refresh_files_the_pages_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "issues").mkdir()
            (tmp / "issues" / "2026-W36.json").write_text(json.dumps(self.issue), encoding="utf-8")
            with mock.patch.multiple(render, SITE=tmp / "site", ISSUES=tmp / "issues", DAILY=tmp / "daily"):
                render.main()
            page = (tmp / "site" / "index.html").read_text(encoding="utf-8")
            for name in render.PULL_REFRESH_ASSETS:
                with self.subTest(asset=name):
                    self.assertIn(f"/{name}?v=", page)
                    self.assertEqual((tmp / "site" / name).read_bytes(), (render._REPO / "assets" / name).read_bytes())


if __name__ == "__main__":
    unittest.main()
