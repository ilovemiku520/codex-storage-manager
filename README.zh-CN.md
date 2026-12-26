# Codex Storage Manager 使用说明

[English](README.md) · [跨平台测试结果](https://github.com/ilovemiku520/codex-storage-manager/actions/workflows/test.yml) · [案例与复现](docs/case-study.md) · [MIT + NO CLAUDE（MITNC-1.0）](LICENSE)

这个独立社区工具用于回答两个问题。哪些本地任务占用空间最多？一次任务结束后，工作目录里多了多少数据？

**默认只读文件元数据。** 工具不删除、移动、上传文件，不修改系统设置，不需要管理员权限。使用 Python 3.10 或更高版本即可。无需安装 Codex，也不要求有第二块硬盘。

## 第一次运行

下载仓库源码并解压，在解压后的目录打开终端。先用下面的命令扫描工具自身，确认环境可用。点号表示当前目录。

**Windows PowerShell**

```powershell
py -3 -I -B codex_storage.py . --layout single
```

**macOS 或 Linux**

```sh
python3 -I -B codex_storage.py . --layout single
```

如果你的 Python 命令叫 `python`，用它替换 `py -3` 或 `python3`。然后把点号改成你电脑上实际存放任务的文件夹路径，并用引号包住路径。省略路径时默认尝试主目录下的 `Documents/Codex`。你的目录可能与此不同。

| 你的目录结构 | 选择参数 | 目录内的例子 |
|---|---|---|
| 先按日期，再按任务分组 | `--layout dated`，默认值 | `2026-01-31/示例/work/` |
| 每个子目录对应一个项目 | `--layout folders` | `示例/outputs/` |
| 已经进入某个任务或任意普通目录 | `--layout single` | `work/`、`outputs/` 或其他文件 |

如果结果几乎都在 `T000`，说明很多文件不符合所选结构。先检查路径层级，再换一种分组方式。扫描会包含隐藏文件。

## 如何找到具体文件

把下方的“实际目录”替换成你的路径，按需调整布局和 Python 命令。

```sh
python -I -B codex_storage.py "实际目录" --layout folders --top 5
python -I -B codex_storage.py "实际目录" --layout folders --duplicates --min-mib 64 --show-paths
```

第一条命令列出最大的五个分组。第二条命令对至少 64 MiB、大小相同且文件标识不同的普通文件计算 SHA-256。未指定阈值时默认为 8 MiB。哈希比对会读取文件内容，大任务运行时建议先只看统计。

默认隐藏文件名和路径。`--show-paths` 会显示任务和重复文件的相对路径，请留在本机查看。`--top 0` 显示全部分组，条数限制不改变总量。

## 如何判断空间增长

选两个未被占用的报告文件名，保存在扫描范围以外。重定向可能覆盖同名文件。第一次扫描后运行你的任务，结束后再执行第二次扫描和比较。

```sh
python -I -B codex_storage.py "实际目录" --layout folders --json > before.json
python -I -B codex_storage.py "实际目录" --layout folders --json > after.json
python -I -B compare_reports.py before.json after.json
```

比较工具只展示汇总变化。报告不包含根目录身份，需自行确保两次扫描目录相同。匿名编号可能随任务增减发生变化。单份报告上限 32 MiB。其他应用也可能在同一时期写入数据，不能单凭差值认定某次更新导致异常。

## 如何理解数字

- **Total** 按文件系统和文件标识对硬链接去重。**Work**、**Outputs**、**Other** 分别统计任务内的工作文件、交付文件和其余内容。共享文件归到扫描首先遇到的路径。无法识别文件标识时可能多算，这类文件不参与哈希比对。
- **Partial** 已经包含在总量中。它只提示 `.part`、`.resume`、`.download` 等后缀。下载可能仍需续传。哈希相同的文件也可能需要独立修改。请保留仍在使用、无法确认用途或缺少备份的文件。
- 文件长度与实际磁盘占用可能不同。压缩、稀疏文件、写时复制、目录外硬链接和附加数据流都会影响结果。不能把统计数字直接当作可释放空间。
- 工具会跳过符号链接、Windows 目录联接、其他重解析点、可识别的离线占位符和特殊文件。根目录或其上级是链接时会拒绝扫描。已经迁移的任务应单独扫描真实目标目录。
- 请选择可信、稳定、本地可用的目录。工具无法识别所有云盘占位符、网络映射、挂载点和并发修改。云盘客户端可能在计算哈希时下载文件。
- 退出码 `0` 表示扫描完成，仍应查看跳过项。`1` 表示有错误或检测到文件变化，结果可能偏小。`2` 表示输入有误。

## Windows 长路径兼容性

如果能列出文件名，打开时却提示“找不到指定的路径”，可以先检查完整路径长度。扫描器在 Windows 本地盘上会自动使用扩展路径。传入平时使用的文件夹路径即可，无需修改系统设置。

在 Windows 上进入仓库根目录，运行下面的可选实验。它不会扫描你的项目。

```powershell
py -3 -I -B examples/windows_long_paths.py
```

实验会创建四个临时文件，用两种路径方式访问它们，再用扫描器核对该目录，结束时清理测试数据。预期结果为 **4 个文件、10 个逻辑字节、0 个错误**，退出码为 0。部分环境下普通路径也会全部成功。详见[中文复现步骤、适用范围和排查方法](docs/windows-long-paths.md#中文说明)。扫描实际目录时，即使总量看起来合理，也请检查跳过项。

## 这份工具的适用范围

最初的调查发生在一台 Windows 电脑上。不同版本、磁盘分区、开发工具和任务类型会产生不同结果。[案例说明](docs/case-study.md) 将实测数据和可复现的合成测试分开。工具没有自动清理、迁移或判断任务是否在运行的功能。

可以按需参考 [Codex 技能](skills/codex-storage/SKILL.md) 和 [全局规则片段](templates/AGENTS.storage.md)。先阅读再选用，不要覆盖原有规则。遇到不同结果，欢迎[提交匿名案例](https://github.com/ilovemiku520/codex-storage-manager/issues/new/choose)。请只提供系统类型、Python 版本、目录布局及汇总数字，避免粘贴原始日志、路径或项目内容。
