import unittest
from html.parser import HTMLParser

import render


class PageStructure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a":
            self.links.append(attrs.get("href"))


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


if __name__ == "__main__":
    unittest.main()