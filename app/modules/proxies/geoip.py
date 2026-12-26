"""Country of an IP, looked up offline in the GeoIP database that ships with Camoucat; its time
zone, and the one language a browser at that exit speaks (antidetect-audit F4)."""

import logging
from functools import cache
from pathlib import Path
from typing import Any, Protocol

import maxminddb

CAMOUCAT_GEOIP = Path(".cache") / "camoucore" / "geoip" / "mmdb"
logger = logging.getLogger(__name__)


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

    def timezone_of(self, ip: str) -> str | None:
        """The exit's time zone, as Camoucat gives Firefox (`location.time_zone`)."""
        try:
            record = self._reader.get(ip)
        except ValueError:
            return None
        zone = ((record or {}).get("location") or {}).get("time_zone")
        return zone if isinstance(zone, str) and zone else None


@cache
def locale_for(country: str | None) -> str | None:
    """The most spoken language of the exit's country, as 'en-US'; None when unknown.

    Camoucat draws a language for the exit at every launch (en-US 88%, es-US 9%... for the US),
    so a profile could speak another language each time it opens. One fixed language per exit
    keeps it the same person (antidetect-audit F4), and tool-muse's Chrome gets the same one.
    """
    if not country or len(country) != 2:
        return None
    try:
        from camoucore.locales import SELECTOR, normalize_locale

        languages, chances = SELECTOR._load_territory_data(country.upper())
        best = max(range(len(languages)), key=lambda i: float(chances[i]))
        language = str(languages[best]).replace("_", "-")
        return normalize_locale(f"{language}-{country.upper()}").as_string
    except Exception:  # an unknown country, or Camoucat's data moved: Camoucat draws as before
        logger.info("No language for country %s", country)
        return None


def open_geoip(path: Path | None) -> GeoIP | None:
    return GeoIP(maxminddb.open_database(str(path))) if path else None
