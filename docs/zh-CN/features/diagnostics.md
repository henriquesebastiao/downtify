---
icon: lucide/file-text
---

# 导出诊断信息

**Settings → About → 导出诊断信息**会下载一个文本文件，帮助别人找出问题所在：可以给 GitHub issue 里的维护者和其他用户看，也可以交给你求助的 AI 聊天（ChatGPT、Claude、Gemini……）。只有管理员能看到。

## 文件里有什么

- **系统**: Downtify、yt-dlp、Python 和 ffmpeg 的版本，操作系统，是否在 Docker 中运行，内存用量与上限，磁盘剩余空间，Downtify 已运行多久，以及音乐库里有多少首歌。
- **功能**: 哪些集成已开启（slskd、Navidrome、Deemix、AcoustID、通知……）。
- **设置**: 设置页上的全部内容以及通知设置。
- **环境**: Downtify 读取的环境变量（`DOWNTIFY_*`、`POSTGRES_*`、`DATABASE_DIR`、`DOWNLOAD_DIR`……）。
- **最近的日志**: 日志最后约 1 MB，最新的在最下面。

文件名为 `downtify-diagnostics-<date>-<time>.txt`。数据库、收听记录、账户、`cookies.txt`、备份和音乐永远不会包含在内。

## 会移除什么

密码、API 密钥、令牌、Discord 及其他 webhook 链接、机器人令牌、Cookie、签名链接的签名和电子邮件地址都会变成 `<removed>`，设置和日志里都一样。从未设置过的密钥保持为空，这样仍能看出它是否填写过。Downtify 用三种方式检查：按每项设置的名称、按密钥的样子（`api_key=…`、链接中的 `user:password@`、电子邮件地址），以及按你实际保存的密钥值，无论它们出现在哪里。

服务器地址、用户名、文件夹路径以及歌曲、艺人和歌单名称会特意保留：它们往往正是问题的线索。文件是纯文本，发布前你可以删掉任何内容。在任何公开场合发布前请先通读一遍。

## 日志文件

Downtify 还会把日志写入数据文件夹中的 `logs/downtify.log`（Docker 中为 `/data/logs`），最多两个 5 MB 的文件，先删除最旧的，因此重启或崩溃之前的日志也还在。它遵循 `DOWNTIFY_LOG_LEVEL`。如果该文件夹无法写入，Downtify 会继续只向终端输出日志，导出的文件会说明暂无日志。

## 如何使用

- **GitHub issue**: 把文件拖进 issue 的文本框，并写明你做了什么、发生了什么。
- **AI 聊天**: 附上文件（或粘贴其内容），描述问题并询问原因。

另请参阅[故障排除](../troubleshooting.md)。
