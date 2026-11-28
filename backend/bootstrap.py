"""Local development bootstrap for a private S3-compatible bucket and database migrations."""

import time

from botocore.exceptions import BotoCoreError, ClientError

from src.database import migrate
from src.object_storage import bucket, s3_client


def initialize_storage() -> None:
    name = bucket()
    if not name:
        return
    client = s3_client()
    for attempt in range(30):
        try:
            try:
                client.head_bucket(Bucket=name)
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "404":
                    raise
                client.create_bucket(Bucket=name)
            client.put_bucket_lifecycle_configuration(
                Bucket=name,
                LifecycleConfiguration={
                    "Rules": [
                        {
                            "ID": "expire-old-exports",
                            "Status": "Enabled",
                            "Filter": {"Prefix": "exports/"},
                            "Expiration": {"Days": 30},
                        },
                    ]
                },
            )
            return
        except (BotoCoreError, ClientError):
            if attempt == 29:
                raise
            time.sleep(2)


if __name__ == "__main__":
    print("Applied migrations:", ", ".join(migrate()) or "none")
    initialize_storage()
