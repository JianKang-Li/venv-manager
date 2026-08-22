#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Python 虚拟环境管理器

参考 PyCharm 的"创建虚拟环境"功能, 使用 tkinter 实现:
  - 选择项目目录, 自动扫描其中的虚拟环境
  - 列出虚拟环境的 Python 版本、已安装包数量、是否继承系统包、路径等信息
  - 基于系统中已安装的 Python 解释器一键创建新的虚拟环境

仅依赖 Python 标准库, 运行方式:
    python venv_manager.py
"""

import glob
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import tkinter as tk

if os.name == "nt":
    import ctypes

# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------


# 子进程调用的公共参数
_RUN_KW = dict(capture_output=True, text=True, encoding="utf-8", errors="replace")


def run_hidden(cmd, **kwargs):
    """运行子进程且不弹出控制台窗口 (Windows)"""
    if os.name == "nt":
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
    return subprocess.run(cmd, **kwargs)


def find_pythons() -> list:
    """查找系统中可用的 Python 解释器 (跨平台)"""
    found, seen = [], set()
    # 打包成 exe 后 sys.executable 指向程序自身, 不是解释器, 必须排除以免死循环
    self_exe = str(Path(sys.executable).resolve()).lower() if getattr(sys, "frozen", False) else ""

    def add(path):
        # 排除 Windows 商店别名 (python.exe 的 0 字节 stub)
        if path and path not in seen:
            try:
                if os.name == "nt" and Path(path).stat().st_size == 0:
                    return
            except OSError:
                return
            if Path(path).is_file():
                resolved = str(Path(path).resolve()).lower()
                if self_exe and resolved == self_exe:
                    return
                seen.add(path)
                found.append(path)

    if not frozen:
        add(sys.executable)  # 源码运行时, sys.executable 是有效解释器

    if os.name == "nt":
        # 1) py 启动器: 逐行读取 "路径 注册信息" 格式, 取行首路径; 2) 兜底: where python
        for cmd, take_first in ((["py", "-0p"], True), (["where", "python"], False)):
            try:
                r = run_hidden(cmd, timeout=15, **_RUN_KW)
                if r.returncode == 0:
                    for line in r.stdout.splitlines():
                        stripped = line.strip()
                        if stripped:
                            add(stripped.split()[0] if take_first else stripped)
            except Exception:
                pass
    else:
        # PATH 中的解释器
        for name in ("python3", "python"):
            p = shutil.which(name)
            if p:
                add(p)
        # 2) 常见安装位置 (macOS 官方安装器 / Homebrew / Linux 发行版)
        candidates = [
            "/usr/local/bin/python3",
            "/opt/homebrew/bin/python3",
            "/usr/bin/python3",
            "/usr/local/opt/python/bin/python3.13",
            "/Library/Frameworks/Python.framework/Versions",
        ]
        for c in candidates:
            if c.endswith("Versions"):
                try:
                    for ver_dir in sorted(Path(c).iterdir(), reverse=True):
                        p = ver_dir / "bin" / "python3"
                        if p.is_file():
                            add(str(p))
                except OSError:
                    pass
            else:
                add(c)
        # 3) 遍历 /usr/local/bin 下的 python3.* 符号链接
        try:
            for p in glob.glob("/usr/local/bin/python3.*"):
                add(p)
        except OSError:
            pass
    return found


def python_version(python: str) -> str:
    """获取解释器版本号"""
    try:
        r = run_hidden(
            [python, "-c", "import sys; print('.'.join(map(str, sys.version_info[:3])))"],
            timeout=15, **_RUN_KW,
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    return "?"


def is_venv_dir(path: Path) -> bool:
    """判断目录是否为虚拟环境 (PEP 405 或旧式 virtualenv)"""
    if os.name == "nt":
        markers = (path / "pyvenv.cfg", path / "Scripts" / "python.exe", path / "Scripts" / "pythonw.exe")
    else:
        markers = (path / "pyvenv.cfg", path / "bin" / "python", path / "bin" / "python3")
    return any(m.is_file() for m in markers)


def count_site_packages(site_packages: Path) -> int:
    """统计 site-packages 中的顶层包数量 (近似 pip list 结果)"""
    if not site_packages.is_dir():
        return 0
    names = set()
    try:
        for entry in site_packages.iterdir():
            n = entry.name
            if n.endswith((".dist-info", ".egg-info")):  # 元数据目录 pkg-1.0.dist-info -> pkg
                names.add(n.rsplit("-", 1)[0])
            elif entry.is_dir():  # 其余约定文件 (.txt/.egg-link 等) 不算包
                names.add(n)
            elif n.endswith((".py", ".pth")):
                names.add(Path(n).stem)
            # 其他扩展模块 (.so/.pyd 等) 通过 dist-info 已覆盖, 忽略
    except OSError:
        return 0
    return len(names)


def venv_activate_commands(venv_dir) -> list:
    """返回 [(shell 标签, 激活命令), ...] (按平台)"""
    venv = str(venv_dir).replace("\\", "/")
    if os.name == "nt":
        return [
            ("cmd", f"{venv}/Scripts/activate.bat"),
            ("PowerShell", f"{venv}/Scripts/Activate.ps1"),
        ]
    return [
        ("bash / zsh", f"source {venv}/bin/activate"),
        ("sh (POSIX)", f". {venv}/bin/activate"),
    ]


DEACTIVATE_COMMANDS = [("任意 shell", "deactivate")]  # 激活后通用


def venv_activate_hint(venv_dir) -> str:
    """生成激活虚拟环境的命令提示 (按平台)"""
    lines = []
    for label, cmd in venv_activate_commands(venv_dir):
        lines += [f"{label}:", f"  {cmd}", ""]
    lines.append("激活后命令行前缀会出现 (venv 名称), 输入 deactivate 退出")
    return "\n".join(lines)


def get_venv_info(venv_dir: Path) -> dict:
    """收集虚拟环境的详细信息"""
    info = {
        "name": venv_dir.name,
        "path": str(venv_dir),
        "version": "未知",
        "python": "",
        "system_site": False,
        "packages": 0,
    }

    # 定位解释器并获取版本
    exe = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if exe.is_file():
        info["version"] = python_version(str(exe))
        info["python"] = str(exe)

    # 读取 pyvenv.cfg 作为补充
    cfg = venv_dir / "pyvenv.cfg"
    if cfg.is_file():
        try:
            for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if key == "version" and info["version"] == "未知":
                    info["version"] = value.strip()
                elif key == "include-system-site-packages":
                    info["system_site"] = value.strip().lower() == "true"
        except OSError:
            pass

    # 统计已安装包
    if os.name == "nt":
        info["packages"] = count_site_packages(venv_dir / "Lib" / "site-packages")
    else:
        info["packages"] = sum(
            count_site_packages(Path(sp)) for sp in glob.glob(str(venv_dir / "lib" / "python*" / "site-packages"))
        )
    return info


def scan_venvs(directory: str) -> list:
    """扫描目录下的所有虚拟环境 (仅一层)"""
    root = Path(directory)
    if not root.is_dir():
        return []
    venvs = []
    try:
        for child in root.iterdir():
            if child.is_dir() and is_venv_dir(child):
                venvs.append(child)
    except OSError:
        pass
    return sorted(venvs, key=lambda p: p.name.lower())


# ---------------------------------------------------------------------------
# 主窗口
# ---------------------------------------------------------------------------


class VenvManagerApp(tk.Tk):
    """主窗口"""

    COLUMNS = (
        ("name", "名称", 110),
        ("version", "Python 版本", 110),
        ("packages", "已安装包", 80),
        ("system_site", "系统包", 60),
        ("path", "路径", 420),
    )

    def __init__(self):
        super().__init__()
        self.title("Python 虚拟环境管理器")
        self.geometry("920x560")
        self.minsize(780, 460)
        self._set_window_icon()

        self.current_dir = tk.StringVar(value=os.getcwd())
        self.venv_name = tk.StringVar(value="venv")
        self.python_label = tk.StringVar()
        self.system_site = tk.BooleanVar(value=False)

        self._pythons = []
        self._py_map = {}

        self._build_ui()
        # 异步枚举解释器, 避免阻塞界面
        self.status.config(text="正在查找系统中的 Python 解释器...")
        threading.Thread(target=self._fill_pythons_worker, daemon=True).start()
        self.after(100, self.refresh)  # 启动后自动扫描当前目录

    # ---------------- 界面 ----------------

    def _set_window_icon(self):
        """设置窗口图标 (运行时加载 icons/ 下的 PNG)"""
        icon = Path(__file__).resolve().parent / "icons" / "venv-manager.png"
        try:
            if icon.is_file():
                self.iconphoto(True, tk.PhotoImage(file=str(icon)))
        except Exception:
            pass  # 图标缺失或格式不支持时静默忽略

    def _build_ui(self):
        # 顶部: 目录选择
        top = ttk.Frame(self, padding=(10, 10, 10, 0))
        top.pack(fill="x")
        ttk.Label(top, text="项目目录:").pack(side="left")
        entry = ttk.Entry(top, textvariable=self.current_dir)
        entry.pack(side="left", fill="x", expand=True, padx=6)
        entry.bind("<Return>", lambda e: self.refresh())
        ttk.Button(top, text="浏览...", command=self.choose_dir).pack(side="left")
        self.refresh_btn = ttk.Button(top, text="刷新", command=self.refresh)
        self.refresh_btn.pack(side="left", padx=(6, 0))
        ttk.Button(top, text="重新加载解释器", command=self.reload_pythons).pack(side="left", padx=(6, 0))

        # 中部: 虚拟环境列表
        mid = ttk.Frame(self, padding=10)
        mid.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(mid, columns=[c[0] for c in self.COLUMNS],
                                 show="headings", selectmode="browse")
        for cid, title, width in self.COLUMNS:
            self.tree.heading(cid, text=title)
            self.tree.column(cid, width=width, anchor="w", stretch=(cid == "path"))
        vsb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self.show_venv_detail)

        # 底部: 创建面板
        bottom = ttk.LabelFrame(self, text="创建虚拟环境", padding=10)
        bottom.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Label(bottom, text="名称:").grid(row=0, column=0, sticky="e", padx=(0, 4))
        ttk.Entry(bottom, textvariable=self.venv_name).grid(row=0, column=1, sticky="we")
        ttk.Label(bottom, text="解释器:").grid(row=0, column=2, sticky="e", padx=(12, 4))
        self.python_combo = ttk.Combobox(bottom, textvariable=self.python_label,
                                         state="readonly", width=44)
        self.python_combo.grid(row=0, column=3, sticky="we")
        ttk.Checkbutton(bottom, text="继承系统 site-packages",
                        variable=self.system_site).grid(row=0, column=4, padx=10)
        self.create_btn = ttk.Button(bottom, text="创建", command=self.do_create)
        self.create_btn.grid(row=0, column=5, padx=(6, 0))
        bottom.columnconfigure(1, weight=1)
        bottom.columnconfigure(3, weight=2)

        # 状态栏
        self.status = ttk.Label(self, text="就绪", relief="sunken", anchor="w", padding=(6, 3))
        self.status.pack(fill="x", side="bottom")

    def _fill_pythons_worker(self):
        """后台线程: 查找解释器并获取版本"""
        try:
            labels = [(p, f"Python {python_version(p)}  ({p})") for p in find_pythons()]
        except Exception:
            labels = []
        self.after(0, self._show_pythons, labels)

    def _show_pythons(self, labels):
        self._pythons = [p for p, _ in labels]
        self._py_map = {label: p for p, label in labels}
        values = [label for _, label in labels]
        self.python_combo["values"] = values
        if values:
            self.python_combo.current(0)
            self.status.config(text="就绪")
        else:
            self.status.config(text="未找到 Python 解释器, 请检查安装")

    def reload_pythons(self):
        """手动重新加载解释器列表"""
        self.status.config(text="正在查找系统中的 Python 解释器...")
        self.refresh_btn.config(state="disabled")
        threading.Thread(target=self._fill_pythons_worker, daemon=True).start()

    # ---------------- 动作 ----------------

    def choose_dir(self):
        d = filedialog.askdirectory(initialdir=self.current_dir.get() or os.getcwd(),
                                    title="选择项目目录")
        if d:
            self.current_dir.set(d)
            self.refresh()

    def refresh(self):
        d = self.current_dir.get().strip()
        if not d or not Path(d).is_dir():
            self.status.config(text="目录无效, 请重新选择")
            return
        self._set_busy(True)
        self.status.config(text=f"正在扫描 {d} ...")
        threading.Thread(target=self._scan_worker, args=(d,), daemon=True).start()

    def _scan_worker(self, d):
        try:
            infos = [get_venv_info(p) for p in scan_venvs(d)]
            self.after(0, self._show_results, infos)
        except Exception as exc:
            self.after(0, self._show_error, str(exc))

    def _show_results(self, infos):
        self.tree.delete(*self.tree.get_children())
        for info in infos:
            self.tree.insert("", "end", values=(
                info["name"], info["version"], info["packages"],
                "是" if info["system_site"] else "否", info["path"],
            ))
        self._set_busy(False)
        self.status.config(text=f"共找到 {len(infos)} 个虚拟环境")

    def _show_error(self, msg):
        self._set_busy(False)
        self.status.config(text="扫描失败")
        messagebox.showerror("错误", msg)

    def show_venv_detail(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        values = self.tree.item(sel[0], "values")
        path = Path(values[4])
        info = get_venv_info(path)

        dlg = tk.Toplevel(self)
        dlg.title(f"虚拟环境详情 - {info['name']}")
        dlg.resizable(False, False)
        dlg.transient(self)

        body = ttk.Frame(dlg, padding=12)
        body.pack(fill="both", expand=True)

        rows = [
            ("名称", info["name"]),
            ("路径", info["path"]),
            ("Python 版本", info["version"]),
            ("解释器", info["python"] or "未找到"),
            ("已安装包", str(info["packages"])),
            ("继承系统包", "是" if info["system_site"] else "否"),
        ]
        for i, (label, value) in enumerate(rows):
            ttk.Label(body, text=f"{label}:").grid(
                row=i, column=0, sticky="ne", padx=(0, 8), pady=2)
            ttk.Label(body, text=value, wraplength=420).grid(
                row=i, column=1, sticky="w", pady=2)

        ttk.Separator(body).grid(
            row=len(rows), columnspan=2, sticky="ew", pady=(10, 8))

        def copy_cmd(text, btn):
            """复制启动/退出命令到剪贴板并给出反馈"""
            self.clipboard_clear()
            self.clipboard_append(text)
            btn.config(text="已复制 ✓")
            dlg.after(1500, lambda: btn.config(text="复制"))

        def add_cmd_section(grid_row, title, commands):
            """添加一组命令 (每条带只读输入框和复制按钮)"""
            ttk.Label(body, text=f"{title}:").grid(
                row=grid_row, column=0, sticky="nw", padx=(0, 8))
            frame = ttk.Frame(body)
            frame.grid(row=grid_row, column=1, sticky="w")
            for label, cmd in commands:
                row = ttk.Frame(frame)
                row.pack(fill="x", pady=(0, 6 if label == commands[-1][0] else 3))
                ttk.Label(row, text=label, width=11).pack(side="left")
                # 只读输入框, 方便手动选中或 Ctrl+C
                ent = ttk.Entry(row, width=48)
                ent.insert(0, cmd)
                ent.configure(state="readonly")
                ent.pack(side="left", padx=(0, 6))
                btn = ttk.Button(row, text="复制", width=9)
                btn.configure(command=lambda t=cmd, b=btn: copy_cmd(t, b))
                btn.pack(side="left")

        add_cmd_section(len(rows) + 1, "启动命令", venv_activate_commands(path))
        add_cmd_section(len(rows) + 2, "退出命令", DEACTIVATE_COMMANDS)

        ttk.Button(body, text="关闭", command=dlg.destroy).grid(
            row=len(rows) + 3, columnspan=2, sticky="e", pady=(10, 0))

        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.grab_set()
        dlg.focus_set()

    def do_create(self):
        d = self.current_dir.get().strip()
        name = self.venv_name.get().strip()
        python = self._py_map.get(self.python_label.get()) or ""

        for invalid, tip in (
            (not d or not Path(d).is_dir(), "请先选择有效的项目目录"),
            (not name, "请输入虚拟环境名称"),
            (not python, "请先选择有效的 Python 解释器"),
        ):
            if invalid:
                messagebox.showwarning("提示", tip)
                return
        target = Path(d) / name
        if target.exists():
            if not messagebox.askyesno("确认", f"{target}\n已存在, 继续将更新该环境, 是否继续?"):
                return

        self._set_busy(True)
        self.status.config(text=f"正在创建 {name} ...")
        threading.Thread(target=self._create_worker,
                         args=(d, name, python, self.system_site.get()),
                         daemon=True).start()

    def _create_worker(self, d, name, python, system_site):
        target = Path(d) / name
        # 前置校验: 确保所选解释器真正支持 -m venv (防止误选 exe/无效文件)
        try:
            probe = run_hidden([python, "-c", "import sys; print(sys.version_info[:2])"],
                               timeout=15, **_RUN_KW)
        except Exception:
            probe = None
        if probe is None or probe.returncode != 0:
            self.after(0, self._create_done, False, name,
                       f"所选解释器无效或不可执行:\n{python}", None)
            return

        cmd = [python, "-m", "venv"]
        if system_site:
            cmd.append("--system-site-packages")
        cmd.append(str(target))
        try:
            proc = run_hidden(cmd, timeout=600, **_RUN_KW)
            ok = proc.returncode == 0
            output = (proc.stdout or "") + (proc.stderr or "")
        except Exception as exc:
            ok, output = False, str(exc)
        self.after(0, self._create_done, ok, name, output, target if ok else None)

    def _create_done(self, ok, name, output, target=None):
        self._set_busy(False)
        if ok:
            self.status.config(text=f"虚拟环境 {name} 创建成功")
            msg = f"虚拟环境 {name} 创建成功"
            if target:
                msg += f"\n\n--- 如何启动该虚拟环境 ---\n{venv_activate_hint(target)}"
            messagebox.showinfo("成功", msg)
            self.refresh()
        else:
            self.status.config(text="创建失败")
            messagebox.showerror("失败", f"虚拟环境创建失败:\n{output}")

    # ---------------- 工具 ----------------

    def _set_busy(self, busy):
        state = "disabled" if busy else "normal"
        for w in (self.create_btn, self.refresh_btn):
            w.config(state=state)


class SingleInstance:
    """防止程序被重复启动 (Windows 命名互斥体 / 其他平台锁文件)"""

    def __init__(self, name):
        self.name = name
        self._already = False
        self._mutex = None
        self._lock_file = None
        if os.name == "nt":
            # use_last_error=True 才能通过 get_last_error 取到准确错误码
            self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._mutex = self._kernel32.CreateMutexW(None, False, name)
            if not self._mutex or ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
                self._already = True
        else:
            self._lock_file = Path(tempfile.gettempdir()) / f"{name}.lock"
            try:
                self._fd = os.open(str(self._lock_file),
                                   os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self._fd, str(os.getpid()).encode())
            except OSError:
                self._already = True

    def is_running(self):
        return self._already

    def release(self):
        if os.name == "nt":
            if self._mutex:
                self._kernel32.CloseHandle(self._mutex)  # 句柄归零即销毁, 允许再次启动
                self._mutex = None
        elif self._lock_file:
            try:
                os.close(self._fd)
                self._lock_file.unlink()
            except OSError:
                pass
            self._lock_file = None


def main():
    guard = SingleInstance("venv-manager-single-instance")
    if guard.is_running():
        messagebox.showwarning("提示", "程序已在运行, 请勿重复启动")
        return
    try:
        app = VenvManagerApp()
        app.mainloop()
    finally:
        guard.release()


if __name__ == "__main__":
    main()
