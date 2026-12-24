"""Tests for the Subtitle QA Checker. Run: python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from subtitle_qa import DEFAULTS, check_cues, parse_srt  # noqa: E402


def rules_found(srt: str) -> set[str]:
    return {issue.rule for issue in check_cues(parse_srt(srt), DEFAULTS)}


class TestSubtitleQA(unittest.TestCase):
    def test_clean_file_passes(self):
        srt = "1\n00:00:01,000 --> 00:00:03,500\nWe leave at dawn.\n"
        self.assertEqual(rules_found(srt), set())

    def test_reading_speed(self):
        srt = ("1\n00:00:01,000 --> 00:00:02,000\n"
               "This is far too much text to read in a single second.\n")
        self.assertIn("reading-speed", rules_found(srt))

    def test_line_length_and_count(self):
        srt = ("1\n00:00:01,000 --> 00:00:06,000\n"
               "This line is deliberately longer than forty-two characters.\n"
               "Second line\nThird line\n")
        found = rules_found(srt)
        self.assertIn("line-length", found)
        self.assertIn("line-count", found)

    def test_overlap(self):
        srt = ("1\n00:00:01,000 --> 00:00:04,000\nFirst.\n\n"
               "2\n00:00:03,500 --> 00:00:06,000\nSecond.\n")
        self.assertIn("overlap", rules_found(srt))

    def test_duration_warnings(self):
        srt = ("1\n00:00:01,000 --> 00:00:01,500\nBlink.\n\n"
               "2\n00:00:03,000 --> 00:00:12,000\nThis stays far too long.\n")
        found = rules_found(srt)
        self.assertIn("min-duration", found)
        self.assertIn("max-duration", found)

    def test_formatting_tags_do_not_count(self):
        # <i> tags are invisible to the viewer, so they must not inflate CPS.
        srt = "1\n00:00:01,000 --> 00:00:03,000\n<i>We leave at dawn.</i>\n"
        self.assertEqual(rules_found(srt), set())

    def test_malformed_timing_raises(self):
        with self.assertRaises(ValueError):
            parse_srt("1\nnot a timing line\nHello.\n")


if __name__ == "__main__":
    unittest.main()
