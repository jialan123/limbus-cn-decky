"""无网络依赖的回归测试: 多源选择、下载回退、校验、安装事务与回滚.

运行: python -m unittest discover -s tests -v
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# main.py 运行时由 Decky Loader 注入 decky; 测试里放一个最小替身.
fake_decky = types.ModuleType("decky")


class _Logger:
    def info(self, *args, **kwargs):
        pass

    def warning(self, *args, **kwargs):
        pass

    def error(self, *args, **kwargs):
        pass


fake_decky.logger = _Logger()


async def _emit(*args, **kwargs):
    return None


fake_decky.emit = _emit
sys.modules.setdefault("decky", fake_decky)

import main  # noqa: E402


def make_zip(entries: dict[str, bytes], pad: int = 128) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
        zf.writestr("padding.bin", b"0" * pad)
    return buf.getvalue()


def read_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def loc_zip(tag: str, extra: dict[str, bytes] | None = None) -> bytes:
    entries = {
        "LimbusCompany_Data/Lang/LLC_zh-CN/Info/version.json": json.dumps(
            {"version": int(tag)}
        ).encode(),
        "LimbusCompany_Data/Lang/LLC_zh-CN/StoryData/new.txt": f"new-{tag}".encode(),
    }
    if extra:
        entries.update(extra)
    return make_zip(entries)


class FakeResponse:
    def __init__(
        self,
        body: bytes,
        status: int = 200,
        content_type: str = "application/octet-stream",
        content_length: int | None = None,
        chunk_size: int | None = None,
    ):
        self.body = body
        self.status = status
        self.headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body) if content_length is None else content_length),
        }
        self.chunk_size = chunk_size
        self.pos = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def getcode(self):
        return self.status

    def read(self, n=-1):
        if self.pos >= len(self.body):
            return b""
        if n is None or n < 0:
            end = len(self.body)
        else:
            size = self.chunk_size if self.chunk_size is not None else n
            end = min(len(self.body), self.pos + size)
        chunk = self.body[self.pos:end]
        self.pos = end
        return chunk


class MetadataTests(unittest.TestCase):
    def test_direct_and_mirror_modes(self):
        self.assertEqual([s[0] for s in main._metadata_sources("direct")], ["github"])
        self.assertEqual(
            [s[0] for s in main._metadata_sources("mirror")], ["zeroasso", "zeroasso_intl"]
        )
        self.assertEqual(len(main._metadata_sources("auto")), 3)
        self.assertEqual(main._metadata_sources("bogus"), main._metadata_sources("auto"))

    def test_candidates_modes(self):
        info = main.ReleaseInfo("2026122501", "LimbusLocalize_2026122501.zip", "")
        direct = main._build_localization_candidates(info, "direct")
        self.assertEqual(len(direct), 1)
        self.assertTrue(direct[0][1].startswith("https://github.com/"))
        auto = main._build_localization_candidates(info, "auto")
        self.assertEqual(len(auto), 1 + len(main.MIRROR_PREFIXES))
        self.assertEqual(auto[0], direct[0])
        mirror = main._build_localization_candidates(info, "mirror")
        self.assertEqual(len(mirror), len(main.MIRROR_PREFIXES))
        self.assertTrue(all("github.com" not in label for label, _ in mirror))
        self.assertTrue(all(not url.startswith("https://github.com/") for _, url in mirror))

    def test_latest_release_picks_newest_and_merges_digest(self):
        sha = "a" * 64
        sources = (
            ("a", "A", "u-a"),
            ("b", "B", "u-b"),
            ("c", "C", "u-c"),
        )

        def fake_get(url, timeout=30, allow_insecure=True, headers=None):
            payloads = {
                "u-a": {"tag_name": "2026122502", "assets": [{"name": "LimbusLocalize_2026122502.zip", "browser_download_url": "https://x/a.zip"}]},
                "u-b": {"tag_name": "2026122502", "assets": [{"name": "LimbusLocalize_2026122502.zip", "digest": "sha256:" + sha}]},
                "u-c": {"tag_name": "2026122501", "assets": [{"name": "LimbusLocalize_2026122501.zip"}]},
            }
            return json.dumps(payloads[url]).encode()

        with mock.patch.object(main, "LOCALIZATION_METADATA_SOURCES", sources), mock.patch.object(
            main, "_http_get", side_effect=fake_get
        ):
            info = main._get_latest_release("auto")
        self.assertEqual(info.tag, "2026122502")
        self.assertEqual(info.sha256, sha)
        self.assertEqual(info.zip_name, "LimbusLocalize_2026122502.zip")

    def test_invalid_tag_and_bad_digest_are_ignored(self):
        self.assertIsNone(main._parse_release_payload({"tag_name": "../evil", "assets": []}))
        info = main._parse_release_payload(
            {
                "tag_name": "2026122501",
                "assets": [
                    {
                        "name": "LimbusLocalize_2026122501.zip",
                        "digest": "sha256:not-a-hash",
                    }
                ],
            }
        )
        self.assertIsNotNone(info)
        self.assertEqual(info.sha256, "")


class RankTests(unittest.TestCase):
    def test_healthy_sorted_then_failed_kept(self):
        candidates = [("slow", "u-slow"), ("dead", "u-dead"), ("fast", "u-fast"), ("bad", "u-bad")]
        latencies = {"u-slow": 0.8, "u-fast": 0.1, "u-bad": None, "u-dead": None}

        def fake_probe(url, timeout=5, kind="zip"):
            return latencies[url]

        with mock.patch.object(main, "_probe_url", side_effect=fake_probe):
            ordered = main._rank_candidates(candidates, "zip")
        self.assertEqual([u for _, u in ordered], ["u-fast", "u-slow", "u-dead", "u-bad"])
        self.assertEqual({label for label, _ in ordered}, {"slow", "dead", "fast", "bad"})


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="limbus-test-")
        self.dest = os.path.join(self.tmp, "pkg.zip")
        self.zip_bytes = make_zip({"ok.txt": b"hello"})
        self.sha = hashlib.sha256(self.zip_bytes).hexdigest()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_verified_download_accepts_short_chunks(self):
        resp = FakeResponse(self.zip_bytes, chunk_size=1)
        with mock.patch.object(main, "_open_https", return_value=resp):
            main._download_verified("https://x/a.zip", self.dest, self.sha, "zip", min_size=64)
        self.assertEqual(read_bytes(self.dest), self.zip_bytes)
        self.assertFalse(os.path.exists(self.dest + ".part"))

    def test_partial_206_is_rejected(self):
        resp = FakeResponse(self.zip_bytes, status=206)
        with mock.patch.object(main, "_open_https", return_value=resp):
            with self.assertRaisesRegex(RuntimeError, "HTTP 206"):
                main._download_verified("https://x/a.zip", self.dest, self.sha, "zip")
        self.assertFalse(os.path.exists(self.dest))
        self.assertFalse(os.path.exists(self.dest + ".part"))

    def test_html_error_page_is_rejected(self):
        resp = FakeResponse(b"<html>blocked</html>" * 20, content_type="text/html; charset=utf-8")
        with mock.patch.object(main, "_open_https", return_value=resp):
            with self.assertRaisesRegex(RuntimeError, "HTML"):
                main._download_verified("https://x/a.zip", self.dest, self.sha, "zip")
        self.assertFalse(os.path.exists(self.dest))

    def test_bad_magic_and_truncation_rejected(self):
        with mock.patch.object(main, "_open_https", return_value=FakeResponse(b"not a zip" * 20)):
            with self.assertRaisesRegex(RuntimeError, "不是有效的 zip"):
                main._download_verified("https://x/a.zip", self.dest, self.sha, "zip")
        resp = FakeResponse(self.zip_bytes, content_length=len(self.zip_bytes) + 10)
        with mock.patch.object(main, "_open_https", return_value=resp):
            with self.assertRaisesRegex(RuntimeError, "不完整"):
                main._download_verified("https://x/a.zip", self.dest, self.sha, "zip")

    def test_hash_mismatch_rejected(self):
        with mock.patch.object(main, "_open_https", return_value=FakeResponse(self.zip_bytes)):
            with self.assertRaisesRegex(RuntimeError, "SHA-256 不匹配"):
                main._download_verified("https://x/a.zip", self.dest, "0" * 64, "zip")

    def test_fallback_retries_first_source_then_next(self):
        calls: list[str] = []

        def fake_open(url, *args, **kwargs):
            calls.append(url)
            if url == "u-a":
                if calls.count(url) == 1:
                    return FakeResponse(b"<html>bad</html>" * 20, content_type="text/html")
                return FakeResponse(b"not found", status=404)
            return FakeResponse(self.zip_bytes, chunk_size=7)

        progress: list[dict] = []
        candidates = [("源A", "u-a"), ("源B", "u-b")]
        with mock.patch.object(main, "_rank_candidates", side_effect=lambda c, k: c), mock.patch.object(
            main, "_open_https", side_effect=fake_open
        ), mock.patch.object(main.time, "sleep"):
            result = main._download_from_sources(
                candidates, self.dest, self.sha, "zip", "汉化包", progress.append
            )
        self.assertEqual(result["source"], "源B")
        self.assertEqual(result["attempts"], 3)
        self.assertEqual(calls, ["u-a", "u-a", "u-b"])
        self.assertTrue(any("源B" in e.get("stage", "") for e in progress))
        self.assertEqual(progress[-1].get("percent"), 100)
        self.assertEqual(read_bytes(self.dest), self.zip_bytes)

    def test_all_sources_fail_cleans_part(self):
        candidates = [("源A", "u-a"), ("源B", "u-b")]
        with mock.patch.object(main, "_rank_candidates", side_effect=lambda c, k: c), mock.patch.object(
            main, "_open_https", return_value=FakeResponse(self.zip_bytes, status=503)
        ), mock.patch.object(main.time, "sleep"):
            with self.assertRaises(main.DownloadError) as ctx:
                main._download_from_sources(candidates, self.dest, self.sha, "zip", "汉化包")
        self.assertIn("已尝试 4 次", str(ctx.exception))
        self.assertIn("源A", str(ctx.exception))
        self.assertIn("源B", str(ctx.exception))
        self.assertFalse(os.path.exists(self.dest))
        self.assertFalse(os.path.exists(self.dest + ".part"))


class ExtractTests(unittest.TestCase):
    def test_zip_slip_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../evil.txt", b"bad")
            zf.writestr("ok.txt", b"ok")
        tmp = tempfile.mkdtemp(prefix="limbus-test-")
        try:
            with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as zf:
                with self.assertRaises(ValueError):
                    main._safe_extract(zf, tmp)
            self.assertFalse(os.path.exists(os.path.join(tmp, "ok.txt")))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_find_lang_root_with_wrapper(self):
        tmp = tempfile.mkdtemp(prefix="limbus-test-")
        try:
            wrapped = os.path.join(
                tmp, "wrapper", "LimbusCompany_Data", "Lang", "LLC_zh-CN", "Info"
            )
            os.makedirs(wrapped)
            self.assertEqual(
                main._find_extracted_lang_root(tmp),
                os.path.join(tmp, "wrapper", "LimbusCompany_Data", "Lang", "LLC_zh-CN"),
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="limbus-test-")
        self.game = os.path.join(self.tmp, "Limbus Company")
        self.lang = os.path.join(self.game, "LimbusCompany_Data", "Lang", "LLC_zh-CN")
        self.cfg = os.path.join(self.game, "LimbusCompany_Data", "Lang", "config.json")
        os.makedirs(os.path.join(self.lang, "Info"))
        os.makedirs(os.path.join(self.lang, "StoryData"))
        with open(os.path.join(self.lang, "Info", "version.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 2026010101}, f)
        with open(os.path.join(self.lang, "StoryData", "old.txt"), "w", encoding="utf-8") as f:
            f.write("old-story")
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"lang": "LLC_zh-CN", "keep": "yes"}, f)
        self.old_version_bytes = read_bytes(os.path.join(self.lang, "Info", "version.json"))
        self.old_config_bytes = read_bytes(self.cfg)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _fake_font(self, staging, mode="auto", progress=None):
        p = os.path.join(staging, main.LANG_ROOT, main.LANG_DIR_NAME, "Font", "Context", "ChineseFont.ttf")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b"\x00\x01\x00\x00" + b"0" * 256)
        return "测试字体"

    def _fake_download(self, data: bytes):
        def fake(candidates, dest, *args, **kwargs):
            with open(dest, "wb") as f:
                f.write(data)
            return {"ok": True, "source": "测试源", "url": "https://test", "attempts": 1}

        return fake

    def _hidden(self):
        return [n for n in os.listdir(self.game) if n.startswith(".limbus-cn-")]

    def test_install_replaces_old_and_preserves_config(self):
        info = main.ReleaseInfo("2026122501", "LimbusLocalize_2026122501.zip", "")
        with mock.patch.object(main, "_download_from_sources", side_effect=self._fake_download(loc_zip(info.tag))), mock.patch.object(
            main, "_install_font", side_effect=self._fake_font
        ):
            result = main._install_localization(self.game, info, "auto")
        self.assertTrue(result["ok"])
        self.assertEqual(result["source"], "测试源")
        self.assertEqual(main._current_version(self.game), 2026122501)
        self.assertTrue(os.path.isfile(os.path.join(self.lang, "StoryData", "new.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.lang, "StoryData", "old.txt")))
        self.assertTrue(os.path.isfile(os.path.join(self.lang, "Font", "Context", "ChineseFont.ttf")))
        with open(self.cfg, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertEqual(cfg, {"lang": "LLC_zh-CN", "keep": "yes"})
        self.assertEqual(self._hidden(), [])

    def test_bad_zip_keeps_old_intact(self):
        info = main.ReleaseInfo("2026122501", "LimbusLocalize_2026122501.zip", "")
        with mock.patch.object(main, "_download_from_sources", side_effect=self._fake_download(b"not a zip" * 50)), mock.patch.object(
            main, "_install_font", side_effect=self._fake_font
        ):
            with self.assertRaises(Exception):
                main._install_localization(self.game, info, "auto")
        self.assertEqual(main._current_version(self.game), 2026010101)
        self.assertEqual(read_bytes(os.path.join(self.lang, "Info", "version.json")), self.old_version_bytes)
        self.assertEqual(read_bytes(self.cfg), self.old_config_bytes)
        self.assertEqual(self._hidden(), [])

    def test_error_after_swap_rolls_back(self):
        info = main.ReleaseInfo("2026122501", "LimbusLocalize_2026122501.zip", "")
        with mock.patch.object(main, "_download_from_sources", side_effect=self._fake_download(loc_zip(info.tag))), mock.patch.object(
            main, "_install_font", side_effect=self._fake_font
        ), mock.patch.object(main, "_write_lang_config", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                main._install_localization(self.game, info, "auto")
        self.assertEqual(main._current_version(self.game), 2026010101)
        self.assertEqual(read_bytes(os.path.join(self.lang, "Info", "version.json")), self.old_version_bytes)
        self.assertEqual(read_bytes(self.cfg), self.old_config_bytes)
        self.assertTrue(os.path.isfile(os.path.join(self.lang, "StoryData", "old.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.lang, "StoryData", "new.txt")))
        self.assertEqual(self._hidden(), [])

    def test_rollback_failure_preserves_backup(self):
        info = main.ReleaseInfo("2026122501", "LimbusLocalize_2026122501.zip", "")
        real_replace = os.replace
        backup_restore_source = os.path.join(self.game, ".limbus-cn-missing", "backup-LLC_zh-CN")

        def flaky_replace(src, dst):
            if "backup-LLC_zh-CN" in str(src) and os.path.abspath(str(dst)) == os.path.abspath(self.lang):
                raise OSError("simulated restore failure")
            return real_replace(src, dst)

        with mock.patch.object(main, "_download_from_sources", side_effect=self._fake_download(loc_zip(info.tag))), mock.patch.object(
            main, "_install_font", side_effect=self._fake_font
        ), mock.patch.object(main, "_write_lang_config", side_effect=OSError("disk full")), mock.patch.object(
            main.os, "replace", side_effect=flaky_replace
        ):
            with self.assertRaises(RuntimeError) as ctx:
                main._install_localization(self.game, info, "auto")
        msg = str(ctx.exception)
        self.assertIn("旧汉化备份已保留在", msg)
        self.assertIn("simulated restore failure", msg)
        hidden = self._hidden()
        self.assertEqual(len(hidden), 1)
        backup = os.path.join(self.game, hidden[0], "backup-LLC_zh-CN")
        self.assertTrue(os.path.isdir(backup))
        self.assertEqual(main._current_version(self.game), 0)  # backup 还在 work_dir, 未误删
        self.assertTrue(os.path.isfile(os.path.join(backup, "StoryData", "old.txt")))
        self.assertRegex(msg, r"backup-LLC_zh-CN")


class DetectionTests(unittest.TestCase):
    """Steam 目录检测回归: 不依赖真实的 /home/deck 或网络."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home", "alice")
        os.makedirs(self.home)
        self.game_name = "Limbus Company"
        self._saved_env = {
            k: os.environ.get(k)
            for k in ("DECKY_USER_HOME", "DECKY_USER", "STEAM_ROOT", "HOME")
        }

    def tearDown(self):
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _make_library(self, lib: str) -> str:
        game = os.path.join(lib, "steamapps", "common", self.game_name)
        os.makedirs(os.path.join(game, "LimbusCompany_Data", "Lang"), exist_ok=True)
        return game

    def _make_vdf(self, root: str, libraries: list[str]):
        steamapps = os.path.join(root, "steamapps")
        os.makedirs(steamapps, exist_ok=True)
        lines = ['"libraryfolders"', "{"]
        for i, lib in enumerate(libraries):
            path = lib.replace("\\", "\\\\")
            lines += [f'  "{i}"', "  {", f'    "path" "{path}"', "  }"]
        lines += ["}"]
        with open(os.path.join(steamapps, "libraryfolders.vdf"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    def test_finds_game_in_library_vdf_on_sd_card(self):
        root = os.path.join(self.home, ".steam", "steam")
        sdlib = os.path.join(self.tmp.name, "run", "media", "deck", "SD", "SteamLibrary")
        expected = self._make_library(sdlib)
        self._make_vdf(root, [root, sdlib])
        trace: list[str] = []
        with mock.patch.object(main, "_home_candidates", return_value=[self.home]), mock.patch.object(
            main, "_scan_extra_libraries", return_value=[]
        ):
            found = main._locate_limbus(trace)
        self.assertEqual(os.path.normcase(found or ""), os.path.normcase(expected))
        self.assertTrue(any("已检查 2 个 Steam 库" in t for t in trace), trace)

    def test_finds_game_under_non_deck_user_local_steam(self):
        root = os.path.join(self.home, ".local", "share", "Steam")
        expected = self._make_library(root)
        with mock.patch.object(main, "_home_candidates", return_value=[self.home]), mock.patch.object(
            main, "_scan_extra_libraries", return_value=[]
        ):
            found = main._locate_limbus()
        self.assertEqual(os.path.normcase(found or ""), os.path.normcase(expected))

    def test_finds_game_in_mounted_extra_library(self):
        extra = os.path.join(self.tmp.name, "mnt", "sdcard", "SteamLibrary")
        expected = self._make_library(extra)
        with mock.patch.object(main, "_home_candidates", return_value=[self.home]), mock.patch.object(
            main, "_scan_extra_libraries", return_value=[extra]
        ):
            found = main._locate_limbus()
        self.assertEqual(os.path.normcase(found or ""), os.path.normcase(expected))

    def test_home_candidates_prioritize_decky_user_home(self):
        other = os.path.join(self.tmp.name, "root")
        os.makedirs(other)
        os.environ["DECKY_USER_HOME"] = self.home
        os.environ["HOME"] = other
        os.environ.pop("DECKY_USER", None)
        os.environ.pop("STEAM_ROOT", None)
        homes = main._home_candidates()
        self.assertEqual(homes[0], os.path.normpath(self.home))

    def test_status_is_local_and_does_not_fetch_latest(self):
        root = os.path.join(self.home, ".steam", "steam")
        self._make_library(root)
        plugin = main.Plugin()
        with mock.patch.object(main, "_home_candidates", return_value=[self.home]), mock.patch.object(
            main, "_scan_extra_libraries", return_value=[]
        ), mock.patch.object(
            main, "_get_latest_release", side_effect=AssertionError("network must not be touched")
        ):
            status = asyncio.run(plugin.get_status())
        self.assertTrue(status["found"])
        self.assertEqual(status["latest_version"], "")
        self.assertEqual(
            os.path.normcase(status["game_dir"]),
            os.path.normcase(os.path.join(root, "steamapps", "common", self.game_name)),
        )

    def test_get_latest_version_failure_is_reported(self):
        plugin = main.Plugin()
        with mock.patch.object(
            main, "_get_latest_release", side_effect=RuntimeError("all sources offline")
        ):
            result = asyncio.run(plugin.get_latest_version("auto"))
        self.assertFalse(result["ok"])
        self.assertIn("all sources offline", result["error"])

    def test_locate_failure_returns_reason(self):
        plugin = main.Plugin()
        with mock.patch.object(main, "_home_candidates", return_value=[self.home]), mock.patch.object(
            main, "_scan_extra_libraries", return_value=[]
        ):
            result = asyncio.run(plugin.locate())
        self.assertFalse(result["found"])
        self.assertEqual(result["game_dir"], "")
        self.assertTrue(result["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
