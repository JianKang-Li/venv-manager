#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
打包脚本: 将 venv_manager.py 打包为单文件可执行程序 (Windows .exe / macOS / Linux)

用法:
    python build.py

依赖: PyInstaller (缺失时自动 pip 安装)
输出: dist/venv-manager[.exe]
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

APP_NAME = "venv-manager"
ROOT = Path(__file__).resolve().parent
ENTRY = ROOT / "venv_manager.py"
ICON = ROOT / "icons" / "venv-manager.ico"
ICONS_DIR = ROOT / "icons"


def ensure_pyinstaller() -> bool:
    """确认 PyInstaller 可用, 缺失则尝试安装"""
    if shutil.which("pyinstaller"):
        return True
    print("未检测到 PyInstaller, 正在安装...")
    r = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "pyinstaller"],
        timeout=600,
    )
    return r.returncode == 0


def build() -> None:
    if not ENTRY.is_file():
        sys.exit(f"找不到入口文件: {ENTRY}")
    if not ensure_pyinstaller():
        sys.exit("PyInstaller 安装失败, 请手动执行: pip install pyinstaller")

    # 清理旧构建产物
    for d in (ROOT / "build", ROOT / "dist"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
    spec = ROOT / f"{APP_NAME}.spec"
    if spec.exists():
        spec.unlink()

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",          # 单文件
        "--windowed",         # GUI 程序, 不弹控制台 (Windows)
        "--name", APP_NAME,
    ]
    # 打包内嵌图标: exe 文件图标 + 运行时窗口图标
    if ICON.is_file():
        cmd += ["--icon", str(ICON)]
    if ICONS_DIR.is_dir():
        cmd += ["--add-data", f"{ICONS_DIR}{os.pathsep}icons"]
    cmd.append(str(ENTRY))

    print("开始打包...")
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        sys.exit("打包失败, 请查看上方错误信息")

    out = ROOT / "dist" / (APP_NAME + (".exe" if os.name == "nt" else ""))
    print(f"\n打包完成: {out}")


if __name__ == "__main__":
    build()
