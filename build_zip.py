#!/usr/bin/env python3
"""打包 Decky 插件为可直接安装的 zip。

关键: 必须包含 package.json (type=module), 否则 Decky 会把插件
当成 legacy 模式, 用 eval() 加载 ESM 语法的 dist/index.js 而报错。
"""
import zipfile, os, json, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FOLDER = "limbus-cn-decky"

# 顶层必需文件 (相对仓库根)
INCLUDE = [
    "plugin.json",
    "package.json",   # 关键: 缺失会导致插件无法在前端加载
    "main.py",
    "LICENSE",
    "README.md",
    "dist/index.js",
    "py_modules/.keep",
    "assets/cert/cacert.pem",
    "assets/font/ChineseFont.ttf",
]


def main():
    with open(os.path.join(ROOT, "package.json"), encoding="utf-8") as f:
        package = json.load(f)
        version = package["version"]

    with open(os.path.join(ROOT, "main.py"), encoding="utf-8") as f:
        main_py = f.read()
    if f'SELF_VERSION = "{version}"' not in main_py:
        print("VERSION MISMATCH: main.py SELF_VERSION != package.json")
        sys.exit(1)

    files = list(INCLUDE)
    out = os.path.join(ROOT, f"{FOLDER}-{version}.zip")

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in files:
            full = os.path.join(ROOT, rel)
            if not os.path.isfile(full):
                print("MISSING:", rel)
                sys.exit(1)
            zf.write(full, f"{FOLDER}/{rel}")

    # 验证
    with zipfile.ZipFile(out) as zf:
        names = set(zf.namelist())
        for required in [
            f"{FOLDER}/plugin.json",
            f"{FOLDER}/package.json",
            f"{FOLDER}/main.py",
            f"{FOLDER}/dist/index.js",
            f"{FOLDER}/assets/font/ChineseFont.ttf",
            f"{FOLDER}/assets/cert/cacert.pem",
        ]:
            assert required in names, f"缺少关键文件: {required}"
        forbidden = [
            name for name in names
            if "glasswin" in name.lower()
            or "root-certs" in name.lower()
            or "smartp" in name.lower()
        ]
        assert not forbidden, f"zip 中仍包含已移除的玻璃窗资源: {forbidden}"

    print(f"OK: {out}")
    print(f"    {os.path.getsize(out)} bytes, {len(files)} files")
    print("    验证通过: 含 package.json (type=module)，无玻璃窗资源")


if __name__ == "__main__":
    main()
