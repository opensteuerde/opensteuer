"""Child process that opens an untrusted table: `python -I -m opensteuer_app.crypto_worker table|prices`.

Reads the file from stdin and writes one JSON object to stdout. It runs apart from the server with limits on
memory and processor time (document_worker.py). Nothing is written to disk.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from opensteuer_app.crypto_readers import decode, read_prices, read_table
from opensteuer_app.document_worker import Refused, _limit_resources


def main() -> None:
    _limit_resources()
    answer: dict[str, Any] = {"code": None}
    try:
        text = decode(sys.stdin.buffer.read())
        if sys.argv[1] == "prices":
            answer["prices"] = read_prices(text)
        else:
            reader, found = read_table(text)
            answer |= {
                "reader": reader.id,
                "events": found.events,
                "rejected": found.rejected,
                "ignored": found.ignored,
                "notes": found.notes,
            }
    except Refused as refusal:
        answer = {"code": str(refusal)}
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
