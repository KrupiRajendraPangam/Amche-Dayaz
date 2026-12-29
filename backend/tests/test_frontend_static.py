"""Production hosting serves the built React app beside the API."""

import pytest
from fastapi import HTTPException

from app.main import frontend_file


def test_frontend_file_serves_an_asset_and_the_app_screen(tmp_path):
    static_dir = tmp_path / "static"
    assets = static_dir / "assets"
    assets.mkdir(parents=True)
    (static_dir / "index.html").write_text("<html>app</html>", encoding="utf-8")
    asset = assets / "app.js"
    asset.write_text("console.log('ok')", encoding="utf-8")

    assert frontend_file(static_dir, "assets/app.js") == asset.resolve()
    assert frontend_file(static_dir, "") == (static_dir / "index.html").resolve()
    assert frontend_file(static_dir, "voice") == (static_dir / "index.html").resolve()


def test_frontend_file_rejects_a_missing_asset_and_a_path_escape(tmp_path):
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html>app</html>", encoding="utf-8")
    outside = tmp_path / "secret.txt"
    outside.write_text("no", encoding="utf-8")

    with pytest.raises(HTTPException) as missing:
        frontend_file(static_dir, "assets/missing.js")
    assert missing.value.status_code == 404

    with pytest.raises(HTTPException) as escaped:
        frontend_file(static_dir, "../secret.txt")
    assert escaped.value.status_code == 404
