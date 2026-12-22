import unittest
from unittest import mock

import collect

FEED = """<rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
<item><title>A</title><link>https://example.com/a</link><description>One line.</description>
<content:encoded><![CDATA[<p>The first paragraph.</p><p>The second &amp; last paragraph.</p>]]></content:encoded></item>
<item><title>B</title><link>https://example.com/b</link><description>Only a description.</description></item>
</channel></rss>"""


class FeedTextTests(unittest.TestCase):
    def test_the_longer_text_of_a_feed_item_is_kept(self):
        with mock.patch.object(collect, "fetch", return_value=FEED):
            items = collect.fetch_arstechnica(10)
        self.assertEqual([it["text"] for it in items],
                         ["The first paragraph. The second & last paragraph.", "Only a description."])


if __name__ == "__main__":
    unittest.main()
