---
icon: lucide/image
---

# 播放列表封面

Downtify 可以将播放列表自己的封面保存在其 [M3U 文件](m3u-export.md)旁边，让媒体服务器和文件浏览器显示真实封面，而非通用图标。

此功能默认启用。可在 **Settings → Downloads & files → Save playlist cover art** 中关闭。

## 封面文件位置

封面使用与播放列表 M3U **相同的文件名和文件夹**，扩展名改为 `.jpg`：

```
<downloads>/<playlist-name>/<playlist-name>.m3u
<downloads>/<playlist-name>/<playlist-name>.jpg
```

启用 *Organize by artist* 或 *Organize by album* 后，曲目会分散到各艺人文件夹，而 M3U 会移到中央 `Playlists/` 目录（参见[文件整理](file-organization.md)），封面也会与它放在一起：

```
<downloads>/Playlists/<playlist-name>.m3u
<downloads>/Playlists/<playlist-name>.jpg
```

::: info 需要 M3U 文件
如果关闭 **Write M3U playlists**，也不会保存封面：Downtify 会按 M3U 的路径放置图片，没有 M3U 就没有目标位置。当关闭 M3U 写入时，此设置也会隐藏。
:::

## 来源和分辨率

| 来源 | 分辨率 |
|--------|-----------|
| **Spotify** | Spotify 拥有的最大尺寸：Spotify 自己的播放列表和合辑（“Disney Hits”“Chill Mix”“This Is …”）为 1280×1280，尽管其页面只列出 640 或 320。其他播放列表使用其页面提供的最大图片 |
| **YouTube Music** | 始终请求 1200×1200，不受[封面分辨率](download-settings.md#cover-art-resolution)设置影响；该设置只控制单曲封面 |
| **Deezer** | 1200×1200，尽管 Deezer 最多只列出 1000 |

这两个来源的 URL 均返回 JPEG，即使原始封面是 PNG，因此文件始终保存为 `.jpg`。某张图片没有更大尺寸时，使用列出的最大尺寸。

## 下载时机

两种情况下都会在**曲目下载前**获取封面，使文件夹从一开始就呈现播放列表封面；即使媒体服务器在下载过程中扫描，也能看到封面而非空白文件夹：

- **手动下载播放列表**：解析出播放列表名称后立即下载一次，再开始第一首曲目。
- **[播放列表监控](playlist-monitor.md)**：每次确实有新曲目需要下载的扫描任务开始前获取一次。没有新曲目的扫描不会重新获取封面。

已保存的图片绝不会被同一张图片的较小副本替换，例如某次检查时较大尺寸没有响应。服务上的新图片则无论尺寸大小都会替换旧图片。

封面无法解析或下载（例如网络错误或播放列表没有封面）时会记录日志并跳过，不会阻塞或导致下载失败。

## 升级旧图片

旧版 Downtify 保存的图片可能比服务现在提供的要小：明明有 1280，却只有 300 或 320 像素。受监控播放列表的图片会在下次检查时自动跟上。要一次全部处理，请使用**检查封面**或**升级封面**。同样的按钮在三个地方：**设置 → 下载与文件**中**保存播放列表封面**下方；[医生](doctor.md)的**较小的播放列表和专辑封面**部分；以及[维护](maintenance.md)页面的**开始任务**列表，那里总是直接升级。

- **检查封面**列出每张可以更大的图片及其现在和升级后的尺寸，不做任何更改。列表下方的**升级 N 个封面**随后完成升级。
- **升级封面**一次完成查找和替换。

它会查看每个保存了图片的受监控播放列表，以及下载文件夹中每个有 `cover.jpg` 的专辑文件夹。当歌曲内嵌的最大封面更大时，专辑的 `cover.jpg` 会被替换为它；因此在[升级音乐库](library-upgrade.md)为歌曲换上 1200 像素封面后，文件夹图片也会跟上。从现在起，下载和音乐库升级也会自动这样做。[现有音乐文件夹](external-library.md)中的文件夹不会被改动。检查会与其他大型任务轮流进行，**停止**会在两张图片之间结束它。

## Downtify 界面中的显示

通过 Spotify 或 YouTube 播放列表下载且拥有专属封面的播放列表，会在媒体库的网格、播放列表页面、侧边栏和播放器中显示该封面。没有专属封面的播放列表以及在 Library 中创建的播放列表，会使用最多四张不同曲目封面拼成网格：两张时左右排列，三张时左侧为大图、右侧上下排列两张，四张时按 2×2 排列。相同拼图也会保存为手动创建播放列表的 `<playlist-name>.jpg`，与其 M3U 文件放在一起供 Navidrome 使用；添加或移除歌曲时会重新生成封面。

在自建播放列表中选择 **Upload cover**，可使用自定义 JPEG、PNG 或 WebP 图片（最大 10 MiB）。Downtify 会将其转换为 M3U 文件旁的 `.jpg`，并显示在媒体库、播放列表页面和播放器的播放列表上下文中。只有播放列表所有者和管理员可以上传或删除封面。点击 **Remove cover** 会恢复自动生成的曲目封面拼图。

## Navidrome

无需额外配置：Navidrome 会从**旁置图片**解析播放列表封面，也就是与播放列表同目录且文件名一致的图片，正是 Downtify 生成的格式。只要 Navidrome 的音乐目录包含下载目录，下一次扫描就会显示封面。Downtify 不会调用 Navidrome API。参见 [slskd 与 Navidrome](slskd-navidrome.md#navidrome)。

## 清理

在 Library 页面删除播放列表时，其封面会与 M3U 和曲目一并删除。参见[删除播放列表](slskd-navidrome.md#deleting-a-playlist)。
