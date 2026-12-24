"""Eklenti kurulumu yayınlanmış bir sürüme sabit kalmalı; "./" olursa her birleştirme canlıya çıkar."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE_ZIP = r"https://github\.com/emrealmaa/source-check/releases/download/v\d+\.\d+\.\d+/source-check\.zip"


def test_plugin_is_pinned_to_a_release_zip():
    catalog = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    for plugin in catalog["plugins"]:
        source = plugin["source"]
        assert isinstance(source, dict), "source yayınlanmış ZIP'i göstermeli, './' değil"
        assert source["source"] == "archive"
        assert re.fullmatch(RELEASE_ZIP, source["url"])
        assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"])
        assert "version" not in plugin  # yazılırsa her sürümde elle artmadıkça güncelleme gitmez
