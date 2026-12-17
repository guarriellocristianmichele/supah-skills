import unittest
from unittest import mock

from shop import discount
from shop.checkout import checkout


class ApplyDiscountTest(unittest.TestCase):
    def test_apply_discount(self):
        with mock.patch.object(discount, "apply_discount", return_value=4500):
            self.assertEqual(checkout(5000, "TEN"), 4500)
