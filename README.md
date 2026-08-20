# venv-manager

参考 PyCharm "创建虚拟环境" 功能实现的 Python 虚拟环境管理器, 基于 tkinter, 仅依赖标准库。

## 运行

```bash
python venv_manager.py
```

## 功能

- 选择项目目录 (或直接输入路径回车), 自动扫描其中一层子目录的虚拟环境
- 列表展示每个虚拟环境: 名称、Python 版本、已安装包数量、是否继承系统包、路径
- 双击列表项可查看虚拟环境详细信息
- 自动枚举系统中已安装的 Python 解释器, 下拉选择后一键创建虚拟环境
- 支持勾选 "继承系统 site-packages"
- 可手动 "重新加载解释器" (安装新 Python 后无需重启程序)

## 图标

- `icons/venv-manager.ico` (16~256 多尺寸) 与 `icons/venv-manager.png` 为程序图标, 由纯标准库脚本生成后保留在仓库
- 程序运行时使用 PNG 作为窗口图标; 打包时 ICO 内嵌为 exe 图标

## 打包为可执行文件

使用 PyInstaller 打包为单文件程序 (Windows 下为 `.exe`, 无需安装 Python 即可运行):

```bash
# Windows 一键打包
build.bat

# 或跨平台通用方式
python build.py
```

- 打包脚本会自动检测并安装 PyInstaller
- 产物输出到 `dist/venv-manager.exe` (约 10 MB, 已内置 tkinter)
- 已加 `--windowed`, 运行时不会弹出黑色控制台窗口
- 自动内嵌图标 (exe 文件图标 + 窗口图标)

## 跨平台支持

- **Windows**: 通过 `py -0p` 启动器枚举解释器, 自动过滤 Microsoft Store 的 0 字节 `python.exe` 别名; 创建虚拟环境时隐藏黑色控制台窗口
- **macOS / Linux**: 通过 PATH、`/usr/local/bin`、`/opt/homebrew`、`/Library/Frameworks` 及 `/usr/local/bin/python3.*` 通配符查找解释器
- 虚拟环境识别与包统计同时支持 PEP 405 (`pyvenv.cfg`) 与旧式 virtualenv 布局 (`Scripts/` 与 `bin/`)
- 所有子进程调用均显式指定 UTF-8 编码, 避免中文系统下的乱码
