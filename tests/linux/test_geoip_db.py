"""The image carries Camoucat's GeoIP database and the app finds it without configuration."""

import pytest

from app.modules.proxies.geoip import find_database, open_geoip

pytestmark = pytest.mark.linux


def test_bundled_geoip_database_answers_offline() -> None:
    geoip = open_geoip(find_database(""))

    assert geoip is not None
    assert geoip.country_of("8.8.8.8") == "US"
