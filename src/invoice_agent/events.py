import json
import re
from time import monotonic


def safe_id(value):
    return (
        value
        if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9-]{1,80}", value)
        else None
    )


def emit(event, start, status, **fields):
    print(
        json.dumps(
            {
                "event": event,
                "duration_ms": round((monotonic() - start) * 1000),
                "status": status,
                **fields,
            }
        ),
        flush=True,
    )
