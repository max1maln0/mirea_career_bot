from ipaddress import ip_address

from pydantic import HttpUrl


def checked_https(value: str) -> str:
    if (not value.lower().startswith("https://") or "\\" in value
            or any(ch.isspace() or not ch.isprintable() for ch in value)):
        raise ValueError("invalid HTTPS URL")
    authority = value[8:].split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if not authority or "@" in authority:
        raise ValueError("invalid authority")
    url = HttpUrl(value)
    if url.scheme != "https" or not url.host or url.username or url.password:
        raise ValueError("invalid HTTPS URL")
    host = url.host.strip("[]").rstrip(".").lower()
    try:
        address = ip_address(host)
    except ValueError:
        if "." not in host or host.endswith((".localhost", ".local", ".internal")):
            raise ValueError("local destination") from None
    else:
        if not address.is_global or address.is_multicast:
            raise ValueError("local destination")
    return value
