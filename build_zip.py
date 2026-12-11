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
    "assets/cert/root-certs.reg",
    "assets/font/ChineseFont.ttf",
]


def collect_tree(subdir):
    """递归收集某子目录下全部文件, 返回相对仓库根的 / 分隔路径。"""
    base = os.path.join(ROOT, subdir)
    out = []
    for dirpath, _dirnames, filenames in os.walk(base):
        for fn in filenames:
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, ROOT).replace("\\", "/")
            out.append(rel)
    return out


def main():
    with open(os.path.join(ROOT, "package.json"), encoding="utf-8") as f:
        version = json.load(f)["version"]

    files = INCLUDE + collect_tree("assets/glasswin")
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
        ]:
            assert required in names, f"缺少关键文件: {required}"

    print(f"OK: {out}")
    print(f"    {os.path.getsize(out)} bytes, {len(files)} files")
    print("    验证通过: 含 package.json (type=module)")


if __name__ == "__main__":
    main()
