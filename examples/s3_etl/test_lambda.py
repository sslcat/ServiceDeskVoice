import io
import unittest

import boto3
from botocore.response import StreamingBody
from botocore.stub import Stubber

from lambda_function import normalize, process_event


class MeterImport(unittest.TestCase):
    def test_event_decodes_s3_key_and_normalizes_csv(self):
        # Stubbed client with non-secret placeholders. The test makes no cloud calls.
        client = boto3.client("s3", region_name="us-east-1",
                              aws_access_key_id="local", aws_secret_access_key="local")
        source = {"Records": [{"s3": {"bucket": {"name": "synthetic"},
                                      "object": {"key": "meters%2Fday+1.csv"}}}]}
        data = b"meter,date,kwh\n DEMO-1 ,2026-12-09,12.50\n"
        with Stubber(client) as stub:
            stub.add_response("get_object", {"Body": StreamingBody(io.BytesIO(data), len(data))},
                              {"Bucket": "synthetic", "Key": "meters/day 1.csv"})
            result = process_event(source, client)
            stub.assert_no_pending_responses()
        self.assertEqual(result, {"records": [{"meter": "DEMO-1", "date": "2026-12-09",
                                               "kwh": "12.50"}], "count": 1})

    def test_duplicate_rows_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            normalize(b"meter,date,kwh\nX,2026-12-09,10\nX,2026-12-09,11\n")

    def test_negative_or_non_finite_energy_is_rejected(self):
        for value in ("-1", "NaN", "Infinity"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize(f"meter,date,kwh\nX,2026-12-09,{value}\n".encode())
