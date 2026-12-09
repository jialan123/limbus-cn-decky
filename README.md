# 边狱公司汉化 + 玻璃窗（智能 P 键）— Steam Deck Decky 插件

为运行在 SteamOS（ROG Ally 刷 Steam Deck 系统同样适用）上的 **《边狱公司》(Limbus Company)** 提供两件事的 [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) 插件：

1. **零协会汉化**：一键安装 / 更新 / 卸载
2. **玻璃窗（智能 P 键）**：通过 Proton 的 wine64 调用内置注入器，把 `SmartP.bridge.dll` 注入游戏进程，启用「自动选招、拼点与守备」

> 汉化资源由 [零协会 (LocalizeLimbusCompany)](https://github.com/LocalizeLimbusCompany/LocalizeLimbusCompany) 提供；玻璃窗由 SmartP 贡献者提供（MIT，见 `assets/glasswin/玻璃窗-LICENSE`）。本插件仅负责在 Steam Deck 上自动部署与调用，**不修改这些第三方资源本身**。

## 功能

### 汉化
- 自动定位 SteamOS 上的《边狱公司》安装目录（支持多个 Steam 库、SD 卡）
- 一键下载并安装零协会最新汉化包（`.zip`，免 7z 依赖）
- 自动下载并安装汉化所需字体（`ChineseFont.ttf`）
- 自动写入语言配置（`config.json` → `LLC_zh-CN`）
- 显示当前版本 / 最新版本，支持更新、强制重装、一键卸载（切回英文）
- 全程只用 Python 标准库，无额外 Python 依赖

### 玻璃窗（智能 P 键）
- 自动定位游戏 Proton prefix（`compatdata/1973530/pfx`）
- 把内置玻璃窗文件部署到 `prefix/drive_c/SmartP/`
- 用 Proton 的 `wine64` 调用 `注入.exe`，把 `SmartP.bridge.dll` 注入 `LimbusCompany.exe`
- 卸载即重启游戏（注入随进程结束自动移除）

### 更新
- 从 GitHub Release 检查插件自身新版本
- 一键下载最新 zip，再用 Decky「Install plugin from ZIP」完成更新

## 安装

### 方式一：通过 Decky 本地 zip 安装（推荐）

1. 在 [Releases](../../releases) 页面下载最新 `limbus-cn-decky-*.zip`
2. 打开 Steam 的 **Decky Loader** 界面 → 设置（齿轮图标）→ **Install plugin from ZIP file** → 选择刚下载的 zip
3. 安装完成后即可在插件列表看到「边狱公司汉化」

### 方式二：手动放置

把 zip 解压到 Decky 插件目录：

```
~/homebrew/plugins/
```

确保解压后结构为 `~/homebrew/plugins/limbus-cn-decky/plugin.json`（`plugin.json` 在顶层目录内）。

### 方式三：从源码构建

```bash
pnpm install
pnpm run build
# 产出 dist/index.js，配合 plugin.json + main.py 即构成完整插件
```

## 使用

### 汉化
1. 进入 Decky 插件列表 → 打开「边狱公司汉化」→ 「汉化」页
2. 点击「安装汉化」，等待下载完成（汉化包约 6MB + 字体约 23MB）
3. 启动《边狱公司》，在 **登录页左下角** 点击语言按钮，选择 **LLC_zh-CN** 即可启用中文
4. 需要还原时点击「卸载汉化」，语言会切回英文

### 玻璃窗（智能 P 键）
1. 先启动一次《边狱公司》再退出（生成 Proton prefix）
2. 「玻璃窗」页 → 点击「1. 部署玻璃窗文件」
3. 启动游戏后，点「2. 注入智能 P 键」
4. 不需要时重启游戏即可移除；或删除 `prefix/drive_c/SmartP`

### 更新
1. 「更新」页 → 点「检查更新」
2. 有新版本时点「下载更新」，zip 会保存到插件目录
3. 在 Decky 设置 → Install plugin from ZIP 选择该文件完成更新

## 目录结构

```
limbus-cn-decky/
├── plugin.json          # Decky 插件清单
├── main.py              # 后端：定位游戏 / 下载 / 解压 / 汉化安装 / 玻璃窗注入 / 更新
├── dist/
│   └── index.js         # 前端（构建产物）
├── src/
│   └── index.tsx        # 前端源码（汉化 / 玻璃窗 / 更新 三个页签）
├── assets/glasswin/     # 内置玻璃窗文件（随插件 zip 分发）
│   ├── 玻璃窗.exe
│   ├── 注入.exe
│   ├── SmartP.bridge.dll
│   ├── inject-bridge.ps1
│   ├── 玻璃窗-README.md
│   ├── 玻璃窗-LICENSE
│   └── plugins/smart-p/
│       ├── plugin.json
│       └── 玻璃窗.智能P键.exe
├── package.json
├── rollup.config.js
├── tsconfig.json
└── py_modules/          # 预留（本插件无需额外 Python 模块）
```

## 说明

- **AppID**：`1973530`（Limbus Company）
- **下载源（汉化）**：插件优先使用 GitHub 直连（`github.com` / `raw.githubusercontent.com`）获取零协会 release 与字体，这是 Steam Deck 海外网络最稳定的方式；零协会国内下载节点需要验证码，不适合脚本自动下载。
- **玻璃窗注入原理**：玻璃窗本身是 Windows x64 程序，SteamOS 上通过 Proton 的 `wine64` 在游戏同一 prefix 内运行，因此 `注入.exe` 能找到并注入 `LimbusCompany.exe` 进程。
- 卸载汉化只会删除汉化目录 `LimbusCompany_Data/Lang/LLC_zh-CN` 并把语言切回英文，不会触碰游戏本体文件。

## 构建发布（维护者）

```bash
pnpm run build
# 打包 zip（Decky 要求单个顶层目录）
python - <<'EOF'
import zipfile, os
TOP="limbus-cn-decky"
files=["plugin.json","main.py","dist/index.js","py_modules/.keep"]
def walk():
    for r,d,fs in os.walk("assets"):
        for f in fs:
            yield os.path.join(r,f).replace("\\","/")
with zipfile.ZipFile("dist/limbus-cn-decky-0.2.0.zip","w",zipfile.ZIP_DEFLATED) as z:
    for rel in files+list(walk()):
        z.write(rel, f"{TOP}/{rel}")
EOF
```

## 免责声明

本插件为非官方工具，与《边狱公司》官方、Steam 官方、零协会汉化组及玻璃窗开发者均无隶属关系。请仅在你已合法拥有游戏、且遵守相关游戏条款的情况下使用。
