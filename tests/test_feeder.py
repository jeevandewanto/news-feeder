import unittest
from feeder.collect import feed_urls, parse, select
from feeder.due import due
from feeder.summarize import DigestLine, ItemNote, Notes, apply_notes, fallback

NOW = 1_800_000_000


def item(n, source, age_h=1):
    return {"id": f"{source}{n}", "title": "t", "text": "x" * 300, "time": NOW - age_h * 3600 - n,
            "source": source, "section": "news"}


CFG = {"max_items": 60, "default_cap": 2, "sections": [{"id": "news", "max": 3}],
       "sources": [{"name": "A", "section": "news"}, {"name": "B", "section": "news"}]}


class Tests(unittest.TestCase):
    def test_caps_turns_seen_and_age(self):
        found = {"A": [item(n, "A") for n in range(9)], "B": [item(0, "B"), item(1, "B", 99)]}
        got = [i["id"] for i in select(CFG, found, {"A0": 1}, NOW)]
        self.assertEqual(got, ["A1", "B0", "A2"])

    def test_shorts_are_left_out(self):
        self.assertIn("playlist_id=UULFabc", feed_urls({"youtube": "UCabc"})[0])

    def test_youtube_api_reply(self):
        raw = '''{"items":[
          {"snippet":{"title":"A","description":"d"},"contentDetails":{"videoId":"abcdefghijk","videoPublishedAt":"2027-01-01T00:00:00Z"}},
          {"snippet":{"title":"Private video"},"contentDetails":{"videoId":"bbbbbbbbbbb"}}]}'''
        got = parse(raw, {"name": "A", "section": "news"}, api=True)
        self.assertEqual([(i["video"], i["time"]) for i in got], [("abcdefghijk", 1798761600)])

    def test_video_description_is_hidden_without_ai(self):
        v = {**item(0, "A"), "video": "abcdefghijk"}
        fallback([v])
        self.assertEqual((v["summary"], v["topic"]), ("", "A"))

    def test_late_runs_build_only_when_today_is_missing(self):
        midnight = 1798815600  # 2 January 2027, 00:00 in Japan
        h = 3600
        self.assertTrue(due(midnight - 10 * h, midnight + 10 * h))     # late, nothing yet today
        self.assertFalse(due(midnight + 2 * h, midnight + 10 * h))     # late, already built
        self.assertTrue(due(midnight + 2 * h, midnight + 5 * h))       # early, refresh

    def test_unsafe_links_are_dropped(self):
        rss = b'<rss version="2.0"><channel><item><title>a</title><link>javascript:x</link></item></channel></rss>'
        self.assertEqual(parse(rss, {"name": "A", "section": "news"}), [])

    def test_ai_cannot_drop_or_invent_items(self):
        items = [item(0, "A"), item(1, "A")]
        fallback(items)
        digest = apply_notes(items, Notes(
            items=[ItemNote(id="A0", summary="s", topic="T"), ItemNote(id="zz", summary="s", topic="T")],
            digest=[DigestLine(text="ok", item_ids=["A0", "zz"]), DigestLine(text="bad", item_ids=["zz"])]))
        self.assertEqual([i["topic"] for i in items], ["T", "A"])
        self.assertEqual(digest, [{"text": "ok", "items": ["A0"]}])


if __name__ == "__main__":
    unittest.main()
