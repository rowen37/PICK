"""Tests for the Vinted Go page parsing and OSM name/address matching."""
import json
import unittest

from pick.sites import _address_key, _flight_array, _flight_text, _point_detail, _same_name


def chunk(text: str) -> str:
    """One streamed Next.js props chunk, exactly as json.dumps would emit it."""
    return f"self.__next_f.push({json.dumps([1, text])})"


# the translation dictionary uses the same "points" key with a string value; the parser
# must skip it and decode the real array that follows
PAGE = (
    "<html><body><script>" + chunk('a:0:{"mapManagement":{},"content":{"points":"Points"},')
    + "</script><script>" + chunk('"points":[{"id":147126,"name":"Old Nelson"}],"pointsError":null')
    + "</script></body></html>"
)


class FlightParsingTests(unittest.TestCase):
    def test_flight_text_concatenates_chunks(self):
        text = _flight_text(PAGE)
        self.assertIn('"points":[{"id":147126', text)
        self.assertIn("mapManagement", text)

    def test_flight_array_skips_translation_strings(self):
        found = _flight_array(_flight_text(PAGE), "points")
        self.assertEqual([{"id": 147126, "name": "Old Nelson"}], found)

    def test_flight_array_returns_none_when_absent(self):
        self.assertIsNone(_flight_array("nothing here", "points"))

    def test_point_detail_finds_the_object(self):
        point = {"id": 147126, "name": "Old Nelson", "address": "3600 Market Street",
                 "business_hours": [{"day": "monday", "open": "07:00", "close": "21:00"}],
                 "closure_periods": [], "operational_status": {"status": "Normal", "theme": None, "until": None}}
        # the locator streams compact JSON, exactly as it appears on the wire
        text = '{"props":{"point":' + json.dumps(point, separators=(",", ":")) + "}}"
        detail = _point_detail(text, 147126)
        self.assertEqual([{"day": "monday", "open": "07:00", "close": "21:00"}], detail["business_hours"])
        self.assertEqual("Normal", detail["operational_status"]["status"])

    def test_point_detail_returns_empty_for_a_missing_point(self):
        self.assertEqual({}, _point_detail('{"other": 1}', 999))


class MatchingTests(unittest.TestCase):
    def test_address_key_reads_number_and_street(self):
        self.assertEqual(("3906", "chestnut"), _address_key("3906B Chestnut Street"))
        self.assertEqual(("3000", "chestnut"), _address_key("3000 Chestnut Street"))

    def test_address_key_on_unnumbered_text(self):
        self.assertEqual(("", ""), _address_key("Chestnut Street"))

    def test_same_name_on_real_tokens(self):
        self.assertTrue(_same_name("Old Nelson Food Company", "Old Nelson"))
        self.assertTrue(_same_name("Ekz Wireless", "EKZ WIRELESS LLC"))

    def test_same_name_ignores_stopwords(self):
        self.assertFalse(_same_name("The Shop", "The Store"))
        self.assertTrue(_same_name("Alrayyan Food Market", "Alrayyan Market"))


if __name__ == "__main__":
    unittest.main()
