# /// script
# requires-python = ">=3.11"
# dependencies = ["ag2==1.3.2", "webrouter==0.17.0"]
# ///
"""Offline checks for the release-note excerpt; run with uv."""

import unittest

from release_notes import release_note_excerpt


class ExcerptTests(unittest.TestCase):
    def test_skips_navigation_before_the_release_introduction(self) -> None:
        prose = "Python 3.13 is a stable release of the Python programming language."
        content = "* [Summary](#summary)\n\n## Summary - Release Highlights\n\n" + prose
        self.assertEqual(release_note_excerpt(content, "3.13"), prose)

    def test_keeps_the_start_when_the_introduction_is_absent(self) -> None:
        content = "Release highlights without the usual introduction."
        self.assertEqual(release_note_excerpt(content, "3.13"), content)

    def test_limits_the_excerpt(self) -> None:
        body = "Python 3.14 is the latest stable release. " + "x" * 4000
        self.assertEqual(release_note_excerpt(body, "3.14"), body[:3000])


if __name__ == "__main__":
    unittest.main()
