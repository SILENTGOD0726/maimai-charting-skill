# maimai-charting · 舞萌 DX 写谱助手 v2.4.1

给支持 Agent Skills 的 AI 助手用的中文写谱技能。可以从一段音乐开始设计自制谱，也可以带着已有的 simai / maidata 来改谱、查手顺、研究官谱。

**同样八下，为什么扫过去和交替打会有不同的感觉？** 在随附的六小节练习里，两版都给左手留了 625 毫秒接下一组双押。扫键版的左手已经在 8 号键，交替版却停在 5 号键。决定下一拍能不能放开打的，还有上一句把手送到了哪里。

[试一遍这个例子](references/listening-and-playtest.md) · [查看技能入口](SKILL.md) · [官谱编排案例](references/official-arrangement.md) · [更新日志](CHANGELOG.md)

## v2.4.1 新增了什么

| 想解决的问题 | 现在可以怎么做 |
|---|---|
| 副歌第二遍只会加密 | 对齐两句，在同一时间轴看声音变化、敲击、起滑与释放。先决定哪些声音值得保留，再选动作。 |
| 空拍里到底哪只手能接 | 给草稿标左右手，分别看跨句长按、滑动占用和空档，再查出口到下一键的时间与距离。 |
| 扫键漂亮，落地却总是赶 | 固定拍点，比较两套手顺。记录初见误读、熟悉后的动作负担和下句第一拍，按原因局部修改。 |

## 直接这样用

给助手提供你有权使用的音频或原谱，写清目标难度、音源版本和希望保留的部分。时间标记请注明是音频秒数还是视频进度。

> 用 $maimai-charting 做一张 MASTER 14。先核对 BPM、偏移和段落，挑两首能解决不同问题的官谱作参考。先给整曲体验规划和 8–16 小节样段，让我看主歌怎么收、到副歌怎么打开。

> 这句转圈想保留，但接下来滑星会蹭 TAP。连前后两拍一起查，说明左右手分别在哪里，给改动最小的版本。把模拟警告和还要上机试的地方分开。

> 对比两遍副歌。留住最容易认出来的动作，只给新出现的声部换手感。说明你舍去了哪些音，以及为什么。

新谱通常交付节奏与段落规划、可编辑谱面和验证记录。局部改谱优先提供修改片段和接续说明。只研究时可直接使用[参考卡](assets/reference-card.md)，无需生成新谱。

## 安装

### 使用 Git

如果你的AI工具支持项目级 .agents/skills 目录，在自己的项目根目录执行：

~~~bash
git clone https://github.com/SILENTGOD0726/maimai-charting-skill.git .agents/skills/maimai-charting
~~~

个人级安装，可将仓库放到用户目录下的 .agents/skills/maimai-charting。Windows对应：

~~~text
%USERPROFILE%\.agents\skills\maimai-charting\
~~~

对于采用其他技能目录的工具，按照该平台文档选择位置，例如支持Skills的GitHub Copilot可使用项目的 .github/skills/maimai-charting/。

### 下载 ZIP

1. 在本仓库点击 Code → Download ZIP，解压。
2. 将解压目录改名为 maimai-charting。
3. 把整个目录放入你的AI工具所支持的技能目录。
4. 确认 SKILL.md 直接位于 maimai-charting 文件夹内，同时保留 references、assets、scripts 和 tests。
5. 重新载入技能，或在新聊天中明确说“使用 maimai-charting 技能”。

正确的层级示例：

~~~text
你的项目/
└── .agents/
    └── skills/
        └── maimai-charting/
            ├── SKILL.md
            ├── references/
            ├── assets/
            ├── scripts/
            └── tests/
~~~

不要只复制SKILL.md，也不要把仓库再套进一层同名目录。各平台的发现机制、工具权限和目录约定以其文档为准；本项目不自动安装编辑器或播放器。

## 两分钟试跑

在技能目录执行。基础检查只需 Python 3.9+ 标准库，示例无需音频。

~~~bash
python scripts/chart_review.py assets/gesture-ab.draft.txt --draft --window 0 6 --compare 6 12 --cue 3.5 9.5
~~~

在 JSON 中找到 `comparison`。两段应有 16 个共同输入时刻，任一段独有的时刻均为零。再看 `transfers` 中 3.5 秒和 9.5 秒的左手记录。两次空档相同，起点不同。用下面的命令把带手标的草稿导成普通 simai，目标文件必须尚不存在。

~~~bash
python scripts/chart_review.py assets/gesture-ab.draft.txt --draft --export gesture.txt
python scripts/quick_lint.py gesture.txt
~~~

### 对照自己的音乐

可选功能需要 PATH 中有 FFmpeg，并在同一 Python 环境安装 NumPy ≥ 1.20 和 SciPy。下例的文件名、难度槽和时间换成自己的。先核对音源剪辑和偏移，再选两个等长片段。

~~~bash
python -m pip install "numpy>=1.20" scipy
python scripts/chart_review.py maidata.txt --difficulty 5 --audio track.flac --window 12 18 --compare 36 42 --cue 13.5 37.5
~~~

`audio.windows` 列出音频变化与附近动作。脚本只在本机解码，报告不含音频。检测到的峰值供回听定位，不能自动识别人声、鼓点或正确偏移。未安装可选依赖时去掉 `--audio` 仍可检查谱面。

### 验证范围

- [命令与字段](references/review-cli.md)说明支持的记法、退出码和可选 MaiMuriDX 几何采样。检查完成后仍要看 `flags`。复杂语法请交给匹配的解析器。
- [手顺与判定](references/hand-and-judgement.md)和[试玩记录](assets/review-report.md)用于复查蹭键、撞尾、跨句回位与读谱。工具不自动认证难度或可玩性。
- [八小节复现](references/phrase-lab.md)演示怎样改变同一主题。[六小节对照](references/listening-and-playtest.md)专门比较拍点相同、动作不同的两版。
- 运行 `python -m unittest discover -s tests` 检查脚本。可选依赖缺失会跳过相应测试。几何测试需将 `MAIMURI_SOURCE` 指向可信的本地源码目录并准备其依赖。[行为评估题](evals/evals.json)供人工评阅，单元测试不判定创作质量。

## 资料与版权

优先参考 [Celeca原始Simai规范](https://w.atwiki.jp/simai/pages/1002.html)、[Simai制作手册](https://w.atwiki.jp/simai/pages/27.html)、[Majdata教程](https://github.com/LingFeng-bbben/MajdataView/wiki/怎样写谱？)和可核实的实际谱例。更多研究来源及使用边界见 [参考谱研究](references/reference-study.md)与[工具说明](references/tools-and-sources.md)。

安装规范参考 [Agent Skills](https://agentskills.io/specification)与[GitHub Copilot Skills文档](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills)。

本项目原创说明、模板与脚本采用MIT许可。Simai记谱规范、游戏、音乐、商标和第三方资料仍归各自权利人；仓库不附带版权歌曲、完整官谱或游戏素材。请使用有权使用的素材。
