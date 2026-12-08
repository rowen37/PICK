"""Tests for opening-hours parsing and time-window tests (plain unittest; no pytest needed)."""
import unittest

from pick.hours import DAYS, from_business_hours, from_day_columns, from_json, is_open, parse_opening_hours, to_json


class ParseOpeningHours(unittest.TestCase):
    def test_weekday_range(self):
        schedule = parse_opening_hours("Mo-Fr 09:00-17:00")
        self.assertEqual({day: [(540, 1020)] for day in range(5)}, schedule)

    def test_closed_day_rule(self):
        schedule = parse_opening_hours("Mo-Sa 10:00-20:00; Su off")
        self.assertEqual([(600, 1200)], schedule[5])
        self.assertEqual([], schedule[6])  # explicitly closed, not merely absent

    def test_multiple_spans(self):
        schedule = parse_opening_hours("Mo-Fr 09:00-12:00,13:00-18:00")
        self.assertEqual([(540, 720), (780, 1080)], schedule[0])

    def test_comma_separated_days(self):
        schedule = parse_opening_hours("Mo,We 09:00-12:00")
        self.assertEqual([(540, 720)], schedule[0])
        self.assertEqual([(540, 720)], schedule[2])
        self.assertNotIn(1, schedule)

    def test_24_7(self):
        self.assertEqual({day: [(0, 1440)] for day in range(7)}, parse_opening_hours("24/7"))

    def test_closed_value(self):
        self.assertEqual({}, parse_opening_hours("closed"))
        self.assertIsNone(parse_opening_hours(None))
        self.assertIsNone(parse_opening_hours(""))

    def test_public_holiday_rule_is_ignored(self):
        schedule = parse_opening_hours("Mo-Fr 09:00-17:00; PH off")
        self.assertEqual({day: [(540, 1020)] for day in range(5)}, schedule)

    def test_unsupported_rules_return_none(self):
        for value in ("Apr 01-Sep 30 Mo-Fr 08:00-18:00", "Mo-Fr sunrise-sunset", "Mo-Su 22:00-06:00", "Mo[-1] 09:00-12:00"):
            self.assertIsNone(parse_opening_hours(value), value)


class ScheduleSources(unittest.TestCase):
    def test_from_business_hours(self):
        rows = [{"day": "monday", "open": "07:00", "close": "21:00"}, {"day": "sunday", "open": "09:00", "close": "13:00"}]
        self.assertEqual({0: [(420, 1260)], 6: [(540, 780)]}, from_business_hours(rows))
        self.assertEqual({}, from_business_hours([]))

    def test_from_day_columns(self):
        row = {f"{day}_open": f"08:00" for day in DAYS}
        row.update({f"{day}_close": "18:00" for day in DAYS})
        row["tuesday_open"] = ""  # blank means closed that day
        schedule = from_day_columns(row)
        self.assertEqual([(480, 1080)], schedule[0])
        self.assertNotIn(1, schedule)

    def test_is_open(self):
        schedule = {2: [(720, 1080)]}
        self.assertTrue(is_open(schedule, 2, 900))
        self.assertFalse(is_open(schedule, 2, 700))
        self.assertFalse(is_open(schedule, 4, 900))
        self.assertIsNone(is_open(None, 2, 900))

    def test_json_round_trip(self):
        schedule = {0: [(420, 1260)], 6: []}
        self.assertEqual(schedule, from_json(to_json(schedule)))
        self.assertIsNone(from_json(""))
        self.assertIsNone(from_json(to_json(None)))


if __name__ == "__main__":
    unittest.main()
