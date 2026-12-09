# S3 meter import exercise

This synthetic utility-data exercise uses the AWS S3 event shape and boto3 GetObject interface. The Lambda-compatible handler normalizes meter IDs, dates and decimal readings. It rejects duplicate meter-day rows, negative or non-finite readings, and object payloads beyond 1 MB. The consumer gets a structured result to write or inspect.

Run from this directory with boto3 installed, using python -m unittest -v. Stubber checks exact SDK parameters and returns synthetic CSV. Tests make no cloud calls. AWS deployment, permissions and storage output are outside this example.

For discussion, sketch a production setup with an S3 event, a narrow GetObject policy, an idempotent output keyed by the input object version, failure isolation and structured error logs. Explain which checks belong in the parser and where to put them in a larger pipeline.