"""边狱公司汉化 (Limbus CN) — Decky 后端插件.

调用零协会 (LocalizeLimbusCompany) 的官方汉化资源, 为 Steam Deck (SteamOS)
上的《边狱公司》(Limbus Company) 提供一键安装 / 更新 / 卸载汉化.

只用 Python 标准库 (urllib / zipfile / json / asyncio), 无需额外依赖.
"""

import os
import re
import json
import ssl
import asyncio
import zipfile
import urllib.request
import urllib.error
import decky

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
GITHUB_API = "https://api.github.com/repos/LocalizeLimbusCompany/LocalizeLimbusCompany"
GITHUB_RAW = "https://raw.githubusercontent.com/LocalizeLimbusCompany/LocalizeLimbusCompany"
FONT_TTF_URL = f"{GITHUB_RAW}/main/Fonts/ChineseFont.ttf"
FONT_7Z_URL = f"{GITHUB_RAW}/main/Fonts/LLCCN-Font.7z"
FONT_7Z_MIRROR = (
    "https://cdn.jsdelivr.net/gh/LocalizeLimbusCompany/"
    "LocalizeLimbusCompany@main/Fonts/LLCCN-Font.7z"
)
FALLBACK_FONT_URL = (
    "https://download.zeroasso.top/files/LLCCN-Font.7z"
)

USER_AGENT = "LimbusCN-Decky/0.1.0"
APP_ID = "1973530"  # Limbus Company 的 Steam AppID

LANG_DIR_NAME = "LLC_zh-CN"
DATA_DIR = "LimbusCompany_Data"
LANG_ROOT = os.path.join(DATA_DIR, "Lang")

# --- 插件自身更新 (GitHub) ---
SELF_REPO = "jialan123/limbus-cn-decky"
SELF_VERSION = "0.2.4"

# --- 玻璃窗 (智能 P 键) ---
GLASSWIN_DIR_NAME = "SmartP"
GLASSWIN_MANAGER = "玻璃窗.exe"
GLASSWIN_INJECTOR = "注入.exe"
GLASSWIN_BRIDGE = "SmartP.bridge.dll"
GLASSWIN_PLUGIN = "plugins/smart-p/玻璃窗.智能P键.exe"
ROOT_CERTS_REG_NAME = "limbus-cn-root-certs.reg"


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def _log(msg: str) -> None:
    decky.logger.info(f"[LimbusCN] {msg}")


# ---------------------------------------------------------------------------
# 网络层: 内置 CA bundle, 避免 Steam Deck 上系统证书缺失导致 SSL 校验失败
# ---------------------------------------------------------------------------
def _ca_bundle() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "assets", "cert", "cacert.pem")


def _ssl_context(strict: bool = True) -> ssl.SSLContext:
    """优先内置 cacert.pem; 失败依次回退 certifi, 最后(非严格)不校验."""
    bundle = _ca_bundle()
    if os.path.isfile(bundle):
        try:
            return ssl.create_default_context(cafile=bundle)
        except Exception as e:  # noqa: BLE001
            _log(f"加载 CA bundle 失败: {e}")
    if strict:
        return ssl.create_default_context()
    # 非严格兜底: 系统 certifi
    try:
        import certifi  # type: ignore
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    # 最后兜底: 不校验主机名与证书链 (本地 mod 下载场景)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _open_https(url: str, timeout: int = 60, allow_insecure: bool = False):
    """带 UA 与内置 CA 的 urlopen. 证书缺失时可按需降级重试."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    ctx = _ssl_context()
    try:
        return urllib.request.urlopen(req, timeout=timeout, context=ctx)
    except urllib.error.URLError as e:
        reason = str(getattr(e, "reason", None) or e)
        if allow_insecure and ("CERTIFICATE_VERIFY_FAILED" in reason
                               or "certificate verify failed" in reason):
            _log(f"证书校验失败, 使用非严格模式重试: {url}")
            return urllib.request.urlopen(req, timeout=timeout,
                                          context=_ssl_context(strict=False))
        raise


def _http_get(url: str, timeout: int = 60, allow_insecure: bool = True) -> bytes:
    """带 User-Agent 的 GET, 返回 bytes. 失败抛 urllib.error.URLError."""
    with _open_https(url, timeout, allow_insecure=allow_insecure) as resp:
        return resp.read()


def _download(url: str, dest: str, timeout: int = 300) -> None:
    """流式下载 url 到 dest 文件."""
    tmp = dest + ".part"
    try:
        with _open_https(url, timeout, allow_insecure=True) as resp, open(tmp, "wb") as f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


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
def _find_steam_root() -> str | None:
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, ".steam", "steam"),
        os.path.join(home, ".local", "share", "Steam"),
        os.path.join(home, ".var", "app", "com.valvesoftware.Steam",
                     ".local", "share", "Steam"),
    ]
    # ~/.steam/root 是指向真实 steam 目录的符号链接
    root_link = os.path.join(home, ".steam", "root")
    if os.path.islink(root_link):
        real = os.path.realpath(root_link)
        if real not in candidates:
            candidates.insert(0, real)
    for c in candidates:
        if os.path.isdir(os.path.join(c, "steamapps")):
            return c
    return None


def _parse_library_folders(steam_root: str) -> list[str]:
    libs = [steam_root]
    vdf = os.path.join(steam_root, "steamapps", "libraryfolders.vdf")
    if not os.path.exists(vdf):
        return libs
    try:
        with open(vdf, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except OSError:
        return libs
    # VDF 里的路径形如 "path" "C:\\...\\steam" 或 "path" "/run/media/..."
    for m in re.finditer(r'"path"\s*"([^"]+)"', text):
        p = m.group(1).replace("\\\\", "\\")
        if p and p not in libs:
            libs.append(p)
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
    return os.path.isdir(os.path.join(d, DATA_DIR))


def find_limbus() -> str | None:
    """在 SteamOS 上定位 Limbus Company 安装目录."""
    steam_root = _find_steam_root()
    if not steam_root:
        _log("未找到 Steam 根目录")
        return None
    _log(f"Steam 根目录: {steam_root}")

    libs = _parse_library_folders(steam_root)
    for lib in libs:
        steamapps = os.path.join(lib, "steamapps")
        if not os.path.isdir(steamapps):
            continue

        # 1) 首选 AppID 精确匹配
        acf = os.path.join(steamapps, f"appmanifest_{APP_ID}.acf")
        if os.path.exists(acf):
            d = _parse_installdir(acf)
            if d:
                full = os.path.join(steamapps, "common", d)
                if _is_limbus_dir(full):
                    _log(f"通过 AppID 找到: {full}")
                    return full

        # 2) 遍历 appmanifest 匹配 installdir 含 limbos
        try:
            names = os.listdir(steamapps)
        except OSError:
            continue
        for fname in names:
            if not (fname.startswith("appmanifest_") and fname.endswith(".acf")):
                continue
            d = _parse_installdir(os.path.join(steamapps, fname))
            if d and "limbus" in d.lower():
                full = os.path.join(steamapps, "common", d)
                if _is_limbus_dir(full):
                    _log(f"通过 installdir 匹配找到: {full}")
                    return full

        # 3) fallback 固定目录名
        fallback = os.path.join(steamapps, "common", "Limbus Company")
        if _is_limbus_dir(fallback):
            _log(f"通过 fallback 找到: {fallback}")
            return fallback

    _log("在所有 Steam 库中都未找到 Limbus Company")
    return None


# ---------------------------------------------------------------------------
# 玻璃窗 (智能 P 键) 辅助函数
# ---------------------------------------------------------------------------
def _plugin_dir() -> str:
    """返回本插件目录 (plugin.json 所在目录)."""
    return os.path.dirname(os.path.abspath(__file__))


def _glasswin_assets_dir() -> str:
    return os.path.join(_plugin_dir(), "assets", "glasswin")


def _proton_prefix(steam_root: str) -> str | None:
    """定位游戏对应的 Proton prefix (compatdata/{APP_ID}/pfx).

    玻璃窗的二进制要放进游戏对应的 Proton prefix 内, 这样在 wine 环境里
    才能用注入.exe 把 SmartP.bridge.dll 注入 LimbusCompany.exe.
    游戏可能装在任意 Steam 库 (含 SD 卡), 故遍历所有库目录.
    """
    if not steam_root:
        return None
    libs = _parse_library_folders(steam_root)
    for lib in libs:
        prefix_dir = os.path.join(lib, "steamapps", "compatdata", APP_ID, "pfx")
        if os.path.isdir(prefix_dir):
            _log(f"Proton prefix: {prefix_dir}")
            return prefix_dir
    _log("未找到 compatdata prefix, 可能游戏尚未用 Proton 运行过")
    return None


def _proton_tool_name(steam_root: str) -> str | None:
    """读取游戏实际使用的 Proton 工具名 (config_info 优先, appmanifest 兜底)."""
    if not steam_root:
        return None
    # config_info 文件记录了该游戏当前选用的兼容工具名
    ci = os.path.join(steam_root, "steamapps", "compatdata", APP_ID, "config_info")
    if os.path.isfile(ci):
        try:
            with open(ci, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read().strip()
            if txt:
                return txt
        except OSError:
            pass
    # appmanifest 的 config.protonversion
    acf = os.path.join(steam_root, "steamapps", f"appmanifest_{APP_ID}.acf")
    if os.path.exists(acf):
        try:
            with open(acf, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except OSError:
            return None
        m = re.search(r'"protonversion"\s*"([^"]+)"', text)
        if m:
            return m.group(1)
    return None


def _proton_bin_dirs(steam_root: str) -> list[str]:
    """枚举所有可能的 Proton 安装目录 (含用户自装/GE-Proton 等)."""
    dirs: list[str] = []
    if not steam_root:
        return dirs
    steamapps = os.path.join(steam_root, "steamapps")
    common = os.path.join(steamapps, "common")
    if os.path.isdir(common):
        try:
            names = sorted(os.listdir(common))
        except OSError:
            names = []
        # 名字含 proton 的都算 (大小写不敏感)
        for n in names:
            if "proton" in n.lower():
                dirs.append(os.path.join(common, n))
    # 自定义兼容工具目录 (GE-Proton 等)
    ctd = os.path.join(steamapps, "compatibilitytools.d")
    if os.path.isdir(ctd):
        try:
            names = sorted(os.listdir(ctd))
        except OSError:
            names = []
        for n in names:
            if "proton" in n.lower():
                dirs.append(os.path.join(ctd, n))
    return dirs


def _find_wine(steam_root: str) -> str | None:
    """查找 Proton 的 wine64/wine 可执行文件, 优先游戏实际选用的工具."""
    bins: list[str] = []
    tool = _proton_tool_name(steam_root)
    _log(f"Proton 工具名: {tool}")
    all_dirs = _proton_bin_dirs(steam_root)

    # 游戏实际选用的工具优先
    if tool:
        # tool 可能带完整路径或含空格, 尝试多种归一化
        t = os.path.basename(tool)
        for d in all_dirs:
            base = os.path.basename(os.path.normpath(d))
            if base.lower() == t.lower() or t.lower() in base.lower() or base.lower() in t.lower():
                bins.append(os.path.join(d, "files", "bin", "wine64"))
                bins.append(os.path.join(d, "files", "bin", "wine"))
                break
    # 其余 Proton 目录 (files/bin 下优先 wine64, 再 wine)
    for d in all_dirs:
        for exe in ("wine64", "wine"):
            c = os.path.join(d, "files", "bin", exe)
            if os.path.isfile(c):
                bins.append(c)
    # 也直接尝试 Steam 自带 Proton 的兼容链接位置
    if steam_root:
        for name in ("wine64", "wine"):
            bins.append(os.path.join(steam_root, "steamapps", "common", "Proton - Experimental", "files", "bin", name))

    # 系统 wine (原生 Linux / 非 SteamOS 环境)
    import shutil as _shutil
    for name in ("wine64", "wine"):
        p = _shutil.which(name)
        if p:
            bins.append(p)

    seen: set[str] = set()
    for c in bins:
        if not c or c in seen:
            continue
        seen.add(c)
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    _log(f"未找到 wine64, 已扫描目录: {all_dirs}")
    return None


def _glasswin_target_dir(prefix: str) -> str:
    """玻璃窗在 Proton prefix 内的落地目录: {pfx}/drive_c/SmartP."""
    return os.path.join(prefix, "drive_c", GLASSWIN_DIR_NAME)


def _root_certs_reg_path() -> str:
    """返回内置的 wine 根证书 .reg 文件路径."""
    return os.path.join(_plugin_dir(), "assets", "cert", "root-certs.reg")


def _import_root_certs(prefix: str, steam_root: str | None) -> str | None:
    """把 Mozilla 根 CA 证书写入 Proton prefix 的 Windows 根证书存储.

    玻璃窗(.NET 程序)在 wine 内做 HTTPS 更新/自检时, 依赖 wine 的
    crypt32 根证书存储. 新 prefix 缺少系统根证书时会报
    CERTIFICATE_VERIFY_FAILED / unable to get local issuer certificate.

    这里用 wine reg import 导入内置 root-certs.reg (HKLM\\Software\\
    Microsoft\\SystemCertificates\\Root\\Certificates), 使 wine 内的
    程序获得与原生 Windows 一致的根信任.
    """
    import subprocess
    import shutil
    reg_file = _root_certs_reg_path()
    if not os.path.isfile(reg_file):
        return "缺少内置根证书文件 root-certs.reg"
    wine = _find_wine(steam_root)
    if not wine:
        return "未找到 wine64, 无法导入根证书"
    # 复制到 prefix 的 C:\ 下, 用 Windows 路径导入
    drive_c = os.path.join(prefix, "drive_c")
    os.makedirs(drive_c, exist_ok=True)
    reg_dst = os.path.join(drive_c, ROOT_CERTS_REG_NAME)
    shutil.copy2(reg_file, reg_dst)
    env = os.environ.copy()
    env["WINEPREFIX"] = prefix
    env["WINEARCH"] = "win64"
    try:
        proc = subprocess.run(
            [wine, "reg", "import", f"C:\\\\{ROOT_CERTS_REG_NAME}"],
            env=env, capture_output=True, text=True, timeout=120
        )
        if proc.returncode != 0:
            out = ((proc.stdout or "") + (proc.stderr or "")).strip()
            return f"wine reg import 失败 (exit {proc.returncode}): {out[:400]}"
        return None
    except Exception as e:  # noqa: BLE001
        return f"导入根证书异常: {e}"


# ---------------------------------------------------------------------------
# 插件自身更新 (GitHub) 辅助函数
# ---------------------------------------------------------------------------
def _self_latest_release() -> tuple[str, str]:
    """返回 (tag, zip下载url)."""
    data = json.loads(
        _http_get(f"https://api.github.com/repos/{SELF_REPO}/releases/latest").decode("utf-8")
    )
    tag = data.get("tag_name", "")
    zip_url = ""
    for a in data.get("assets", []):
        if a.get("name", "").endswith(".zip"):
            zip_url = a.get("browser_download_url", "")
            break
    return tag, zip_url


# ---------------------------------------------------------------------------
# 安装逻辑
# ---------------------------------------------------------------------------
def _get_latest_release() -> tuple[str, str]:
    """返回 (version, zip下载url). version 是纯数字 tag, 如 2026120302."""
    data = json.loads(_http_get(f"{GITHUB_API}/releases/latest").decode("utf-8"))
    tag = data.get("tag_name", "")
    zip_url = ""
    for a in data.get("assets", []):
        if a.get("name", "").endswith(".zip"):
            zip_url = a.get("browser_download_url", "")
            break
    # 兜底: 用 tag 拼标准下载 URL
    if not zip_url and tag:
        zip_url = f"https://github.com/LocalizeLimbusCompany/LocalizeLimbusCompany/releases/download/{tag}/LimbusLocalize_{tag}.zip"
    return tag, zip_url


def _current_version(game_dir: str) -> int:
    p = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME, "Info", "version.json")
    if not os.path.exists(p):
        return 0
    try:
        with open(p, "r", encoding="utf-8") as f:
            obj = json.load(f)
        return int(obj.get("version", 0))
    except (OSError, ValueError, json.JSONDecodeError):
        return 0


def _write_version(game_dir: str, version: str) -> None:
    info_dir = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME, "Info")
    os.makedirs(info_dir, exist_ok=True)
    with open(os.path.join(info_dir, "version.json"), "w", encoding="utf-8") as f:
        json.dump({"version": int(version)}, f, ensure_ascii=False)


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
    obj["lang"] = lang
    with open(cfg, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def _builtin_font_path() -> str | None:
    """返回插件内置字体 (若存在)."""
    p = os.path.join(_plugin_dir(), "assets", "font", "ChineseFont.ttf")
    return p if os.path.isfile(p) else None


def _is_ttf(path: str) -> bool:
    """粗略判断文件是否为 TTF/OTF."""
    try:
        with open(path, "rb") as f:
            magic = f.read(4)
        return magic in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf")
    except OSError:
        return False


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

    import shutil
    for exe in ("7z", "7za", "7zr"):
        p = shutil.which(exe)
        if p:
            try:
                import subprocess
                subprocess.run([p, "x", "-y", f"-o{dest_dir}", src],
                               check=True, capture_output=True)
                return
            except Exception as e:  # noqa: BLE001
                _log(f"{exe} 解压失败: {e}")
    raise RuntimeError("无可用 7z 解压工具 (py7zr 与 7z 均不可用)")


def _install_font(game_dir: str) -> None:
    """把中文字体放到 Lang/LLC_zh-CN/Font/Context/ChineseFont.ttf.

    优先级: 内置字体 > 直连 ttf > 7z 包(解压).
    """
    font_dest = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME,
                             "Font", "Context", "ChineseFont.ttf")
    if os.path.exists(font_dest) and os.path.getsize(font_dest) > 100000:
        _log("字体已存在, 跳过")
        return
    os.makedirs(os.path.dirname(font_dest), exist_ok=True)

    # 1) 内置字体
    builtin = _builtin_font_path()
    if builtin and _is_ttf(builtin):
        import shutil
        _log("使用内置字体")
        shutil.copy2(builtin, font_dest)
        return

    # 2) 直连 ttf
    try:
        _log(f"下载字体 ttf: {FONT_TTF_URL}")
        _download(FONT_TTF_URL, font_dest)
        if _is_ttf(font_dest) and os.path.getsize(font_dest) > 100000:
            return
        os.remove(font_dest)
    except Exception as e:  # noqa: BLE001
        _log(f"ttf 直连失败: {e}")

    # 3) 7z 包
    last_err: Exception | None = None
    for url in (FONT_7Z_URL, FONT_7Z_MIRROR, FALLBACK_FONT_URL):
        sevenz_path = os.path.join(game_dir, "LLCCN-Font.7z")
        try:
            _log(f"下载字体 7z: {url}")
            _download(url, sevenz_path)
            tmp_dir = os.path.join(game_dir, "_font_tmp")
            os.makedirs(tmp_dir, exist_ok=True)
            _extract_7z(sevenz_path, tmp_dir)
            # 7z 内结构: LimbusCompany_Data/Lang/LLC_zh-CN/Font/Context/ChineseFont.ttf
            extracted = os.path.join(tmp_dir, "LimbusCompany_Data", "Lang",
                                     LANG_DIR_NAME, "Font", "Context", "ChineseFont.ttf")
            if os.path.isfile(extracted) and _is_ttf(extracted):
                import shutil
                shutil.copy2(extracted, font_dest)
                import shutil as _sh
                _sh.rmtree(tmp_dir, ignore_errors=True)
                os.remove(sevenz_path)
                return
            raise RuntimeError(f"7z 内未找到 ChineseFont.ttf: {url}")
        except Exception as e:  # noqa: BLE001
            last_err = e
            _log(f"7z 字体下载/解压失败 ({url}): {e}")
            try:
                os.remove(sevenz_path)
            except OSError:
                pass
    raise RuntimeError(f"字体安装失败: {last_err}")


# ---------------------------------------------------------------------------
# Decky Plugin
# ---------------------------------------------------------------------------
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
        game_dir = await loop.run_in_executor(None, find_limbus)

        status = {
            "game_dir": game_dir or "",
            "found": game_dir is not None,
            "installed": False,
            "version": 0,
            "latest_version": "",
            "lang": "",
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
        try:
            tag, _ = await loop.run_in_executor(None, _get_latest_release)
            status["latest_version"] = tag
        except Exception as e:  # noqa: BLE001
            _log(f"获取最新版本失败: {e}")
        return status

    async def locate(self) -> dict:
        loop = asyncio.get_running_loop()
        game_dir = await loop.run_in_executor(None, find_limbus)
        return {"game_dir": game_dir or "", "found": game_dir is not None}

    async def install(self, force: bool = False) -> dict:
        """下载并安装汉化. 返回 {ok, message}."""
        await decky.emit("progress", {"stage": "正在定位游戏目录...", "done": False})
        loop = asyncio.get_running_loop()

        game_dir = await loop.run_in_executor(None, find_limbus)
        if not game_dir:
            await decky.emit("progress", {"stage": "未找到游戏目录", "done": True})
            return {"ok": False, "message": "未找到 Limbus Company 安装目录。请确认已安装游戏。"}

        try:
            await decky.emit("progress", {"stage": "正在获取最新版本...", "done": False})
            tag, zip_url = await loop.run_in_executor(None, _get_latest_release)
            latest = int(tag) if tag.isdigit() else 0
            current = await loop.run_in_executor(None, _current_version, game_dir)

            if not force and current >= latest and latest > 0:
                await decky.emit("progress", {"stage": "已是最新版本", "done": True})
                return {"ok": True, "message": f"已是最新版本 ({tag})"}

            # 下载模组 zip
            await decky.emit("progress", {"stage": f"正在下载汉化包 {tag}...", "done": False})
            zip_path = os.path.join(game_dir, f"LimbusLocalize_{tag}.zip")
            try:
                await loop.run_in_executor(None, _download, zip_url, zip_path)
            except Exception as e:  # noqa: BLE001
                await decky.emit("progress", {"stage": "下载失败", "done": True})
                return {"ok": False, "message": f"下载汉化包失败: {e}"}

            # 解压
            await decky.emit("progress", {"stage": "正在解压汉化包...", "done": False})
            try:
                def _do_extract():
                    with zipfile.ZipFile(zip_path) as zf:
                        _safe_extract(zf, game_dir)
                await loop.run_in_executor(None, _do_extract)
            except Exception as e:  # noqa: BLE001
                await decky.emit("progress", {"stage": "解压失败", "done": True})
                return {"ok": False, "message": f"解压失败: {e}"}
            finally:
                try:
                    os.remove(zip_path)
                except OSError:
                    pass

            # 安装字体
            await decky.emit("progress", {"stage": "正在下载字体...", "done": False})
            try:
                await loop.run_in_executor(None, _install_font, game_dir)
            except Exception as e:  # noqa: BLE001
                await decky.emit("progress", {"stage": "字体下载失败", "done": True})
                return {"ok": False, "message": f"字体下载失败: {e}"}

            # 写版本 + 语言配置
            await decky.emit("progress", {"stage": "正在写入配置...", "done": False})
            await loop.run_in_executor(None, _write_version, game_dir, tag)
            await loop.run_in_executor(None, _write_lang_config, game_dir, LANG_DIR_NAME)

            await decky.emit("progress", {"stage": "安装完成", "done": True})
            return {"ok": True, "message": f"汉化安装成功 ({tag})。请在游戏登录页左下角语言按钮选择 LLC_zh-CN。"}
        except Exception as e:  # noqa: BLE001
            _log(f"安装异常: {e}")
            await decky.emit("progress", {"stage": f"安装异常: {e}", "done": True})
            return {"ok": False, "message": f"安装异常: {e}"}

    async def uninstall(self) -> dict:
        """卸载汉化: 删除 LLC_zh-CN, 语言切回英文."""
        await decky.emit("progress", {"stage": "正在定位游戏目录...", "done": False})
        loop = asyncio.get_running_loop()
        game_dir = await loop.run_in_executor(None, find_limbus)
        if not game_dir:
            await decky.emit("progress", {"stage": "未找到游戏目录", "done": True})
            return {"ok": False, "message": "未找到 Limbus Company 安装目录。"}

        lang_dir = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME)
        import shutil
        try:
            def _do_uninstall():
                if os.path.isdir(lang_dir):
                    shutil.rmtree(lang_dir)
                _write_lang_config(game_dir, "EN")
            await loop.run_in_executor(None, _do_uninstall)
            await decky.emit("progress", {"stage": "卸载完成", "done": True})
            return {"ok": True, "message": "汉化已卸载, 语言已切回英文。"}
        except Exception as e:  # noqa: BLE001
            await decky.emit("progress", {"stage": f"卸载异常: {e}", "done": True})
            return {"ok": False, "message": f"卸载异常: {e}"}

    # --- 玻璃窗 (智能 P 键) ---------------------------------------------
    async def get_glasswin_status(self) -> dict:
        """嗅探玻璃窗运行环境: 游戏 / Proton prefix / wine64."""
        loop = asyncio.get_running_loop()

        def _sniff() -> dict:
            steam_root = _find_steam_root()
            game_dir = find_limbus()
            prefix = _proton_prefix(steam_root) if (steam_root and game_dir) else None
            wine = _find_wine(steam_root) if steam_root else None
            target = _glasswin_target_dir(prefix) if prefix else None
            deployed = bool(target and os.path.isdir(target))
            bridge = os.path.join(target, GLASSWIN_BRIDGE) if target else ""
            return {
                "game_dir": game_dir or "",
                "found": game_dir is not None,
                "wine": wine or "",
                "prefix": prefix or "",
                "target": target or "",
                "deployed": deployed,
                "bridge_exists": os.path.exists(bridge),
            }

        return await loop.run_in_executor(None, _sniff)

    async def glasswin_deploy(self) -> dict:
        """把内置的玻璃窗文件复制到游戏 Proton prefix 的 C:\\SmartP."""
        await decky.emit("progress", {"stage": "正在部署玻璃窗...", "done": False})
        loop = asyncio.get_running_loop()

        def _deploy() -> dict:
            import shutil
            steam_root = _find_steam_root()
            game_dir = find_limbus()
            prefix = _proton_prefix(steam_root) if steam_root else None
            if not prefix:
                return {"ok": False, "message": "未找到 Proton prefix，请先运行一次游戏。"}
            src = _glasswin_assets_dir()
            dst = _glasswin_target_dir(prefix)
            os.makedirs(dst, exist_ok=True)
            for name in (GLASSWIN_MANAGER, GLASSWIN_INJECTOR, GLASSWIN_BRIDGE):
                s = os.path.join(src, name)
                d = os.path.join(dst, name)
                if os.path.isfile(s):
                    shutil.copy2(s, d)
            sp_src = os.path.join(src, "plugins", "smart-p")
            sp_dst = os.path.join(dst, "plugins", "smart-p")
            if os.path.isdir(sp_src):
                if os.path.isdir(sp_dst):
                    shutil.rmtree(sp_dst)
                shutil.copytree(sp_src, sp_dst)

            # 修复玻璃窗 HTTPS 证书错误: 导入根 CA 证书到 wine
            cert_err = _import_root_certs(prefix, steam_root)
            msg = f"玻璃窗已部署到 {dst}"
            if cert_err:
                msg += f"；但根证书导入失败: {cert_err}"
            return {"ok": True, "message": msg, "target": dst, "cert_err": cert_err}

        r = await loop.run_in_executor(None, _deploy)
        await decky.emit("progress", {"stage": "部署完成" if r["ok"] else "部署失败", "done": True})
        return r

    async def glasswin_inject(self) -> dict:
        """在 Proton 里用注入.exe 把 SmartP.bridge.dll 注入 LimbusCompany.exe."""
        await decky.emit("progress", {"stage": "正在注入玻璃窗...", "done": False})
        loop = asyncio.get_running_loop()

        def _inject() -> dict:
            import subprocess
            import shutil
            steam_root = _find_steam_root()
            game_dir = find_limbus()
            if not game_dir:
                return {"ok": False, "message": "未找到游戏目录"}
            prefix = _proton_prefix(steam_root)
            wine = _find_wine(steam_root)
            if not prefix:
                return {"ok": False, "message": "未找到 Proton prefix，请先运行一次游戏。"}
            if not wine:
                return {"ok": False, "message": "未找到 Proton/wine64，请确认已安装 Proton。"}

            # 确保文件就位（先部署）
            src = _glasswin_assets_dir()
            dst = _glasswin_target_dir(prefix)
            os.makedirs(dst, exist_ok=True)
            for name in (GLASSWIN_MANAGER, GLASSWIN_INJECTOR, GLASSWIN_BRIDGE):
                s = os.path.join(src, name)
                d = os.path.join(dst, name)
                if os.path.isfile(s) and not os.path.isfile(d):
                    shutil.copy2(s, d)
            sp_src = os.path.join(src, "plugins", "smart-p")
            sp_dst = os.path.join(dst, "plugins", "smart-p")
            if os.path.isdir(sp_src) and not os.path.isdir(sp_dst):
                shutil.copytree(sp_src, sp_dst)

            # 注入前确保根 CA 证书已导入 (修复玻璃窗 HTTPS 证书错误)
            cert_err = _import_root_certs(prefix, steam_root)
            if cert_err:
                _log(f"根证书导入失败: {cert_err}")

            # wine 内的路径: C:\SmartP\...
            inj = f"C:\\{GLASSWIN_DIR_NAME}\\{GLASSWIN_INJECTOR}"
            dll = f"C:\\{GLASSWIN_DIR_NAME}\\{GLASSWIN_BRIDGE}"
            env = os.environ.copy()
            env["WINEPREFIX"] = prefix
            env["WINEARCH"] = "win64"
            env["WINEESYNC"] = "1"
            env["WINEFSYNC"] = "1"
            env["WINEDLLOVERRIDES"] = "winemenubuilder.exe=d"

            cmd = [wine, inj, "LimbusCompany", dll]
            try:
                proc = subprocess.run(
                    cmd, env=env, capture_output=True, text=True, timeout=60
                )
                out = ((proc.stdout or "") + (proc.stderr or "")).strip()
                if proc.returncode != 0:
                    return {
                        "ok": False,
                        "message": f"注入失败 (exit {proc.returncode}): {out[:500]}",
                    }
                return {
                    "ok": True,
                    "message": "玻璃窗注入成功，智能 P 键已启用。",
                    "detail": out[:500],
                }
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "message": f"注入异常: {e}"}

        r = await loop.run_in_executor(None, _inject)
        await decky.emit("progress", {"stage": "注入完成" if r["ok"] else "注入失败", "done": True})
        return r

    async def glasswin_uninject(self) -> dict:
        return {
            "ok": True,
            "message": "玻璃窗随游戏进程注入，重启游戏即可卸载；如需彻底移除文件，删除 prefix 内的 C:\\SmartP。",
        }

    # --- 插件自身更新 (GitHub) ------------------------------------------
    async def check_update(self) -> dict:
        loop = asyncio.get_running_loop()
        try:
            tag, _ = await loop.run_in_executor(None, _self_latest_release)
            latest = tag.lstrip("v")
            current = SELF_VERSION
            return {
                "current": current,
                "latest": latest,
                "has_update": bool(latest) and latest != current,
                "tag": tag,
            }
        except Exception as e:  # noqa: BLE001
            _log(f"检查更新失败: {e}")
            return {"current": SELF_VERSION, "latest": "", "has_update": False, "error": str(e)}

    async def do_update(self) -> dict:
        """下载插件自身最新 zip 到插件目录, 供 Decky 从 ZIP 重装."""
        await decky.emit("progress", {"stage": "正在下载更新...", "done": False})
        loop = asyncio.get_running_loop()
        try:
            tag, zip_url = await loop.run_in_executor(None, _self_latest_release)
            if not zip_url:
                return {"ok": False, "message": "未找到更新 zip 资源"}
            dest = os.path.join(_plugin_dir(), f"limbus-cn-decky-{tag}.zip")
            await loop.run_in_executor(None, _download, zip_url, dest)
            await decky.emit("progress", {"stage": "更新包已下载", "done": True})
            return {
                "ok": True,
                "message": f"已下载 {tag}。请在 Decky 设置 → Install plugin from ZIP 选择：\n{dest}",
            }
        except Exception as e:  # noqa: BLE001
            await decky.emit("progress", {"stage": f"更新失败: {e}", "done": True})
            return {"ok": False, "message": f"更新失败: {e}"}
