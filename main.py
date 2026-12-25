"""边狱公司汉化 (Limbus CN) — Decky 后端插件.

调用零协会 (LocalizeLimbusCompany) 的官方汉化资源, 为 Steam Deck (SteamOS)
上的《边狱公司》(Limbus Company) 提供一键安装 / 更新 / 卸载汉化.

下载层使用多个元数据源和多个文件镜像: 自动探测可达性, 失败自动换源,
并校验 SHA-256 / ZIP 完整性; 安装采用暂存 + 回滚, 不破坏已有汉化.

只用 Python 标准库 (urllib / zipfile / json / asyncio), 无需额外依赖.
"""

from __future__ import annotations

import asyncio
import glob
import hashlib
import json
import os
import re
import shutil
import ssl
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError, as_completed
from dataclasses import dataclass

import decky

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
LOCALIZATION_REPO = "LocalizeLimbusCompany/LocalizeLimbusCompany"
GITHUB_API = f"https://api.github.com/repos/{LOCALIZATION_REPO}"
GITHUB_RAW = f"https://raw.githubusercontent.com/{LOCALIZATION_REPO}"
ZEROASSO_API = "https://api.zeroasso.top"
ZEROASSO_CDN_API = "https://cdn-api.zeroasso.top"

# 元数据源: (id, 显示名, URL). 官方 API 镜像可直接在直连网络下使用.
LOCALIZATION_METADATA_SOURCES = (
    (
        "zeroasso",
        "零协会官方 API 镜像",
        f"{ZEROASSO_API}/v2/get_api/get/repos/{LOCALIZATION_REPO}/releases/latest",
    ),
    (
        "github",
        "GitHub API 直连",
        f"{GITHUB_API}/releases/latest",
    ),
    (
        "zeroasso_intl",
        "零协会国际 API",
        f"{ZEROASSO_CDN_API}/v2/get_api/get/repos/{LOCALIZATION_REPO}/releases/latest",
    ),
)
FONT_HASH_URL = f"{ZEROASSO_API}/v2/hash/get_hash"

FONT_TTF_URL = f"{GITHUB_RAW}/main/Fonts/ChineseFont.ttf"
FONT_7Z_URL = f"{GITHUB_RAW}/main/Fonts/LLCCN-Font.7z"
FONT_TTF_CDN_URL = (
    "https://cdn.jsdelivr.net/gh/LocalizeLimbusCompany/"
    "LocalizeLimbusCompany@main/Fonts/ChineseFont.ttf"
)
FONT_7Z_CDN_URL = (
    "https://cdn.jsdelivr.net/gh/LocalizeLimbusCompany/"
    "LocalizeLimbusCompany@main/Fonts/LLCCN-Font.7z"
)

# 文件代理前缀: 统一在这里增删. 前缀会直接拼在 GitHub 原始 URL 前面.
MIRROR_PREFIXES = (
    ("gh-proxy.com", "https://gh-proxy.com/"),
    ("ghfast.top", "https://ghfast.top/"),
    ("ghproxy.net", "https://ghproxy.net/"),
    ("gh.monlor.com", "https://gh.monlor.com/"),
    ("gh-proxy.org", "https://gh-proxy.org/"),
    ("edgeone.gh-proxy.org", "https://edgeone.gh-proxy.org/"),
    ("ghfile.geekertao.top", "https://ghfile.geekertao.top/"),
    ("ghproxy.monkeyray.net", "https://ghproxy.monkeyray.net/"),
    ("wget.la", "https://wget.la/"),
    ("fastgit.cc", "https://fastgit.cc/"),
)

SELF_REPO = "jialan123/limbus-cn-decky"
SELF_VERSION = "0.3.1"
USER_AGENT = f"LimbusCN-Decky/{SELF_VERSION}"

APP_ID = "1973530"  # Limbus Company 的 Steam AppID
LANG_DIR_NAME = "LLC_zh-CN"
DATA_DIR = "LimbusCompany_Data"
LANG_ROOT = os.path.join(DATA_DIR, "Lang")

SOURCE_MODES = ("auto", "direct", "mirror")
META_TIMEOUT = 8
PROBE_TIMEOUT = 5
DOWNLOAD_TIMEOUT = 30
MIN_ZIP_SIZE = 64
MIN_FONT_SIZE = 100000


class DownloadError(RuntimeError):
    """所有候选下载源都失败时抛出."""


@dataclass
class ReleaseInfo:
    tag: str
    zip_name: str
    zip_url: str
    sha256: str = ""
    size: int = 0


@dataclass
class SelfRelease:
    tag: str
    zip_url: str
    sha256: str = ""


# ---------------------------------------------------------------------------
# 日志与通用工具
# ---------------------------------------------------------------------------
def _log(msg: str) -> None:
    decky.logger.info(f"[LimbusCN] {msg}")


def _short_err(exc: BaseException) -> str:
    text = str(exc).strip() or exc.__class__.__name__
    return text[:300]


def _plugin_dir() -> str:
    """返回本插件目录 (plugin.json 所在目录)."""
    return os.path.dirname(os.path.abspath(__file__))


def _normalize_source_mode(source: str | None) -> str:
    mode = str(source or "auto").strip().lower()
    return mode if mode in SOURCE_MODES else "auto"


def _tag_key(tag: str) -> tuple[int, ...]:
    tag = str(tag).strip()
    if tag.isdigit():
        return (int(tag),)
    nums = tuple(int(x) for x in re.findall(r"\d+", tag))
    return nums or (0,)


def _version_tuple(version: str) -> tuple[int, ...]:
    nums = tuple(int(x) for x in re.findall(r"\d+", str(version)))
    return nums or (0,)


def _emit(progress, payload: dict) -> None:
    if not progress:
        return
    try:
        progress(payload)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# 网络层: 内置 CA bundle, 避免 Steam Deck 上系统证书缺失导致 SSL 校验失败
# ---------------------------------------------------------------------------
def _ca_bundle() -> str:
    return os.path.join(
        _plugin_dir(), "assets", "cert", "cacert.pem"
    )


def _ssl_context(strict: bool = True) -> ssl.SSLContext:
    """严格模式优先内置 CA; 非严格模式依次尝试 certifi / 不校验."""
    if strict:
        bundle = _ca_bundle()
        if os.path.isfile(bundle):
            try:
                return ssl.create_default_context(cafile=bundle)
            except Exception as e:  # noqa: BLE001
                _log(f"加载 CA bundle 失败: {e}")
        return ssl.create_default_context()

    try:
        import certifi  # type: ignore

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        pass
    return _insecure_ssl_context()


def _insecure_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _is_cert_error(reason: str) -> bool:
    low = reason.lower()
    return (
        "certificate_verify_failed" in low
        or "certificate verify failed" in low
        or "unable to get local issuer" in low
        or "self-signed certificate" in low
    )


def _open_https(
    url: str,
    timeout: int = DOWNLOAD_TIMEOUT,
    allow_insecure: bool = False,
    headers: dict | None = None,
):
    """带 UA 与内置 CA 的 urlopen. 证书缺失时可按需降级重试."""
    hdrs = {
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Accept-Encoding": "identity",
    }
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    try:
        return urllib.request.urlopen(req, timeout=timeout, context=_ssl_context(True))
    except urllib.error.URLError as e:
        reason = str(getattr(e, "reason", None) or e)
        if not (allow_insecure and _is_cert_error(reason)):
            raise
        _log(f"证书校验失败, 使用非严格模式重试: {url}")
        try:
            return urllib.request.urlopen(
                req, timeout=timeout, context=_ssl_context(False)
            )
        except urllib.error.URLError as e2:
            reason2 = str(getattr(e2, "reason", None) or e2)
            if not _is_cert_error(reason2):
                raise
            return urllib.request.urlopen(
                req, timeout=timeout, context=_insecure_ssl_context()
            )


def _http_get(
    url: str,
    timeout: int = 30,
    allow_insecure: bool = True,
    headers: dict | None = None,
) -> bytes:
    """带 UA 的 GET, 返回 bytes. 失败抛 urllib.error.URLError."""
    with _open_https(
        url, timeout, allow_insecure=allow_insecure, headers=headers
    ) as resp:
        return resp.read()


# ---------------------------------------------------------------------------
# 文件类型判断与校验
# ---------------------------------------------------------------------------
def _looks_like_zip(data: bytes) -> bool:
    return data.startswith(b"PK\x03\x04") or data.startswith(
        b"PK\x05\x06"
    ) or data.startswith(b"PK\x07\x08")


def _looks_like_7z(data: bytes) -> bool:
    return data.startswith(b"7z\xbc\xaf\x27\x1c")


def _looks_like_ttf(data: bytes) -> bool:
    return data[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")


def _looks_like_kind(data: bytes, kind: str) -> bool:
    if kind == "zip":
        return _looks_like_zip(data)
    if kind == "7z":
        return _looks_like_7z(data)
    if kind == "ttf":
        return _looks_like_ttf(data)
    return False


def _is_ttf(path: str) -> bool:
    """粗略判断文件是否为 TTF/OTF."""
    try:
        with open(path, "rb") as f:
            magic = f.read(4)
        return _looks_like_ttf(magic)
    except OSError:
        return False


def _safe_extract(zf: zipfile.ZipFile, dest: str) -> None:
    """解压 zip 到 dest, 校验路径防止 zip-slip."""
    base = os.path.abspath(dest)
    for member in zf.namelist():
        target = os.path.abspath(os.path.join(dest, member))
        if not target.startswith(base + os.sep) and target != base:
            raise ValueError(f"非法 zip 路径: {member}")
    zf.extractall(dest)


# ---------------------------------------------------------------------------
# 游戏目录定位 (SteamOS)
# ---------------------------------------------------------------------------
def _home_candidates() -> list[str]:
    """返回可能的用户家目录, 优先使用 Decky 提供的真实用户目录.

    Decky 的后端进程在部分版本/系统上以 root 运行, 此时 HOME 或
    os.path.expanduser("~") 可能是 /root, 不能代表安装 Steam 的用户.
    DECKY_USER_HOME 才是可靠的来源; 同时保留 HOME/pwd 兜底.
    """
    raw: list[str] = []
    for key in ("DECKY_USER_HOME",):
        value = os.environ.get(key)
        if value:
            raw.append(value)
        value = getattr(decky, key, None)
        if isinstance(value, str) and value:
            raw.append(value)

    user = os.environ.get("DECKY_USER") or getattr(decky, "DECKY_USER", None)
    if isinstance(user, str) and user:
        try:
            import pwd  # type: ignore

            raw.append(pwd.getpwnam(user).pw_dir)
        except (ImportError, KeyError, OSError):
            pass
        raw.append(os.path.join("/home", user))

    raw.append(os.environ.get("HOME") or "")
    try:
        import pwd  # type: ignore

        raw.append(pwd.getpwuid(os.getuid()).pw_dir)
    except (ImportError, KeyError, OSError):
        pass
    raw.append(os.path.expanduser("~"))
    raw.append("/home/deck")
    try:
        raw.extend(glob.glob("/home/*"))
    except OSError:
        pass

    homes: list[str] = []
    for value in raw:
        if not value:
            continue
        path = os.path.normpath(os.path.expanduser(str(value)))
        if os.path.isabs(path) and path not in homes:
            homes.append(path)
    return homes


def _steam_root_candidates(home: str) -> list[str]:
    """返回某个家目录下可能存在的 Steam 根目录."""
    paths: list[str] = []
    steam_env = os.environ.get("STEAM_ROOT")
    if steam_env:
        paths.append(steam_env)
    paths.extend(
        [
            os.path.join(home, ".steam", "root"),
            os.path.join(home, ".steam", "steam"),
            os.path.join(home, ".steam", "debian-installation"),
            os.path.join(home, ".local", "share", "Steam"),
            os.path.join(
                home,
                ".var",
                "app",
                "com.valvesoftware.Steam",
                ".local",
                "share",
                "Steam",
            ),
            os.path.join(
                home,
                ".var",
                "app",
                "com.valvesoftware.Steam",
                ".steam",
                "steam",
            ),
        ]
    )
    roots: list[str] = []
    for path in paths:
        if not (os.path.isdir(path) or os.path.islink(path)):
            continue
        real = os.path.realpath(path)
        if real not in roots:
            roots.append(real)
    return roots


def _find_steam_root(trace: list[str] | None = None) -> str | None:
    homes = _home_candidates()
    checked: list[str] = []
    for home in homes:
        for candidate in _steam_root_candidates(home):
            checked.append(candidate)
            if os.path.isdir(os.path.join(candidate, "steamapps")):
                if trace is not None:
                    trace.append(f"Steam 根目录: {candidate}")
                return candidate
    if trace is not None:
        trace.append(
            "未找到 Steam 根目录（已检查: "
            + (", ".join(checked[:6]) or "无")
            + "）"
        )
    return None


def _parse_library_folders(steam_root: str) -> list[str]:
    libs = [steam_root]
    vdfs = [
        os.path.join(steam_root, "steamapps", "libraryfolders.vdf"),
        os.path.join(steam_root, "config", "libraryfolders.vdf"),
    ]
    for vdf in vdfs:
        if not os.path.isfile(vdf):
            continue
        try:
            with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except OSError:
            continue
        # VDF 里的路径形如 "path" "C:\\...\\steam" 或 "path" "/run/media/..."
        for m in re.finditer(r'"path"\s*"([^"]+)"', text, re.IGNORECASE):
            p = m.group(1).replace("\\\\", "\\")
            p = os.path.normpath(p)
            if p and p not in libs:
                libs.append(p)
    return libs


def _scan_extra_libraries(homes: list[str]) -> list[str]:
    """扫描 SD 卡/外置盘上未写入 libraryfolders.vdf 的 Steam 库."""
    patterns: list[str] = []
    for base in ("/run/media", "/media", "/mnt"):
        for depth in ("*", "*/*", "*/*/*"):
            for layout in ("", "SteamLibrary", "Steam"):
                patterns.append(
                    os.path.join(base, depth, layout, "steamapps")
                )
    for home in homes:
        patterns.extend(
            [
                os.path.join(home, "steamapps"),
                os.path.join(home, "SteamLibrary", "steamapps"),
                os.path.join(home, "Steam", "steamapps"),
            ]
        )

    libs: list[str] = []
    for pattern in patterns:
        try:
            matches = glob.glob(pattern)
        except OSError:
            continue
        for steamapps in matches:
            if not os.path.isdir(steamapps):
                continue
            lib = os.path.dirname(os.path.normpath(steamapps))
            real = os.path.realpath(lib)
            if real not in libs:
                libs.append(real)
    return libs


def _parse_installdir(acf_path: str) -> str:
    try:
        with open(acf_path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except OSError:
        return ""
    m = re.search(r'"installdir"\s*"([^"]+)"', text)
    if m:
        return m.group(1).replace("\\\\", "\\")
    return ""


def _is_limbus_dir(d: str) -> bool:
    if not os.path.isdir(d):
        return False
    if os.path.isdir(os.path.join(d, DATA_DIR)):
        return True
    # 个别系统/解压方式会改变大小写, 做一次不区分大小写的兜底.
    try:
        for name in os.listdir(d):
            if name.lower() == DATA_DIR.lower() and os.path.isdir(
                os.path.join(d, name)
            ):
                return True
    except OSError:
        pass
    return False


def _find_limbus_in_library(lib: str, trace: list[str]) -> str | None:
    steamapps = os.path.join(lib, "steamapps")
    if not os.path.isdir(steamapps):
        return None

    # 1) 首选 AppID 精确匹配
    acf = os.path.join(steamapps, f"appmanifest_{APP_ID}.acf")
    d = _parse_installdir(acf)
    if d:
        full = os.path.join(steamapps, "common", d)
        if _is_limbus_dir(full):
            trace.append(f"通过 AppID 找到: {full}")
            return full

    # 2) 遍历 appmanifest 匹配 installdir 含 limbus
    try:
        names = sorted(os.listdir(steamapps))
    except OSError:
        names = []
    for fname in names:
        if not (
            fname.startswith("appmanifest_") and fname.endswith(".acf")
        ):
            continue
        d = _parse_installdir(os.path.join(steamapps, fname))
        if d and "limbus" in d.lower():
            full = os.path.join(steamapps, "common", d)
            if _is_limbus_dir(full):
                trace.append(f"通过 manifest 找到: {full}")
                return full

    # 3) manifest 缺失/损坏时, 扫描 common 下名字含 limbus 的目录
    common = os.path.join(steamapps, "common")
    try:
        entries = sorted(os.listdir(common))
    except OSError:
        entries = []
    for entry in entries:
        if "limbus" in entry.lower():
            full = os.path.join(common, entry)
            if _is_limbus_dir(full):
                trace.append(f"通过 common 目录找到: {full}")
                return full

    # 4) fallback 固定目录名
    fallback = os.path.join(common, "Limbus Company")
    if _is_limbus_dir(fallback):
        trace.append(f"通过默认目录找到: {fallback}")
        return fallback
    return None


def _locate_limbus(trace: list[str] | None = None) -> str | None:
    """定位游戏目录并记录检测过程, 供 locate 返回诊断信息."""
    if trace is None:
        trace = []
    homes = _home_candidates()
    trace.append("用户目录: " + (", ".join(homes[:3]) or "未知"))
    _find_steam_root(trace)

    libs: list[str] = []

    def _add_lib(lib: str) -> None:
        if not lib or not os.path.isdir(lib):
            return
        real = os.path.realpath(lib)
        if real not in libs:
            libs.append(real)

    for home in homes:
        for root in _steam_root_candidates(home):
            for lib in _parse_library_folders(root):
                _add_lib(lib)
    for lib in _scan_extra_libraries(homes):
        _add_lib(lib)

    if not libs:
        trace.append("未发现任何 steamapps 库")
    else:
        trace.append(f"已检查 {len(libs)} 个 Steam 库")
    for lib in libs:
        found = _find_limbus_in_library(lib, trace)
        if found:
            _log(f"找到游戏目录: {found}")
            return found

    _log("未找到 Limbus Company: " + "；".join(trace[-4:]))
    return None


def find_limbus() -> str | None:
    """在 SteamOS 上定位 Limbus Company 安装目录."""
    return _locate_limbus()


# ---------------------------------------------------------------------------
# 元数据: 多源获取最新版本、asset 和 sha256
# ---------------------------------------------------------------------------
def _metadata_sources(mode: str) -> list[tuple[str, str, str]]:
    if mode == "direct":
        return [s for s in LOCALIZATION_METADATA_SOURCES if s[0] == "github"]
    if mode == "mirror":
        return [s for s in LOCALIZATION_METADATA_SOURCES if s[0] != "github"]
    return list(LOCALIZATION_METADATA_SOURCES)


def _parse_release_payload(data: dict) -> ReleaseInfo | None:
    if not isinstance(data, dict):
        return None
    tag = str(data.get("tag_name") or "").strip()
    if not tag or not re.fullmatch(r"[A-Za-z0-9._-]+", tag):
        return None
    assets = data.get("assets") or []
    asset = None
    for a in assets:
        if not isinstance(a, dict):
            continue
        name = str(a.get("name") or "")
        if name.lower().endswith(".zip") and "limbuslocalize" in name.lower():
            asset = a
            break
    if asset is None:
        for a in assets:
            if isinstance(a, dict) and str(a.get("name") or "").lower().endswith(".zip"):
                asset = a
                break

    if asset is not None:
        name = os.path.basename(str(asset.get("name") or f"LimbusLocalize_{tag}.zip"))
        url = str(asset.get("browser_download_url") or "")
        digest = str(asset.get("digest") or "")
        sha = digest.split(":", 1)[1].strip().lower() if digest.lower().startswith("sha256:") else ""
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            sha = ""
        try:
            size = int(asset.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
    else:
        name = f"LimbusLocalize_{tag}.zip"
        url = ""
        sha = ""
        size = 0

    if not url:
        url = (
            f"https://github.com/{LOCALIZATION_REPO}/releases/download/"
            f"{tag}/{name}"
        )
    return ReleaseInfo(tag=tag, zip_name=name, zip_url=url, sha256=sha, size=size)


def _get_latest_release(source_mode: str = "auto", timeout: int = META_TIMEOUT) -> ReleaseInfo:
    """并发查询元数据源, 选择 tag 最大的有效响应, 并合并同 tag 的 digest."""
    mode = _normalize_source_mode(source_mode)
    sources = _metadata_sources(mode)
    if not sources:
        raise RuntimeError("没有可用的元数据源")

    infos: list[tuple[str, ReleaseInfo]] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=min(4, len(sources))) as ex:
        futures = {
            ex.submit(
                _http_get,
                url,
                timeout,
                True,
                {"Accept": "application/vnd.github+json"},
            ): (sid, label)
            for sid, label, url in sources
        }
        try:
            for fut in as_completed(futures, timeout=timeout + 3):
                sid, label = futures[fut]
                try:
                    raw = fut.result()
                    data = json.loads(raw.decode("utf-8"))
                    info = _parse_release_payload(data)
                    if info is None:
                        errors.append(f"{label}: 响应中没有有效版本/zip")
                    else:
                        infos.append((label, info))
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{label}: {_short_err(e)}")
        except FuturesTimeoutError:
            errors.append("部分元数据源响应超时")
        finally:
            for fut in futures:
                if not fut.done():
                    fut.cancel()

    if not infos:
        raise RuntimeError(
            "获取最新汉化版本失败（已尝试：" + "；".join(errors) + "）"
        )

    label, chosen = max(infos, key=lambda pair: _tag_key(pair[1].tag))
    if not chosen.sha256:
        for _, other in infos:
            if other.tag == chosen.tag and other.sha256:
                chosen.sha256 = other.sha256
                chosen.size = chosen.size or other.size
                break
    _log(f"最新汉化版本: {chosen.tag}（元数据来源: {label}）")
    return chosen


def _get_font_hash() -> str:
    try:
        raw = _http_get(FONT_HASH_URL, timeout=6)
        data = json.loads(raw.decode("utf-8"))
        value = str(data.get("font_hash") or "").strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", value):
            return value
    except Exception as e:  # noqa: BLE001
        _log(f"获取字体哈希失败: {_short_err(e)}")
    return ""


# ---------------------------------------------------------------------------
# 候选源与自动测速
# ---------------------------------------------------------------------------
def _build_candidates(direct_url: str, mode: str) -> list[tuple[str, str]]:
    mode = _normalize_source_mode(mode)
    out: list[tuple[str, str]] = []
    if mode in ("auto", "direct"):
        out.append(("GitHub 直连", direct_url))
    if mode in ("auto", "mirror"):
        for label, prefix in MIRROR_PREFIXES:
            out.append((f"镜像 {label}", prefix + direct_url))
    return out


def _build_localization_candidates(info: ReleaseInfo, mode: str) -> list[tuple[str, str]]:
    direct_url = (
        f"https://github.com/{LOCALIZATION_REPO}/releases/download/"
        f"{info.tag}/{info.zip_name}"
    )
    return _build_candidates(direct_url, mode)


def _font_ttf_candidates(mode: str) -> list[tuple[str, str]]:
    mode = _normalize_source_mode(mode)
    out: list[tuple[str, str]] = []
    if mode in ("auto", "direct"):
        out.append(("GitHub raw 直连", FONT_TTF_URL))
    if mode in ("auto", "mirror"):
        out.append(("jsDelivr CDN", FONT_TTF_CDN_URL))
        for label, prefix in MIRROR_PREFIXES:
            out.append((f"镜像 {label}", prefix + FONT_TTF_URL))
    return out


def _font_7z_candidates(mode: str) -> list[tuple[str, str]]:
    mode = _normalize_source_mode(mode)
    out: list[tuple[str, str]] = []
    if mode in ("auto", "direct"):
        out.append(("GitHub raw 直连", FONT_7Z_URL))
    if mode in ("auto", "mirror"):
        out.append(("jsDelivr CDN", FONT_7Z_CDN_URL))
        for label, prefix in MIRROR_PREFIXES:
            out.append((f"镜像 {label}", prefix + FONT_7Z_URL))
    return out


def _probe_url(url: str, timeout: int = PROBE_TIMEOUT, kind: str = "zip") -> float | None:
    """用小范围请求探测源是否真的返回目标类型文件; 成功返回耗时秒."""
    start = time.monotonic()
    try:
        with _open_https(
            url,
            timeout=timeout,
            allow_insecure=True,
            headers={"Range": "bytes=0-1023"},
        ) as resp:
            status = getattr(resp, "status", None) or resp.getcode()
            if status not in (200, 206):
                return None
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in ctype:
                return None
            data = resp.read(1024)
            if not _looks_like_kind(data, kind):
                return None
            return time.monotonic() - start
    except Exception:  # noqa: BLE001
        return None


def _rank_candidates(
    candidates: list[tuple[str, str]], kind: str
) -> list[tuple[str, str]]:
    """并发测速, 可用源按延迟排序; 探测失败的源保留在后面兜底."""
    if len(candidates) <= 1:
        return list(candidates)

    healthy: list[tuple[float, str, str]] = []
    with ThreadPoolExecutor(max_workers=min(6, len(candidates))) as ex:
        futures = {
            ex.submit(_probe_url, url, PROBE_TIMEOUT, kind): (label, url)
            for label, url in candidates
        }
        try:
            for fut in as_completed(futures, timeout=PROBE_TIMEOUT + 3):
                label, url = futures[fut]
                try:
                    latency = fut.result()
                except Exception:  # noqa: BLE001
                    latency = None
                if latency is not None:
                    healthy.append((latency, label, url))
        except FuturesTimeoutError:
            pass
        finally:
            for fut in futures:
                if not fut.done():
                    fut.cancel()

    healthy.sort(key=lambda item: item[0])
    ordered: list[tuple[str, str]] = []
    seen: set[str] = set()
    for _, label, url in healthy:
        ordered.append((label, url))
        seen.add(url)
    for label, url in candidates:
        if url not in seen:
            ordered.append((label, url))
    _log(
        f"测速完成: {len(healthy)}/{len(candidates)} 个源可用"
        + (f", 最快 {healthy[0][1]} {healthy[0][0]:.2f}s" if healthy else "")
    )
    return ordered


# ---------------------------------------------------------------------------
# 下载与校验
# ---------------------------------------------------------------------------
def _download_verified(
    url: str,
    dest: str,
    expected_sha256: str = "",
    kind: str = "zip",
    timeout: int = DOWNLOAD_TIMEOUT,
    on_percent=None,
    min_size: int = MIN_ZIP_SIZE,
) -> None:
    """流式下载并校验, 只有全部通过才替换 dest."""
    part = dest + ".part"
    try:
        with _open_https(
            url,
            timeout=timeout,
            allow_insecure=True,
            headers={"Accept": "application/octet-stream"},
        ) as resp:
            status = getattr(resp, "status", None) or resp.getcode()
            # 下载请求没有 Range, 因此只接受完整响应; 206 可能是被截断的文件.
            if status != 200:
                raise RuntimeError(f"HTTP {status}（需要完整文件响应）")
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/html" in ctype:
                raise RuntimeError("返回 HTML 页面（可能是验证页/错误页）")

            total: int | None = None
            cl = resp.headers.get("Content-Length")
            encoding = (resp.headers.get("Content-Encoding") or "identity").lower()
            if cl and encoding in ("", "identity"):
                try:
                    total = int(cl)
                except ValueError:
                    total = None

            hasher = hashlib.sha256()
            size = 0
            head = b""
            head_checked = False
            last_pct = -5
            with open(part, "wb") as f:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    if not head_checked:
                        head = (head + chunk)[:16]
                        if len(head) >= 8:
                            if not _looks_like_kind(head, kind):
                                raise RuntimeError(f"响应不是有效的 {kind} 文件")
                            head_checked = True
                    if not head:
                        head = chunk[:16]
                        if len(head) >= 8 and not _looks_like_kind(head, kind):
                            raise RuntimeError(f"响应不是有效的 {kind} 文件")
                    f.write(chunk)
                    hasher.update(chunk)
                    size += len(chunk)
                    if total and on_percent:
                        pct = int(size * 100 / total)
                        if pct // 5 != last_pct // 5:
                            last_pct = pct
                            on_percent(min(pct, 99))

            if size == 0:
                raise RuntimeError("下载内容为空")
            if not head_checked and not _looks_like_kind(head, kind):
                raise RuntimeError(f"响应不是有效的 {kind} 文件")
            if total is not None and size != total:
                raise RuntimeError(f"下载不完整（{size}/{total} 字节）")
            if size < min_size:
                raise RuntimeError(f"文件过小（{size} 字节）")
            if expected_sha256:
                actual = hasher.hexdigest().lower()
                if actual != expected_sha256.strip().lower():
                    raise RuntimeError(
                        f"SHA-256 不匹配（实际 {actual[:12]}…）"
                    )
            if kind == "zip":
                try:
                    with zipfile.ZipFile(part) as zf:
                        bad = zf.testzip()
                        if bad:
                            raise RuntimeError(f"ZIP 校验失败: {bad}")
                except zipfile.BadZipFile as e:
                    raise RuntimeError("ZIP 文件损坏") from e

            os.replace(part, dest)
            if on_percent:
                on_percent(100)
    finally:
        if os.path.exists(part):
            try:
                os.remove(part)
            except OSError:
                pass


def _download_from_sources(
    candidates: list[tuple[str, str]],
    dest: str,
    expected_sha256: str = "",
    kind: str = "zip",
    what: str = "汉化包",
    progress=None,
    timeout: int = DOWNLOAD_TIMEOUT,
    min_size: int = MIN_ZIP_SIZE,
) -> dict:
    """按自动测速顺序尝试候选源, 失败自动换源."""
    if not candidates:
        raise DownloadError(f"{what}没有可用的下载源")

    ordered = _rank_candidates(candidates, kind)
    errors: list[str] = []
    attempts = 0
    for idx, (label, url) in enumerate(ordered, 1):
        for attempt in range(1, 3):
            attempts += 1
            _emit(
                progress,
                {
                    "stage": f"正在从 {label} 下载{what}（源 {idx}/{len(ordered)}，第 {attempt} 次）",
                    "done": False,
                    "source": label,
                },
            )
            try:
                def on_pct(pct: int, _label: str = label) -> None:
                    _emit(
                        progress,
                        {
                            "stage": f"正在从 {_label} 下载{what} {pct}%",
                            "done": False,
                            "source": _label,
                            "percent": pct,
                        },
                    )

                _download_verified(
                    url,
                    dest,
                    expected_sha256=expected_sha256,
                    kind=kind,
                    timeout=timeout,
                    on_percent=on_pct,
                    min_size=min_size,
                )
                _log(f"{what}下载成功，来源: {label}（共尝试 {attempts} 次）")
                return {
                    "ok": True,
                    "source": label,
                    "url": url,
                    "attempts": attempts,
                }
            except Exception as e:  # noqa: BLE001
                msg = _short_err(e)
                errors.append(f"{label}: {msg}")
                _log(f"{what}下载失败（{label}，第 {attempt} 次）: {msg}")
                if attempt == 1:
                    time.sleep(0.3)

    tail = "；".join(errors[-6:])
    raise DownloadError(
        f"{what}下载失败（已尝试 {attempts} 次，{len(ordered)} 个源）：{tail}"
    )


# ---------------------------------------------------------------------------
# 字体
# ---------------------------------------------------------------------------
def _builtin_font_path() -> str | None:
    """返回插件内置字体 (若存在)."""
    p = os.path.join(_plugin_dir(), "assets", "font", "ChineseFont.ttf")
    return p if os.path.isfile(p) else None


def _extract_7z(src: str, dest_dir: str) -> None:
    """把 7z 包解压到 dest_dir. 优先 py7zr, 失败回退系统 7z/7za."""
    try:
        import py7zr  # type: ignore

        _log("使用 py7zr 解压字体包")
        with py7zr.SevenZipFile(src, mode="r") as z:
            z.extractall(dest_dir)
        return
    except Exception as e:  # noqa: BLE001
        _log(f"py7zr 解压失败: {e}")

    import subprocess

    for exe in ("7z", "7za", "7zr"):
        p = shutil.which(exe)
        if p:
            try:
                subprocess.run(
                    [p, "x", "-y", f"-o{dest_dir}", src],
                    check=True,
                    capture_output=True,
                )
                return
            except Exception as e:  # noqa: BLE001
                _log(f"{exe} 解压失败: {e}")
    raise RuntimeError("无可用 7z 解压工具 (py7zr 与 7z 均不可用)")


def _install_font(game_dir: str, source_mode: str = "auto", progress=None) -> str:
    """把中文字体放到 Lang/LLC_zh-CN/Font/Context/ChineseFont.ttf.

    优先级: 已有有效字体 > 内置字体 > 多源 TTF > 多源 7z.
    返回实际使用的来源标签.
    """
    font_dest = os.path.join(
        game_dir, LANG_ROOT, LANG_DIR_NAME, "Font", "Context", "ChineseFont.ttf"
    )
    if (
        os.path.isfile(font_dest)
        and _is_ttf(font_dest)
        and os.path.getsize(font_dest) > MIN_FONT_SIZE
    ):
        _log("字体已存在, 跳过")
        return "已有字体"
    os.makedirs(os.path.dirname(font_dest), exist_ok=True)

    builtin = _builtin_font_path()
    if builtin and _is_ttf(builtin) and os.path.getsize(builtin) > MIN_FONT_SIZE:
        _log("使用内置字体")
        shutil.copy2(builtin, font_dest)
        return "内置字体"

    mode = _normalize_source_mode(source_mode)
    errors: list[str] = []

    # 1) 直连 TTF (支持多源)
    try:
        result = _download_from_sources(
            _font_ttf_candidates(mode),
            font_dest,
            expected_sha256="",
            kind="ttf",
            what="字体 TTF",
            progress=progress,
            min_size=MIN_FONT_SIZE,
        )
        return result["source"]
    except Exception as e:  # noqa: BLE001
        errors.append(f"TTF: {_short_err(e)}")
        _log(f"TTF 字体下载失败: {_short_err(e)}")
        try:
            if os.path.exists(font_dest):
                os.remove(font_dest)
        except OSError:
            pass

    # 2) 7z 字体包
    font_hash = _get_font_hash()
    sevenz_path = os.path.join(game_dir, ".limbus-cn-font.7z")
    tmp_dir = os.path.join(game_dir, ".limbus-cn-font-extract")
    try:
        result = _download_from_sources(
            _font_7z_candidates(mode),
            sevenz_path,
            expected_sha256=font_hash,
            kind="7z",
            what="字体 7z",
            progress=progress,
            min_size=MIN_FONT_SIZE,
        )
        if os.path.isdir(tmp_dir):
            shutil.rmtree(tmp_dir, ignore_errors=True)
        os.makedirs(tmp_dir, exist_ok=True)
        _emit(progress, {"stage": "正在解压字体包...", "done": False})
        _extract_7z(sevenz_path, tmp_dir)
        found = ""
        for root, _dirs, files in os.walk(tmp_dir):
            if "ChineseFont.ttf" in files:
                cand = os.path.join(root, "ChineseFont.ttf")
                if _is_ttf(cand) and os.path.getsize(cand) > MIN_FONT_SIZE:
                    found = cand
                    break
        if not found:
            raise RuntimeError("7z 内未找到有效 ChineseFont.ttf")
        shutil.copy2(found, font_dest)
        return result["source"]
    except Exception as e:  # noqa: BLE001
        errors.append(f"7z: {_short_err(e)}")
        raise RuntimeError("字体安装失败：" + "；".join(errors)) from e
    finally:
        try:
            if os.path.exists(sevenz_path):
                os.remove(sevenz_path)
        except OSError:
            pass
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# 版本与语言配置
# ---------------------------------------------------------------------------
def _current_version(game_dir: str) -> int:
    p = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME, "Info", "version.json")
    if not os.path.exists(p):
        return 0
    try:
        with open(p, "r", encoding="utf-8") as f:
            obj = json.load(f)
        return int(obj.get("version", 0))
    except (OSError, ValueError, json.JSONDecodeError, TypeError):
        return 0


def _write_version(game_dir: str, version: str) -> None:
    info_dir = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME, "Info")
    os.makedirs(info_dir, exist_ok=True)
    target = os.path.join(info_dir, "version.json")
    tmp = target + f".tmp-{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": int(version)}, f, ensure_ascii=False)
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _write_lang_config(game_dir: str, lang: str) -> None:
    """把 config.json 的 lang 字段设为指定值 (保留其它字段)."""
    cfg = os.path.join(game_dir, LANG_ROOT, "config.json")
    obj: dict = {}
    if os.path.exists(cfg):
        try:
            with open(cfg, "r", encoding="utf-8") as f:
                obj = json.load(f)
        except (OSError, json.JSONDecodeError):
            obj = {}
    if not isinstance(obj, dict):
        obj = {}
    obj["lang"] = lang
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    tmp = cfg + f".tmp-{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, cfg)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _find_extracted_lang_root(staging: str) -> str:
    expected = os.path.join(staging, LANG_ROOT, LANG_DIR_NAME)
    if os.path.isdir(expected):
        return expected
    for root, _dirs, _files in os.walk(staging):
        if os.path.basename(root) == LANG_DIR_NAME and os.path.basename(
            os.path.dirname(root)
        ) == "Lang" and os.path.basename(os.path.dirname(os.path.dirname(root))) == DATA_DIR:
            return root
    return ""


# ---------------------------------------------------------------------------
# 汉化安装事务
# ---------------------------------------------------------------------------
def _install_localization(
    game_dir: str,
    info: ReleaseInfo,
    source_mode: str = "auto",
    progress=None,
) -> dict:
    """下载、校验、暂存、换入、回滚. 只有全部成功才替换现有汉化."""
    mode = _normalize_source_mode(source_mode)
    if not info.tag.isdigit():
        raise RuntimeError(f"官方版本号格式异常: {info.tag}")

    work_dir = tempfile.mkdtemp(prefix=".limbus-cn-", dir=game_dir)
    zip_path = os.path.join(work_dir, info.zip_name)
    staging = os.path.join(work_dir, "staging")
    final_lang = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME)
    backup = os.path.join(work_dir, "backup-" + LANG_DIR_NAME)
    config_path = os.path.join(game_dir, LANG_ROOT, "config.json")
    old_config: bytes | None = None
    if os.path.exists(config_path):
        try:
            with open(config_path, "rb") as f:
                old_config = f.read()
        except OSError:
            old_config = None

    moved_old = False
    placed_new = False
    try:
        os.makedirs(staging, exist_ok=True)

        # 1) 多源下载 + 哈希/完整性校验
        candidates = _build_localization_candidates(info, mode)
        dl = _download_from_sources(
            candidates,
            zip_path,
            expected_sha256=info.sha256,
            kind="zip",
            what="汉化包",
            progress=progress,
        )

        # 2) 解压到暂存区并校验结构
        _emit(progress, {"stage": "正在解压汉化包...", "done": False})
        with zipfile.ZipFile(zip_path) as zf:
            _safe_extract(zf, staging)
        staged_lang = _find_extracted_lang_root(staging)
        if not staged_lang:
            raise RuntimeError(
                "汉化包结构异常：未找到 LimbusCompany_Data/Lang/LLC_zh-CN"
            )

        # 3) 在暂存区准备字体和版本文件
        _emit(progress, {"stage": "正在准备字体...", "done": False})
        _install_font(staging, mode, progress)
        _write_version(staging, info.tag)

        # 4) 备份旧汉化并换入新汉化
        os.makedirs(os.path.dirname(final_lang), exist_ok=True)
        if os.path.isdir(final_lang):
            os.replace(final_lang, backup)
            moved_old = True
        elif os.path.exists(final_lang):
            raise RuntimeError("目标汉化路径不是目录")

        os.replace(staged_lang, final_lang)
        placed_new = True

        # 5) 写入语言配置
        _emit(progress, {"stage": "正在写入配置...", "done": False})
        _write_lang_config(game_dir, LANG_DIR_NAME)

        # 6) 成功: 清理旧备份与临时目录
        shutil.rmtree(work_dir, ignore_errors=True)
        return {
            "ok": True,
            "source": dl["source"],
            "attempts": dl["attempts"],
            "version": info.tag,
        }
    except Exception as exc:
        # 回滚: 删除新目录, 恢复旧汉化和旧配置
        rollback_ok = True
        rollback_errors: list[str] = []
        if placed_new:
            shutil.rmtree(final_lang, ignore_errors=True)
        if moved_old and os.path.isdir(backup):
            try:
                if os.path.exists(final_lang):
                    shutil.rmtree(final_lang, ignore_errors=True)
                os.replace(backup, final_lang)
            except Exception as e:  # noqa: BLE001
                rollback_ok = False
                rollback_errors.append(f"恢复旧汉化失败: {_short_err(e)}")
                _log(f"回滚旧汉化失败: {_short_err(e)}")
        elif moved_old:
            rollback_ok = False
            rollback_errors.append("旧汉化备份丢失")
            _log("回滚旧汉化失败: 备份目录不存在")
        try:
            if old_config is not None:
                os.makedirs(os.path.dirname(config_path), exist_ok=True)
                with open(config_path, "wb") as f:
                    f.write(old_config)
            elif os.path.exists(config_path):
                os.remove(config_path)
        except Exception as e:  # noqa: BLE001
            rollback_ok = False
            rollback_errors.append(f"恢复语言配置失败: {_short_err(e)}")
            _log(f"回滚语言配置失败: {_short_err(e)}")

        if rollback_ok:
            shutil.rmtree(work_dir, ignore_errors=True)
        else:
            # 备份就在 work_dir 里; 宁可留下隐藏目录, 也不能把旧汉化一起删掉.
            _log(f"旧汉化备份保留在: {backup}")
            raise RuntimeError(
                f"{_short_err(exc)}；{'; '.join(rollback_errors)}。"
                f"旧汉化备份已保留在 {backup}，请勿删除该目录。"
            ) from exc
        raise


# ---------------------------------------------------------------------------
# 插件自身更新 (GitHub)
# ---------------------------------------------------------------------------
def _self_latest_release() -> SelfRelease:
    """获取插件自身最新 release; API 不通时用 releases/latest 页面兜底."""
    errors: list[str] = []
    api_url = f"https://api.github.com/repos/{SELF_REPO}/releases/latest"
    try:
        data = json.loads(_http_get(api_url, timeout=10).decode("utf-8"))
        tag = str(data.get("tag_name") or "").strip()
        if not tag:
            raise RuntimeError("响应中没有 tag_name")
        version = tag.lstrip("v")
        zip_url = ""
        sha = ""
        for a in data.get("assets") or []:
            if not isinstance(a, dict):
                continue
            name = str(a.get("name") or "")
            if name.lower().endswith(".zip"):
                zip_url = str(a.get("browser_download_url") or "")
                digest = str(a.get("digest") or "")
                if digest.lower().startswith("sha256:"):
                    sha = digest.split(":", 1)[1].strip().lower()
                break
        if not zip_url:
            zip_url = (
                f"https://github.com/{SELF_REPO}/releases/download/"
                f"{tag}/limbus-cn-decky-{version}.zip"
            )
        return SelfRelease(tag=tag, zip_url=zip_url, sha256=sha)
    except Exception as e:  # noqa: BLE001
        errors.append(f"GitHub API: {_short_err(e)}")

    html_sources = (
        ("GitHub releases/latest", f"https://github.com/{SELF_REPO}/releases/latest"),
        ("ghfast.top", f"https://ghfast.top/https://github.com/{SELF_REPO}/releases/latest"),
        ("gh-proxy.com", f"https://gh-proxy.com/https://github.com/{SELF_REPO}/releases/latest"),
    )
    for label, url in html_sources:
        try:
            with _open_https(url, timeout=10, allow_insecure=True) as resp:
                final_url = resp.geturl()
                body = resp.read(200000).decode("utf-8", "ignore")
            m = re.search(r"/releases/tag/([^/?#\"'<>\s]+)", final_url)
            if not m:
                m = re.search(r"/releases/tag/([^/?#\"'<>\s]+)", body)
            if not m:
                raise RuntimeError("页面中没有 release tag")
            tag = m.group(1)
            version = tag.lstrip("v")
            zip_url = (
                f"https://github.com/{SELF_REPO}/releases/download/"
                f"{tag}/limbus-cn-decky-{version}.zip"
            )
            return SelfRelease(tag=tag, zip_url=zip_url)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{label}: {_short_err(e)}")

    raise RuntimeError("检查插件更新失败（已尝试：" + "；".join(errors) + "）")


def _validate_plugin_zip(path: str) -> None:
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            if not any(
                n == "plugin.json" or n.endswith("/plugin.json") for n in names
            ):
                raise RuntimeError("更新包缺少 plugin.json")
            if not any(n == "main.py" or n.endswith("/main.py") for n in names):
                raise RuntimeError("更新包缺少 main.py")
    except zipfile.BadZipFile as e:
        raise RuntimeError("更新包不是有效 ZIP") from e


# ---------------------------------------------------------------------------
# Decky Plugin
# ---------------------------------------------------------------------------
def _make_progress_callback(loop: asyncio.AbstractEventLoop):
    def cb(payload: dict) -> None:
        try:
            asyncio.run_coroutine_threadsafe(decky.emit("progress", payload), loop)
        except Exception:  # noqa: BLE001
            pass

    return cb


class Plugin:
    async def _main(self) -> None:
        _log("插件已加载")

    async def _unload(self) -> None:
        _log("插件已卸载")

    async def _uninstall(self) -> None:
        _log("插件被移除")

    # --- 供前端 callable 调用的方法 -------------------------------------
    async def get_status(self) -> dict:
        loop = asyncio.get_running_loop()
        trace: list[str] = []
        game_dir = await loop.run_in_executor(None, _locate_limbus, trace)

        status = {
            "game_dir": game_dir or "",
            "found": game_dir is not None,
            "installed": False,
            "version": 0,
            "latest_version": "",
            "lang": "",
            "detect_reason": (
                "；".join(trace[-4:])
                if game_dir is None
                else (trace[-1] if trace else "")
            ),
        }
        if game_dir:
            status["installed"] = _current_version(game_dir) > 0
            status["version"] = _current_version(game_dir)
            cfg = os.path.join(game_dir, LANG_ROOT, "config.json")
            if os.path.exists(cfg):
                try:
                    with open(cfg, "r", encoding="utf-8") as f:
                        status["lang"] = json.load(f).get("lang", "")
                except (OSError, json.JSONDecodeError):
                    pass
        # 注意: 这里只做本地检测, 不访问网络. 最新版本由
        # get_latest_version 异步获取, 避免网络卡顿拖住目录检测.
        return status

    async def get_latest_version(self, source: str = "auto") -> dict:
        """单独获取最新汉化版本, 与本地游戏目录检测解耦."""
        mode = _normalize_source_mode(source)
        loop = asyncio.get_running_loop()
        try:
            info = await loop.run_in_executor(None, _get_latest_release, mode)
            return {"ok": True, "tag": info.tag}
        except Exception as e:  # noqa: BLE001
            msg = _short_err(e)
            _log(f"获取最新版本失败: {msg}")
            return {"ok": False, "tag": "", "error": msg}

    async def locate(self) -> dict:
        loop = asyncio.get_running_loop()
        trace: list[str] = []
        game_dir = await loop.run_in_executor(None, _locate_limbus, trace)
        reason = trace[-1] if trace else ""
        if not game_dir:
            reason = "；".join(trace[-4:]) or "未找到 Steam 库"
        return {
            "game_dir": game_dir or "",
            "found": game_dir is not None,
            "reason": reason,
        }

    async def install(self, force: bool = False, source: str = "auto") -> dict:
        """下载并安装汉化. source: auto / direct / mirror."""
        mode = _normalize_source_mode(source)
        await decky.emit(
            "progress", {"stage": "正在定位游戏目录...", "done": False}
        )
        loop = asyncio.get_running_loop()
        progress = _make_progress_callback(loop)

        game_dir = await loop.run_in_executor(None, find_limbus)
        if not game_dir:
            await decky.emit(
                "progress", {"stage": "未找到游戏目录", "done": True}
            )
            return {
                "ok": False,
                "message": "未找到 Limbus Company 安装目录。请确认已安装游戏。",
            }

        try:
            await decky.emit(
                "progress",
                {"stage": "正在获取最新版本...", "done": False},
            )
            info = await loop.run_in_executor(None, _get_latest_release, mode)
            if not info.tag.isdigit():
                return {
                    "ok": False,
                    "message": f"官方版本号格式异常: {info.tag}",
                }
            latest = int(info.tag)
            current = await loop.run_in_executor(None, _current_version, game_dir)

            if not force and current >= latest and latest > 0:
                await decky.emit(
                    "progress", {"stage": "已是最新版本", "done": True}
                )
                return {"ok": True, "message": f"已是最新版本 ({info.tag})"}

            await decky.emit(
                "progress",
                {
                    "stage": f"正在下载汉化包 {info.tag}...",
                    "done": False,
                },
            )
            result = await loop.run_in_executor(
                None,
                _install_localization,
                game_dir,
                info,
                mode,
                progress,
            )
            await decky.emit(
                "progress", {"stage": "安装完成", "done": True}
            )
            return {
                "ok": True,
                "message": (
                    f"汉化安装成功 ({info.tag})，来源：{result['source']}。"
                    "请在游戏登录页左下角语言按钮选择 LLC_zh-CN。"
                ),
                "source": result["source"],
                "version": info.tag,
                "attempts": result["attempts"],
            }
        except Exception as e:  # noqa: BLE001
            msg = _short_err(e)
            _log(f"安装异常: {msg}")
            await decky.emit(
                "progress", {"stage": f"安装失败: {msg}", "done": True}
            )
            return {"ok": False, "message": f"安装失败: {msg}"}

    async def uninstall(self) -> dict:
        """卸载汉化: 删除 LLC_zh-CN, 语言切回英文."""
        await decky.emit(
            "progress", {"stage": "正在定位游戏目录...", "done": False}
        )
        loop = asyncio.get_running_loop()
        game_dir = await loop.run_in_executor(None, find_limbus)
        if not game_dir:
            await decky.emit(
                "progress", {"stage": "未找到游戏目录", "done": True}
            )
            return {"ok": False, "message": "未找到 Limbus Company 安装目录。"}

        lang_dir = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME)

        def _do_uninstall():
            if os.path.isdir(lang_dir):
                shutil.rmtree(lang_dir)
            _write_lang_config(game_dir, "EN")

        try:
            await loop.run_in_executor(None, _do_uninstall)
            await decky.emit(
                "progress", {"stage": "卸载完成", "done": True}
            )
            return {
                "ok": True,
                "message": "汉化已卸载, 语言已切回英文。",
            }
        except Exception as e:  # noqa: BLE001
            await decky.emit(
                "progress", {"stage": f"卸载异常: {e}", "done": True}
            )
            return {"ok": False, "message": f"卸载异常: {e}"}

    # --- 插件自身更新 (GitHub) ------------------------------------------
    async def check_update(self) -> dict:
        loop = asyncio.get_running_loop()
        try:
            rel = await loop.run_in_executor(None, _self_latest_release)
            latest = rel.tag.lstrip("v")
            has_update = _version_tuple(latest) > _version_tuple(SELF_VERSION)
            return {
                "current": SELF_VERSION,
                "latest": latest,
                "has_update": has_update,
                "tag": rel.tag,
            }
        except Exception as e:  # noqa: BLE001
            _log(f"检查更新失败: {_short_err(e)}")
            return {
                "current": SELF_VERSION,
                "latest": "",
                "has_update": False,
                "error": str(e),
            }

    async def do_update(self, source: str = "auto") -> dict:
        """下载插件自身最新 zip 到插件目录, 供 Decky 从 ZIP 重装."""
        mode = _normalize_source_mode(source)
        await decky.emit(
            "progress", {"stage": "正在下载更新...", "done": False}
        )
        loop = asyncio.get_running_loop()
        progress = _make_progress_callback(loop)
        try:
            rel = await loop.run_in_executor(None, _self_latest_release)
            version = rel.tag.lstrip("v")
            dest = os.path.join(
                _plugin_dir(), f"limbus-cn-decky-{version}.zip"
            )
            candidates = _build_candidates(rel.zip_url, mode)
            result = await loop.run_in_executor(
                None,
                _download_from_sources,
                candidates,
                dest,
                rel.sha256,
                "zip",
                "插件更新包",
                progress,
            )
            try:
                _validate_plugin_zip(dest)
            except Exception:
                try:
                    if os.path.exists(dest):
                        os.remove(dest)
                except OSError:
                    pass
                raise
            await decky.emit(
                "progress", {"stage": "更新包已下载", "done": True}
            )
            return {
                "ok": True,
                "message": (
                    f"已下载 {rel.tag}（来源：{result['source']}）。"
                    "请在 Decky 设置 → Install plugin from ZIP 选择：\n"
                    f"{dest}"
                ),
                "source": result["source"],
                "path": dest,
            }
        except Exception as e:  # noqa: BLE001
            msg = _short_err(e)
            _log(f"插件更新失败: {msg}")
            await decky.emit(
                "progress", {"stage": f"更新失败: {msg}", "done": True}
            )
            return {"ok": False, "message": f"更新失败: {msg}"}
