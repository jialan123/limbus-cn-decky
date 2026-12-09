"""边狱公司汉化 (Limbus CN) — Decky 后端插件.

调用零协会 (LocalizeLimbusCompany) 的官方汉化资源, 为 Steam Deck (SteamOS)
上的《边狱公司》(Limbus Company) 提供一键安装 / 更新 / 卸载汉化.

只用 Python 标准库 (urllib / zipfile / json / asyncio), 无需额外依赖.
"""

import os
import re
import json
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
SELF_VERSION = "0.2.0"

# --- 玻璃窗 (智能 P 键) ---
GLASSWIN_DIR_NAME = "SmartP"
GLASSWIN_MANAGER = "玻璃窗.exe"
GLASSWIN_INJECTOR = "注入.exe"
GLASSWIN_BRIDGE = "SmartP.bridge.dll"
GLASSWIN_PLUGIN = "plugins/smart-p/玻璃窗.智能P键.exe"


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def _log(msg: str) -> None:
    decky.logger.info(f"[LimbusCN] {msg}")


def _http_get(url: str, timeout: int = 60) -> bytes:
    """带 User-Agent 的 GET, 返回 bytes. 失败抛 urllib.error.URLError."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _download(url: str, dest: str, timeout: int = 300) -> None:
    """流式下载 url 到 dest 文件."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = dest + ".part"
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, open(tmp, "wb") as f:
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
    """从游戏 appmanifest 读取 Proton 版本, 拼出 compatdata prefix 路径.

    玻璃窗的二进制要放进游戏对应的 Proton prefix 内, 这样在 wine 环境里
    才能用注入.exe 把 SmartP.bridge.dll 注入 LimbusCompany.exe.
    """
    if not steam_root:
        return None
    acf = os.path.join(steam_root, "steamapps", f"appmanifest_{APP_ID}.acf")
    if not os.path.exists(acf):
        return None
    try:
        with open(acf, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except OSError:
        return None
    # "config" { "protonversion" "proton-9.0-4" }
    m = re.search(r'"protonversion"\s*"([^"]+)"', text)
    proton = m.group(1) if m else "Proton - Experimental"
    prefix_dir = os.path.join(steam_root, "steamapps", "compatdata", APP_ID, "pfx")
    if os.path.isdir(prefix_dir):
        return prefix_dir
    return None


def _find_wine(steam_root: str) -> str | None:
    """查找 Proton 的 wine64 可执行文件."""
    candidates: list[str] = []
    if steam_root:
        compat = os.path.join(steam_root, "steamapps", "common")
        # 常见 Proton 安装位置
        for d in ("Proton - Experimental", "Proton"):
            c = os.path.join(compat, d, "files", "bin", "wine64")
            if os.path.isfile(c):
                candidates.append(c)
    # 系统 wine (若是原生 SteamOS 以外环境)
    import shutil as _shutil
    for name in ("wine64", "wine"):
        p = _shutil.which(name)
        if p:
            candidates.append(p)
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def _glasswin_target_dir(prefix: str) -> str:
    """玻璃窗在 Proton prefix 内的落地目录: {pfx}/drive_c/SmartP."""
    return os.path.join(prefix, "drive_c", GLASSWIN_DIR_NAME)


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


def _install_font(game_dir: str) -> None:
    """下载字体并放到 Font/Context/ChineseFont.ttf."""
    font_dest = os.path.join(game_dir, LANG_ROOT, LANG_DIR_NAME,
                             "Font", "Context", "ChineseFont.ttf")
    if os.path.exists(font_dest):
        _log("字体已存在, 跳过")
        return
    os.makedirs(os.path.dirname(font_dest), exist_ok=True)

    # 首选: 仓库根目录的现成 ttf (23.8MB)
    last_err: Exception | None = None
    for url in (FONT_TTF_URL, FALLBACK_FONT_URL):
        try:
            _log(f"下载字体: {url}")
            _download(url, font_dest)
            # 如果是 7z 格式 (fallback), 无法用 zipfile 解压 —— 这里只支持直连 ttf
            if url.endswith(".7z") and zipfile.is_zipfile(font_dest) is False:
                # 7z 需要外部工具, 移到 .7z 交给后续处理提示
                os.rename(font_dest, font_dest + ".7z")
                os.remove(font_dest + ".7z")
                raise ValueError("fallback 为 7z, 本插件仅支持直连 ttf")
            if os.path.getsize(font_dest) > 100000:
                return
            os.remove(font_dest)
        except Exception as e:  # noqa: BLE001
            last_err = e
            _log(f"字体下载失败 ({url}): {e}")
    raise RuntimeError(f"字体下载失败: {last_err}")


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
            return {"ok": True, "message": f"玻璃窗已部署到 {dst}", "target": dst}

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
