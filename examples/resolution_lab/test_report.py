import unittest

from demo import percentile, render


class ReportTests(unittest.TestCase):
    def test_nearest_rank_uses_observations(self):
        samples = list(range(20, 0, -1))
        self.assertEqual(percentile(samples, .50), 10)
        self.assertEqual(percentile(samples, .95), 19)
        self.assertEqual(percentile([2.2], .95), 2.2)
        self.assertEqual(samples[0], 20)

    def test_no_invalid_percentiles(self):
        for data, rank in [([], .5), ([1], 0), ([1], 1.5)]:
            with self.assertRaises(ValueError):
                percentile(data, rank)

    def test_values_cannot_terminate_data_block(self):
        result = render({"value": "</script><p>Demo</p>"})
        self.assertNotIn("<p>Demo</p>", result)
        self.assertIn(r"\u003c/script>", result)
        self.assertNotIn("__RECORD__", result)
