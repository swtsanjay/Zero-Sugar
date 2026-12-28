from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


TOOL = {
    "type": "function",
    "function": {
        "name": "get_current_time",
        "description": "Get the current date and time in an IANA time zone. Use UTC if no time zone is requested.",
        "parameters": {
            "type": "object",
            "properties": {"timezone": {"type": "string", "description": "IANA name, e.g. Asia/Kolkata", "default": "UTC"}},
            "additionalProperties": False,
        },
    },
}


def get_current_time(timezone: str = "UTC") -> dict:
    if not isinstance(timezone, str) or not 0 < len(timezone) <= 100:
        raise ValueError("Provide an IANA time zone such as Asia/Kolkata.")
    try:
        zone = ZoneInfo(timezone)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise ValueError("Unknown time zone. Use an IANA name such as Asia/Kolkata.") from error
    return {"timezone": timezone, "datetime": datetime.now(zone).isoformat(timespec="seconds")}
