"""Read and normalize a small synthetic utility meter CSV from an S3 event."""
import csv
import io
import os
from datetime import date
from decimal import Decimal
from urllib.parse import unquote_plus

import boto3


def normalize(payload):
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8")))
    if reader.fieldnames != ["meter", "date", "kwh"]:
        raise ValueError("Expected meter,date,kwh header")
    output = set()
    records = []
    for line in reader:
        meter = line["meter"].strip()
        day = date.fromisoformat(line["date"])
        energy = Decimal(line["kwh"])
        if not meter or not energy.is_finite() or energy < 0:
            raise ValueError("Invalid meter or energy value")
        identity = (meter, day)
        if identity in output:
            raise ValueError("Duplicate meter reading")
        output.add(identity)
        records.append({"meter": meter, "date": day.isoformat(), "kwh": str(energy)})
    return records


def process_event(event, s3):
    results = []
    for notification in event["Records"]:
        source = notification["s3"]
        bucket = source["bucket"]["name"]
        key = unquote_plus(source["object"]["key"])
        body = s3.get_object(Bucket=bucket, Key=key)["Body"]
        with body:
            data = body.read(1_000_001)
        if len(data) > 1_000_000:
            raise ValueError("Demo limit is 1 MB")
        results.extend(normalize(data))
    return {"records": results, "count": len(results)}


def handler(event, context):
    return process_event(event, boto3.client("s3", region_name=os.getenv("AWS_REGION", "us-east-1")))
