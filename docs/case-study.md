# A Windows observation and a portable test

[English guide](../README.md) · [中文指南](../README.zh-CN.md) · [Upstream feature request](https://github.com/openai/codex/issues/68426)

## What happened on one machine

A local investigation on Windows with NTFS and desktop build 26.1209.5187.0 found 21.64 GiB of retained task data after accounting for hard links. About 21.22 GiB lay under `work`. Two tasks held 15.84 GiB, including development environments and large inputs. The investigation preceded this tool. The observation does not establish an update regression or a typical size for any user.

Three lessons informed the scanner's design.

1. **A path count can exaggerate use.** Multiple names can refer to one physical file. The scanner reports both logical lengths and lengths counted once per file identity.
2. **A match needs context.** Two archives and the ordered concatenation of 73 parts had matching SHA-256 digests. A separate check found 5,578 matching file pairs in two extracted dependency trees. The CLI compares individual files. It does not reconstruct downloads, inspect archive contents or decide whether paths must remain independently writable.
3. **Incomplete names are ambiguous.** Two partial files were byte-for-byte prefixes of independently verified complete downloads. Two others still held useful progress. The scanner only counts suffixes. Inspect transfer state and check the intended version before deciding what to retain.

A separately authorized, case-specific migration and manual review avoided about 2.15 GiB of redundant storage. Moving retained files to a second volume also freed space on the first. Moving data alone does not eliminate those bytes. The public scanner performs none of those changes.

## A 41 MiB acceptance test anyone can run

From the extracted repository, run the following with your Python 3.10+ command.

```sh
python -I -B -m unittest discover -s tests -p test_acceptance.py -v
```

The test creates a temporary synthetic workspace, measures it twice, and removes only its own fixtures. No models, network connection or extra disk are needed. The initial state has just the 1 MiB output.

| Final contents | Length by path | Contribution after hard links |
|---|---:|---:|
| Original archive | 16 MiB | 16 MiB |
| Independent copy | 16 MiB | 16 MiB |
| Extra hard link, if supported | 16 MiB | 0 MiB |
| Unfinished transfer | 8 MiB | 8 MiB |
| Deliverable | 1 MiB | 1 MiB |
| **Total** | **57 MiB with the link, 41 MiB without** | **41 MiB** |

The expected growth is 40 MiB. There is one pair with equal contents and one partial-download hint. The test assumes ordinary local storage with reliable file IDs. The numbers describe file lengths, regardless of the number of disk blocks allocated.

## 中文说明

原始观察来自一台使用 NTFS 的 Windows 电脑。21.64 GiB 任务数据里，21.22 GiB 位于工作目录。占比高不代表这些数据都可以删除。只有结合完整文件、下载进度、实际引用和任务状态，才能判断哪些文件值得保留。个案没有证明客户端更新导致了普遍性存储问题。

上面的测试只使用临时生成的数据，测试结束后自行收回。先保存 1 MiB 交付文件，再加入两份各 16 MiB 的独立文件和 8 MiB 续传文件。如果文件系统支持，还会增加一个硬链接。去重后总计应为 41 MiB，净增 40 MiB。无需第二块硬盘、真实科研文件或模型。测试通过只能说明这些用例在该环境中得到了预期结果。
