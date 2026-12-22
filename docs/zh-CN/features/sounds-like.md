---
icon: lucide/audio-waveform
---

# 听起来相似

[AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI) 是一个由你自己运行的免费服务器。它会聆听你的 Navidrome、Jellyfin 或其他媒体服务器中的每首歌，找出哪些歌曲听起来相似，无论它们的流派标签写了什么。把它连接到 Downtify 后，每首歌的菜单都会出现**听起来相似**：由音乐库中与它最接近的歌曲组成的混音，可以播放或保存为播放列表。

它只从你已有的音乐中挑选。要寻找你还没有的歌曲，请使用[相似歌曲](similar.md)。

## 连接 AudioMuse-AI

AudioMuse-AI 需要已经在运行，并完成对音乐库的首次分析。

1. 以管理员身份在 Downtify 中打开**设置 → 应用 → AudioMuse-AI**，开启**使用 AudioMuse-AI**。
2. 在 **AudioMuse-AI 网址**中，输入 Downtify 服务器访问它的地址，例如 `http://audiomuse:8000`。
3. 在 **API 令牌**中，输入 AudioMuse-AI 设置中的令牌。如果那里关闭了登录，请留空。
4. 点击**测试连接**，然后保存。

## 生成混音

打开一首歌的菜单，选择**听起来相似**。混音以这首歌开头，其余歌曲按接近程度排列，最接近的在前。选择 **25**、**50** 或 **100** 首歌，然后播放，或点击**保存为播放列表**。保存的混音是普通的播放列表：可以随意编辑，不会自行变化。

## 须知

- 每个登录的用户都可以生成混音，歌曲来自其账号可以看到的范围。
- AudioMuse-AI 要到下次分析后才认识新歌。在此之前，Downtify 会提示这首歌尚未分析。
- Downtify 按艺人和歌名查找 AudioMuse-AI 给出的歌曲。不在 Downtify 音乐库中的歌曲会被略过，因此混音可能比你要求的短。
- Downtify 只把歌曲的歌名和艺人发送给你自己的 AudioMuse-AI，不会发送到其他任何地方，也不会在那里启动或更改任何内容。

## API

参见 API 参考中的 [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like)。
