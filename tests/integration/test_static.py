from pathlib import Path

import pytest
from fastapi.testclient import TestClient

STATIC = Path(__file__).resolve().parents[2] / "app" / "web" / "static"
FONTS = [
    f"be-vietnam-pro-{subset}-{weight}-normal.woff2"
    for subset in ("latin", "vietnamese")
    for weight in (400, 500, 600)
]


def test_htmx_is_served_as_javascript(client: TestClient) -> None:
    response = client.get("/static/js/htmx.min.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert "htmx" in response.text[:2000]


@pytest.mark.parametrize("font", FONTS)
def test_fonts_are_served_as_woff2(client: TestClient, font: str) -> None:
    response = client.get(f"/static/fonts/{font}")

    assert response.status_code == 200
    assert response.headers["content-type"] == "font/woff2"


def test_every_bundled_asset_has_a_licence() -> None:
    licences = (STATIC / "LICENSES.md").read_text(encoding="utf-8")

    for name in ("Be Vietnam Pro", "htmx", "Lucide", "noVNC", "pako"):
        assert name in licences
    for name in (
        "be-vietnam-pro-OFL.txt",
        "htmx-0BSD.txt",
        "lucide-ISC.txt",
        "novnc-MPL-2.0.txt",
        "novnc-LICENSE.txt",
        "pako-MIT.txt",
    ):
        path = f"licenses/{name}"
        assert (STATIC / path).is_file(), path
