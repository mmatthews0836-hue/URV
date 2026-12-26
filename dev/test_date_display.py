import unittest
from datetime import date

from date_display import format_display_date, format_known_date, format_month_day, parse_date_input


class DateDisplayTests(unittest.TestCase):
    def test_all_months_and_year_day_padding(self):
        months = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                  "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
        for month, abbreviation in enumerate(months, 1):
            with self.subTest(month=month):
                self.assertEqual(format_display_date(date(2026, month, 3)),
                                 "2026 {} 03".format(abbreviation))
        self.assertEqual(format_display_date(date(1, 1, 1)), "0001 JAN 01")
        self.assertEqual(format_display_date(date(2024, 12, 31)), "2024 DEC 31")
        self.assertEqual(format_display_date(date(2024, 2, 29)), "2024 FEB 29")

    def test_input_and_unrecognized_source_values(self):
        for value in ("2026 JAN 03", "2026 jan 03", "2026-01-03", "January 3, 2026"):
            with self.subTest(value=value):
                self.assertEqual(parse_date_input(value), date(2026, 1, 3))
                self.assertEqual(format_known_date(value), "2026 JAN 03")
        for value in ("2026 JAN 1", "2026-02-30", "20260302", "2026 XYZ 01", "2026"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_date_input(value)
                self.assertEqual(format_known_date(value), value)

    def test_month_day_format_and_invalid_values(self):
        for value, expected in (("2026-03-15", "MAR 15"), ("2026 APR 01", "APR 01"),
                                ("December 31, 2025", "DEC 31"), ("february 29", "FEB 29"),
                                ("", "")):
            with self.subTest(value=value):
                self.assertEqual(format_month_day(value), expected)
        for value in ("2026", "2026-02-29", "APR 31", "XYZ 03"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                format_month_day(value)


if __name__ == "__main__":
    unittest.main()
