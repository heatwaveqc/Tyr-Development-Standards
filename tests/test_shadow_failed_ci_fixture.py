"""Temporary #48 negative acceptance fixture. DO NOT MERGE."""
import unittest

class ShadowFailedCIFixture(unittest.TestCase):
    def test_intentional_failure_do_not_merge(self):
        self.assertTrue(False, "TYR_SHADOW_EXPECTED_FAILURE: intentional negative acceptance fixture #48")
