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
                self.assertIn("<img class='mark' src='/argus-mark.svg' alt='' aria-hidden='true' data-plr-logo>", content)
                self.assertIn("<a class='logo' href='/' data-plr-logo>ARGUS</a>", content)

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
