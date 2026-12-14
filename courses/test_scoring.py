from decimal import Decimal

from django.test import SimpleTestCase

from .scoring import PASS_THRESHOLD, is_passed, score_percent


class ScoringRulesTests(SimpleTestCase):
    def test_percentage_is_rounded_half_up_to_two_places(self):
        self.assertEqual(score_percent(1, 3), Decimal("33.33"))
        self.assertEqual(score_percent(2, 3), Decimal("66.67"))
        self.assertEqual(score_percent(3, 3), Decimal("100.00"))
        self.assertEqual(score_percent(0, 4), Decimal("0.00"))

    def test_pass_threshold_is_sixty_percent_inclusive(self):
        self.assertEqual(PASS_THRESHOLD, Decimal("60"))
        self.assertTrue(is_passed(Decimal("60.00")))
        self.assertFalse(is_passed(Decimal("59.99")))
        self.assertTrue(is_passed(Decimal("100.00")))
        self.assertFalse(is_passed(Decimal("0.00")))
