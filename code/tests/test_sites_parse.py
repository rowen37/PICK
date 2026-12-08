"""Tests for the Vinted Go page parsing and OSM name/address matching."""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from pick.sites import _address_key, _flight_array, _flight_text, _point_detail, _same_name, read_shop_hours, shop_schedule


def manual_row(**overrides):
    """A shop_hours.csv row as build_sites sees it: blanks are closed days."""
    row = {f"{day}_{part}": "" for day in
           ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday") for part in ("open", "close")}
    row.update({"osm_key": "node/1", "name": "", "address": "", "hours_source": "official",
                "verified": "true", "source_url": "https://example.com", "notes": ""})
    row.update(overrides)
    return row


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


class ShopScheduleTests(unittest.TestCase):
    """The manual table fills exactly the hours OSM cannot provide; it never overrides OSM."""

    def test_parseable_osm_hours_win(self):
        schedule, from_manual = shop_schedule("Mo-Fr 09:00-17:00", manual_row())
        self.assertEqual({day: [(540, 1020)] for day in range(5)}, schedule)
        self.assertFalse(from_manual)

    def test_missing_osm_hours_take_the_manual_table(self):
        schedule, from_manual = shop_schedule("", manual_row(monday_open="08:00", monday_close="20:00",
                                                             saturday_open="09:00", saturday_close="18:00"))
        self.assertEqual([(480, 1200)], schedule[0])
        self.assertEqual([(540, 1080)], schedule[5])
        self.assertNotIn(6, schedule)  # blank day: closed, not unknown
        self.assertTrue(from_manual)

    def test_unparsed_osm_rule_takes_the_manual_table(self):
        schedule, from_manual = shop_schedule("Mo-Su 00:00-00:00", manual_row(
            **{f"{day}_{part}": value for day in
               ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
               for part, value in (("open", "00:00"), ("close", "24:00"))}))
        self.assertEqual([(0, 1440)], schedule[3])  # a 24/7 shop entered as 00:00-24:00
        self.assertTrue(from_manual)

    def test_osm_closed_stays_closed(self):
        schedule, from_manual = shop_schedule("closed", manual_row(monday_open="08:00", monday_close="20:00"))
        self.assertEqual({}, schedule)
        self.assertFalse(from_manual)

    def test_blank_manual_row_leaves_hours_unknown(self):
        schedule, from_manual = shop_schedule("", manual_row())
        self.assertIsNone(schedule)
        self.assertFalse(from_manual)

    def test_no_manual_row(self):
        self.assertEqual({day: [(540, 1020)] for day in range(5)}, shop_schedule("Mo-Fr 09:00-17:00", None)[0])
        self.assertIsNone(shop_schedule("", None)[0])


class ReadShopHoursTests(unittest.TestCase):
    def test_missing_file_is_an_empty_table(self):
        self.assertEqual({}, read_shop_hours({"paths": {"sites": Path("/nonexistent")}}))

    def test_rows_are_keyed_by_osm_element(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "shop_hours.csv"
            pd.DataFrame([manual_row(osm_key="node/7", name="CVS"),
                          manual_row(osm_key="way/9", name="Aldi", verified="false")]).to_csv(path, index=False)
            manual = read_shop_hours({"paths": {"sites": Path(folder)}})
        self.assertEqual({"node/7", "way/9"}, set(manual))
        self.assertEqual("CVS", manual["node/7"]["name"])
        self.assertEqual("false", manual["way/9"]["verified"])


if __name__ == "__main__":
    unittest.main()
