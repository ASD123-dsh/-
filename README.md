# 文件编码统一工具

文件编码统一工具是一个使用 Python 编写的 Windows 桌面程序。它可以扫描指定目录，识别文本文件编码，并将安全可转换的文件统一转换为 UTF-8（无 BOM）。

## 功能特点

- 基于 Tkinter 的图形界面，适合在 Windows 上运行，并可通过 PyInstaller 打包
- 支持递归扫描目录，默认排除常见的构建目录和依赖目录
- 支持三种扫描范围：常见代码/文本文件、所有文件、自定义扩展名
- 支持检测 UTF-8、UTF-16、UTF-32 等带 BOM 的文件
- 支持严格 UTF-8 检测、基于 `chardet` 的编码识别，以及常见中文编码的兜底识别
- 支持过滤二进制文件，并保护无法安全判断的文件
- 支持在覆盖文件前创建备份
- 支持通过 PyInstaller 生成单文件 `exe`

## 本地运行

推荐使用项目自带脚本，它会自动创建 `.venv` 虚拟环境并安装运行依赖：

```powershell
.\run.ps1
```

也可以手动运行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## 运行测试

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

## 打包 exe

构建脚本会自动创建虚拟环境、安装构建依赖、运行测试，并通过 PyInstaller 打包：

```powershell
.\build_exe.ps1
```

打包后的可执行文件会生成在 `dist\FileEncodingSwitcher.exe`。

## 项目结构

- `main.py`：程序入口
- `file_encoding_switcher/app.py`：Tkinter 图形界面
- `file_encoding_switcher/encoding_tools.py`：编码检测、扫描与转换逻辑
- `tests/`：核心逻辑测试
- `vendor_tcl/`：打包 Tkinter 程序时使用的 Tcl/Tk 运行数据
- `requirements.txt`：运行依赖
- `requirements-dev.txt`：测试和打包依赖
- `build_exe.ps1`：一键构建 exe 脚本

## 上传 GitHub 前

项目已经配置 `.gitignore`，默认不会提交虚拟环境、测试缓存、构建目录和打包产物。建议提交源码、测试、`vendor_tcl/`、`pyproject.toml`、依赖清单、`run.ps1`、`build_exe.ps1` 和本 README。
