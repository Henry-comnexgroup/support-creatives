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
