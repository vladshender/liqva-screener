"""Read-only operator CLI; registry paths never come from a browser request."""

import argparse
import json
from pathlib import Path

from liqva.ingest import catalogue


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            [
                {
                    "source_file_id": source.source_file_id,
                    "sha256": source.sha256,
                    "market": source.identity.market.value,
                    "feed": source.identity.feed.value,
                    "profile": source.identity.profile.value,
                    "schema_id": source.schema_id,
                    "date": source.day,
                    "size_bytes": str(source.size),
                }
                for source in catalogue(args.root)
            ],
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
