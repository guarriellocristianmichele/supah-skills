import unittest

from common import common


class Common(unittest.TestCase):
    def test_keeps_order_of_the_first_list(self):
        self.assertEqual(common([5, 1, 3, 2], [2, 3, 9]), [3, 2])
