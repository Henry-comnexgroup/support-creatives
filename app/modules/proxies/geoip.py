"""Country of an IP, looked up offline in the GeoIP database that ships with Camoucat."""

from pathlib import Path
from typing import Any, Protocol

import maxminddb

CAMOUCAT_GEOIP = Path(".cache") / "camoucore" / "geoip" / "mmdb"


class _Reader(Protocol):
    def get(self, ip: str) -> Any: ...


def find_database(explicit: str) -> Path | None:
    """SC_GEOIP_DB if set, else the first .mmdb in Camoucat's cache, else None."""
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None
    matches = sorted((Path.home() / CAMOUCAT_GEOIP).glob("*.mmdb"))
    return matches[0] if matches else None


class GeoIP:
    def __init__(self, reader: _Reader) -> None:
        self._reader = reader

    def country_of(self, ip: str) -> str | None:
        try:
            record = self._reader.get(ip)
        except ValueError:
            return None
        country = (record or {}).get("country") or {}
        code = country.get("iso_code")
        return code.upper() if isinstance(code, str) and len(code) == 2 else None


def open_geoip(path: Path | None) -> GeoIP | None:
    return GeoIP(maxminddb.open_database(str(path))) if path else None
