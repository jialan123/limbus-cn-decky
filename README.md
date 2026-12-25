# 边狱公司汉化（Limbus CN）— Steam Deck / SteamOS Decky 插件

为运行 SteamOS（Steam Deck，或刷了 SteamOS / Steam Deck 镜像的 ROG Ally 等掌机）上的 **《边狱公司》(Limbus Company)** 提供零协会汉化的一键安装、更新和卸载。

汉化资源来自 [零协会 (LocalizeLimbusCompany)](https://github.com/LocalizeLimbusCompany/LocalizeLimbusCompany)。本插件只负责在 SteamOS 上定位游戏、下载官方资源并安装，不修改游戏本体。

## 功能

- 自动定位 Steam 库中的《边狱公司》（AppID `1973530`），支持多库、SD 卡和 `libraryfolders.vdf`。
- 一键安装 / 更新 / 强制重装 / 卸载零协会汉化。
- 多源元数据：零协会官方 API、GitHub API、零协会国际 API 自动合并，选最新版本。
- 多路文件下载：GitHub 直连 + 10 个 GitHub 镜像；自动测速、失败换源、每源最多重试 2 次。
- 下载校验：HTTP 状态、HTML 错误页识别、文件魔数、`Content-Length`、SHA-256（元数据提供摘要时）和 ZIP 完整性检查。
- 安全解压：拦截 zip-slip 路径；只解压到游戏目录下的临时暂存区。
- 事务安装：新版本完整校验并准备好字体后才替换旧汉化；失败自动回滚旧版本和语言配置。
- 内置中文字体和 CA 证书包，正常安装不需要额外下载字体，也不依赖系统 CA 配置。
- 插件自身更新：从 GitHub Release 下载新 zip，并给出用 Decky 安装的路径。

## 安装

1. 在 [Releases](../../releases) 下载最新的 `limbus-cn-decky-*.zip`。
2. 打开 Steam 的 **Decky Loader** → 设置（齿轮图标）→ **Install plugin from ZIP**（不同版本可能叫 `Install plugin from ZIP file`）→ 选择刚下载的 zip。
3. 如果插件列表没有立即出现，重启 Decky Loader 或重启 Steam。
4. 在快捷访问菜单打开 **边狱公司汉化**。

> 需要先通过 Steam 安装《边狱公司》，并确认 Decky Loader 可正常使用。插件 zip 已包含构建好的前端 `dist/index.js`，普通用户不需要安装 Node.js 或 Python 依赖。

## 使用

### 汉化

1. 打开插件的「汉化」页签，确认已识别到游戏目录。
2. 点击「安装汉化」或「更新汉化」。页面会显示当前阶段、正在使用的下载源和进度。
3. 安装完成后启动游戏，在登录页左下角点击语言按钮，选择 `LLC_zh-CN`。
4. 如果语言列表没有立即出现，退出游戏后重新进入。

其他按钮：

- **强制重装**：即使本地已是最新版本，也重新下载并覆盖安装。
- **卸载汉化**：删除 `LimbusCompany_Data/Lang/LLC_zh-CN`，并把语言配置切回 `EN`。
- **重新检测游戏**：重新查找游戏目录。

### 下载源

插件顶部可以在三种模式间切换（点击按钮循环切换）：

| 模式 | 元数据 | 汉化包 / 字体 / 更新包 |
|---|---|---|
| **自动（推荐）** | 零协会 API、GitHub API、零协会国际 API 全部尝试 | GitHub 直连 + 全部内置镜像，自动测速后按延迟尝试 |
| **GitHub 直连** | 只查 GitHub API | 只走 `github.com` / `raw.githubusercontent.com` |
| **仅镜像** | 只查零协会官方 / 国际 API | 只走内置 GitHub 镜像，不走 GitHub 直连 |

「自动」适用于开着 VPN、直连、或者只有部分镜像可用的网络：插件先并发探测每个源，按响应速度排序；某个源下载失败、返回 HTML、文件不完整、SHA-256 不匹配或 ZIP 损坏时，会自动换下一个源。

如果 GitHub API 匿名额度用尽，直连模式可能拿不到版本信息；此时切回「自动」即可，零协会 API 仍可提供版本与摘要。

### 插件更新

「更新」页签会检查 GitHub Release。点击「下载更新」后，新 zip 会保存到插件目录，并提示完整路径；随后在 Decky 的 **Install plugin from ZIP** 中选择该文件安装。插件不会在游戏运行时自行替换自身文件。

## 下载与校验流程

### 元数据

并发请求以下来源，解析 `tag_name`、zip asset 名称、大小和 `digest`：

- `https://api.zeroasso.top/v2/get_api/get/repos/LocalizeLimbusCompany/LocalizeLimbusCompany/releases/latest`
- `https://api.github.com/repos/LocalizeLimbusCompany/LocalizeLimbusCompany/releases/latest`
- `https://cdn-api.zeroasso.top/v2/get_api/get/repos/LocalizeLimbusCompany/LocalizeLimbusCompany/releases/latest`

版本按数字比较取最大；同一版本会合并不同来源的 SHA-256 摘要。`tag_name` 必须是安全的版本字符串；无效或格式异常的响应会被忽略。

### 文件镜像

内置 10 个 GitHub 文件代理前缀：

| 镜像 | 前缀 |
|---|---|
| gh-proxy.com | `https://gh-proxy.com/` |
| ghfast.top | `https://ghfast.top/` |
| ghproxy.net | `https://ghproxy.net/` |
| gh.monlor.com | `https://gh.monlor.com/` |
| gh-proxy.org | `https://gh-proxy.org/` |
| edgeone.gh-proxy.org | `https://edgeone.gh-proxy.org/` |
| ghfile.geekertao.top | `https://ghfile.geekertao.top/` |
| ghproxy.monkeyray.net | `https://ghproxy.monkeyray.net/` |
| wget.la | `https://wget.la/` |
| fastgit.cc | `https://fastgit.cc/` |

镜像会直接拼在 GitHub 原始下载地址前面。公共镜像的可用性会随时间和网络环境变化；插件不依赖某一个固定镜像，测速失败的源会排在后面作为兜底，下载时仍会逐个尝试。

### 字体

优先顺序：

1. 暂存区里已有有效字体（`Font/Context/ChineseFont.ttf`，TTF/OTF 魔数且大于 100 KB）；
2. 插件内置 `assets/font/ChineseFont.ttf`；
3. 多源 TTF（GitHub raw、jsDelivr、内置镜像）；
4. 多源 7z 字体包（需要 `py7zr` 或系统 `7z/7za/7zr`）。

发布包自带字体，所以正常安装不会进入第 3、4 步。

### 安装事务

1. 在游戏目录下创建临时工作目录 `.limbus-cn-*`。
2. 多源下载汉化 zip 并校验，解压到暂存区，确认存在 `LimbusCompany_Data/Lang/LLC_zh-CN`。
3. 在暂存区准备字体、写入 `Info/version.json`。
4. 把旧 `LLC_zh-CN` 移到工作目录内的备份，把新目录换入，再写入 `Lang/config.json` 的 `lang` 字段（保留其他字段）。
5. 成功才清理备份和临时目录；任何一步失败都会删除新目录并恢复旧汉化与旧配置。

如果回滚本身也失败（例如磁盘故障），插件会把旧汉化备份保留在隐藏的 `.limbus-cn-*/backup-LLC_zh-CN` 目录，并在错误信息中给出路径，不会把备份一起删除。此时请勿删除该目录，先保留现场。

## 常见问题

**一直下载失败 / 某个源超时**

先确认网络能打开 GitHub 或零协会 API，然后在插件顶部切换下载源后重试。默认「自动」会尝试直连和全部镜像；「仅镜像」适合 GitHub 直连被阻断但代理可用的情况；「GitHub 直连」适合只信任官方域名的网络。公共代理偶尔会限流或返回错误页，插件会自动跳过继续尝试。

**提示“未找到 Limbus Company 安装目录”**

插件会同时检查 Decky 提供的用户目录（`DECKY_USER_HOME` / `DECKY_USER`）、`HOME`、`/home/deck` 以及其他 `/home/*` 用户目录，再读取各 Steam 根目录下的 `steamapps/libraryfolders.vdf`，并扫描 `/run/media`、`/media`、`/mnt` 下挂载的 SD 卡 / 外置盘 Steam 库。即使插件后端以 root 运行（`HOME=/root`）或游戏装在非 `deck` 用户下，也应该能识别。

如果仍提示未找到，确认游戏确实是通过 Steam 安装的，并且游戏目录下存在 `LimbusCompany_Data`（以及 `steamapps/appmanifest_1973530.acf`）。装好游戏或挂载 SD 卡后，点「重新检测游戏」，提示里会显示检查过的用户目录、Steam 根目录和库数量；必要时重启 Decky Loader。目录检测只读本地磁盘，不依赖网络，所以断网时也能显示游戏目录。

**提示 SHA-256 不匹配 / ZIP 文件损坏**

通常是镜像返回了缓存中的旧文件、被篡改的文件或错误页。自动模式会换下一个源；也可以切到「仅镜像」或「GitHub 直连」再试。插件只接受与官方元数据摘要一致的文件（元数据没有摘要时至少要求 ZIP 完整）。

**安装到一半失败，旧汉化还在吗**

在替换旧目录之前失败，旧汉化完全不动。已经换入新目录但写配置失败时，会回滚到旧汉化。若连回滚都失败，按错误信息保留隐藏备份目录并手动恢复。

**卸载后游戏变成英文**

这是预期行为：卸载会把 `config.json` 的 `lang` 设为 `EN`。需要中文时重新安装汉化，然后在游戏登录页选择 `LLC_zh-CN`。

**查看日志**

插件日志以 `[LimbusCN]` 开头，可在 Decky 日志中搜索；SteamOS 上也可尝试 `journalctl -u plugin_loader` 查看插件加载器输出。日志会记录每个源的失败原因、下载成功来源和安装结果。

## 从源码构建

```bash
# 需要 Node.js 20+ 与 pnpm
pnpm install
pnpm run build          # 生成 dist/index.js
python3 build_zip.py    # 生成 limbus-cn-decky-<version>.zip
```

后端只使用 Python 标准库（`urllib`、`zipfile`、`json`、`asyncio` 等），不需要 `pip install`。前端只依赖 Decky Loader 运行时提供的 React / `@decky/ui`。

运行回归测试：

```bash
python3 -m unittest discover -s tests -v
```

测试覆盖：多源元数据选择与摘要合并、模式过滤、候选源排序、短块下载、HTML 错误页、206 部分响应、截断、SHA-256 不匹配、重试与换源、zip-slip、带顶层目录的包结构、成功安装、替换前失败、替换后失败回滚、回滚失败保留备份；以及目录检测（`DECKY_USER_HOME` 优先、非 deck 用户、`libraryfolders.vdf` 中的 SD 卡库、挂载盘额外库、断网时 `get_status` 仍能返回本地目录）。

## 项目结构

```
limbus-cn-decky/
├── main.py                 # 后端：定位、多源下载、校验、字体、事务安装、插件更新
├── plugin.json             # Decky 插件清单
├── package.json            # 前端构建与版本
├── src/index.tsx           # 前端源码：汉化 / 更新页签、下载源切换、进度
├── dist/index.js           # 构建后的前端（随发布包分发）
├── build_zip.py            # 打包并检查必需文件 / 禁止文件
├── assets/
│   ├── cert/cacert.pem     # 内置 CA 证书包
│   └── font/ChineseFont.ttf
├── tests/test_main.py      # 后端回归测试
└── README.md
```

## 版本说明

### 0.3.1

- 修复「检测不到游戏目录」：Steam 根目录改为遍历 Decky 用户目录、`HOME`、pwd 用户目录、`/home/deck` 和 `/home/*`，不再假设当前用户一定是 `deck`。
- 同时读取 `steamapps/libraryfolders.vdf` 与 `config/libraryfolders.vdf`，并额外扫描 `/run/media`、`/media`、`/mnt` 下挂载的 SD 卡 / 外置盘 Steam 库。
- 游戏目录识别支持 `LimbusCompany_Data` 大小写兜底、manifest 缺失时按 common 目录名查找。
- 本地目录检测与最新版本查询解耦：断网或元数据源超时时，游戏目录仍会立即显示；检测失败时前端显示具体原因而不是一直停在「检测中」。

### 0.3.0

- 下载层改为多源元数据 + GitHub 直连 + 10 个镜像，自动测速、失败换源、每源重试。
- 增加阶段/源/百分比进度显示，下载前探测返回类型，拒绝 HTML 和部分响应。
- 增加 SHA-256、`Content-Length`、魔数和 ZIP 完整性校验；解压前检查 zip-slip。
- 安装改为暂存区 + 旧版本备份 + 失败回滚；修复回滚失败时备份被误删的问题。
- 版本文件与语言配置改为先写临时文件再原子替换。
- 保留内置字体与 CA；移除与汉化无关的附加模块，插件只负责汉化和自身更新。

## 许可与声明

本插件代码以 MIT License 发布。零协会汉化资源、字体以及《边狱公司》相关内容的权利归各自作者和权利方所有。本插件为非官方工具，与 Project Moon、Steam、Valve、Decky Loader 或零协会均无隶属关系。使用第三方公共镜像时请自行判断网络环境与风险。
