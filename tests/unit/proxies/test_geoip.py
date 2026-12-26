from pathlib import Path

from app.modules.proxies.geoip import GeoIP, find_database


class FakeReader:
    def get(self, ip: str) -> object:
        if ip == "bad":
            raise ValueError("not an ip")
        return {"8.8.8.8": {"country": {"iso_code": "us"}}, "10.0.0.1": None}.get(ip, {"city": {}})


def test_country_codes_are_upper_case_iso() -> None:
    geoip = GeoIP(FakeReader())

    assert geoip.country_of("8.8.8.8") == "US"
    assert geoip.country_of("10.0.0.1") is None
    assert geoip.country_of("1.1.1.1") is None
    assert geoip.country_of("bad") is None


def test_explicit_database_path(tmp_path: Path) -> None:
    db = tmp_path / "geo.mmdb"
    db.write_bytes(b"x")

    assert find_database(str(db)) == db
    assert find_database(str(tmp_path / "missing.mmdb")) is None


def test_auto_detects_the_camoucat_cache(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    folder = tmp_path / ".cache" / "camoucore" / "geoip" / "mmdb"
    folder.mkdir(parents=True)
    (folder / "geoip aio.mmdb").write_bytes(b"x")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    assert find_database("") == folder / "geoip aio.mmdb"


# ----- antidetect-audit F4: one time zone and one language per exit -----


class PlacedReader:
    def get(self, ip: str) -> object:
        if ip == "bad":
            raise ValueError("not an ip")
        places = {
            "8.8.8.8": {
                "country": {"iso_code": "US"},
                "location": {"time_zone": "America/Los_Angeles"},
            },
            "10.0.0.1": None,
        }
        return places.get(ip, {"country": {"iso_code": "US"}})


def test_the_time_zone_of_an_ip() -> None:
    geoip = GeoIP(PlacedReader())

    assert geoip.timezone_of("8.8.8.8") == "America/Los_Angeles"
    assert geoip.timezone_of("1.1.1.1") is None  # no location
    assert geoip.timezone_of("10.0.0.1") is None
    assert geoip.timezone_of("bad") is None


def test_the_language_of_a_country_is_always_its_most_spoken_one() -> None:
    from app.modules.proxies.geoip import locale_for

    # Camoucat draws es-US about one launch in ten: the same profile must not change language
    assert {locale_for("US") for _ in range(50)} == {"en-US"}
    assert locale_for("us") == "en-US"
    assert locale_for("VN") == "vi-VN"
    assert locale_for(None) is None
    assert locale_for("") is None
    assert locale_for("ZZ") is None
