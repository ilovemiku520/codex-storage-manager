# When Windows can list a file but cannot open it

[中文说明](#中文说明) · [Scanner guide](../README.md) · [Probe source](../examples/windows_long_paths.py)

A directory listing can return a name even if a later operation on the full path fails. An inventory that discards those errors can show a plausible total while missing files. Compare the result with a known set of files before relying on a count.

## Run a four-file check

On Windows, use Python 3.10+ in the repository root. Use `python` in place of `py -3` if needed.

```powershell
py -3 -I -B examples/windows_long_paths.py
```

The probe creates a fresh directory under a local, writable `TEMP` (or `TMP`). It creates files of 1, 2, 3 and 4 bytes using extended paths, checks metadata with Python's `Path.stat()`, opens each file with Win32 `CreateFileW` and compares the bytes read. It then calls the scanner on that directory alone. It cleans up its fixtures on exit. No Codex installation, administrator rights, network access or policy changes are needed. Use `--json` for machine-readable results without filenames.

Here is one run on Windows with NTFS, Python 3.13.2 and `LongPathsEnabled=0`. Lengths count UTF-16 code units in the absolute path, including the drive, separators and filename. They exclude the extended prefix and terminating NUL.

| Length / 路径长度 | Ordinary stat / 元数据 | Ordinary read / 读取 | Extended stat and read / 扩展路径两项 |
|---:|---|---|---|
| 259 | OK | OK | OK |
| 260 | WinError 3 | WinError 3 | OK |
| 261 | WinError 3 | WinError 3 | OK |
| 300 | WinError 3 | WinError 3 | OK |

**Expected scanner result on either policy setting** — 4 files, 10 logical bytes, 0 errors, exit code 0. Ordinary access may succeed for every row on your system. The probe checks that extended access works, the counts match and the scanner exits successfully. A nonzero probe exit means you should check its message before interpreting the result. If the temporary path is too long or goes through a link, use a shorter, trusted local temporary folder for this process.

## What to do with an incomplete scan

1. Read the error and skipped counts. A single inaccessible directory can hide many files. An error count measures failed operations and cannot tell you how many descendants were missed.
2. Check the same synthetic case with the affected tool. `WinError 3` means “path not found” and has other possible causes. A successful extended read of the same file helps isolate a length-related failure.
3. In a scanner, use compatible Unicode APIs and validate local absolute paths before adding `\\?\`. This scanner accepts ordinary local drive paths, rejects linked roots and ancestors, and uses the prefix internally. Avoid blind prefixing of relative, untrusted or network paths. Per-component limits still apply.
4. Report failures separately from intentional exclusions. Mark totals as incomplete when a required entry cannot be inspected. For a public report, share the synthetic lengths, operation, error codes and counts. Leave out local paths, screenshots and project data.

The traditional `MAX_PATH` limit includes the terminating NUL. Modern Windows can lift this limit for many APIs when both the host policy and application support long paths. See [Microsoft's path rules](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation), [CreateFileW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew) and [Python on Windows](https://docs.python.org/3/using/windows.html#removing-the-max-path-limitation).

## Separate check of Codex file operations

The four-file probe above runs independently of Codex. In a separate test we started the Windows desktop build 26.1209.5187.0 bundled app-server (CLI 0.177.4) over stdio with a temporary home. We created ten nested files with distinct names and known contents, from a short control to paths of 247, 248, 259, 260, 261, 280, 320, 512 and 1,024 units. A shared name fragment found all ten. For each file we also checked its name from the root and parent, its directory entry, bytes and length.

| Operation / 操作 | Ordinary / 普通路径 | Extended / 扩展路径 |
|---|---:|---:|
| Codex `fuzzyFileSearch` (individual names) | 10/10 | 10/10 |
| Codex `fs/readDirectory` | 10/10 | 10/10 |
| Codex `fs/readFile` | 10/10 | 10/10 |
| Codex `fs/getMetadata` | 10/10 | 10/10 |
| Python 3.13.2 `Path.rglob` | 6/10 | 10/10 |
| Python 3.13.2 `Path.lstat` and `Path.read_bytes` | 4/10 each | 10/10 each |

These results apply to this fixture and these [app-server](https://developers.openai.com/codex/app-server/) calls. Other builds, desktop UI features, external tools and filesystems may behave differently. No model conversation was involved.

## 中文说明

能列出文件名，仍有可能在读取文件或统计大小时失败。如果程序忽略错误，就会低估总量。可以先用已知大小的临时文件验证。

在 Windows 上进入仓库根目录，用 Python 3.10 或更高版本运行以下命令。也可将 `py -3` 换为 `python`。

```powershell
py -3 -I -B examples/windows_long_paths.py
```

实验在本地可写的 `TEMP` 或 `TMP` 下新建目录，用扩展路径创建大小分别为 1、2、3、4 字节的文件。它比较两种路径下的 `Path.stat()` 和 Win32 `CreateFileW` 读取结果，再用扫描器单独统计该目录，退出时清理样本。无需安装 Codex、联网、管理员权限或修改系统设置。加上 `--json` 可获取不含文件名的结构化结果。

第一张表记录了一次 Windows、NTFS、Python 3.13.2、`LongPathsEnabled=0` 环境下的结果。路径长度按完整绝对路径的 UTF-16 代码单元计算，包含盘符、分隔符和文件名，不计扩展前缀和末尾空字符。普通路径在 259 时可用，另外三项返回错误 3。其他环境可能四项全部成功。

**预期扫描结果为 4 个文件、10 个逻辑字节、0 个错误，退出码为 0。** 退出码非零时请先看提示。若临时目录本身过长或经过目录联接，可为当前进程选用较短、可信的本地临时目录。

### 如何排查漏扫

1. 查看错误数和跳过项。某个目录无法访问时，它下面可能有很多文件。错误次数不能直接换算成遗漏文件数。
2. 在受影响的工具里对照测试同一批合成文件。错误 3 表示找不到路径，可能有多种原因。同一个文件用扩展路径能读到，有助于判断是否与长度有关。
3. 本工具在验证本地绝对路径后，内部使用 `\\?\` 前缀。输入普通本地路径即可。请勿直接把前缀拼到相对路径、不可信路径或网络路径上。单个文件名或目录名仍有长度限制。
4. 区分主动跳过的条目与意外读取失败。必要条目无法检查时，应标明统计不完整。公开反馈只需提供合成路径长度、操作、错误码和数量，请勿附私人路径、截图或项目数据。

传统 `MAX_PATH` 包含末尾空字符。现代 Windows 上，许多接口还取决于系统策略和应用自身的长路径支持。参阅[微软路径限制说明](https://learn.microsoft.com/zh-cn/windows/win32/fileio/maximum-file-path-limitation)和 [Python 的 Windows 说明](https://docs.python.org/zh-cn/3.13/using/windows.html#removing-the-max-path-limitation)。

### Codex 接口的独立验证

第二张表来自另一组实验。我们用独立临时目录启动 Windows 桌面版 26.1209.5187.0 自带的 app-server（CLI 0.177.4），没有启动模型会话。样本包含一个短路径对照文件和九个完整路径长度分别为 247、248、259、260、261、280、320、512、1,024 的文件。文件名各不相同，内容和长度已知。

按共同关键词能搜到全部十个文件。逐项搜索、列举父目录、核对内容和文件大小也全部通过。相同目录下，Python 普通路径递归匹配找到六个，能直接读取四个。结果仅覆盖该版本和这些接口，其他桌面功能、外部工具或文件系统仍须分别验证。
