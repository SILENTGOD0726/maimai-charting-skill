<div align="center">

# maimai-charting · 舞萌 DX 写谱助手

**让玩家下次听到副歌，手就先动起来。**

中文 AI 写谱技能 · simai / maidata · v2.4.1 · MIT 开源

[**立即安装**](#安装)　·　[**试试六小节样谱**](#两分钟试跑)　·　[**看官谱怎么写**](references/official-arrangement.md)　·　[版本更新日志](#版本更新日志)

</div>

戴着耳机听到一串鼓花，你已经在桌上扫了一圈。打开编辑器，最难写的却是紧接着的那一下。**这一圈怎么收，才能让副歌第一拍打得痛快？**

把歌和你最想保留的动作交给 **maimai-charting**。装上这套技能，支持 Agent Skills 的 AI 就能陪你试几种写法。哪只手赶不上？哪一拍留空反而更带劲？挑出你最喜欢的一版，拿着可编辑的 simai 草稿继续打磨。

> **第一次写谱？** 说出你最喜欢的十几秒，先拿一段能改、能试的样谱。
>
> **已经写了半张？** 拿最卡手的一句来，看看能不能只挪几颗音，就保住你最喜欢的转圈。

## 同一串鼓花，你想让玩家怎么打？

试着在桌上比划这八下。两版节奏完全相同，最后都要回到上方，双手一起打响 1 和 8。

| A · 顺着外圈扫一圈 | B · 两手交替向下打 |
|:---:|:---:|
| **① ② ③ ④　⑤ ⑥ ⑦ ⑧** | **① ⑧ ② ⑦ ③ ⑥ ④ ⑤** |
| 右手扫完前四下，左手接着扫回顶部 | 右手和左手一问一答，最后在底部会合 |
| 适合一口气掠过的鼓花 | 适合两个音色轮流回应 |

两版都给左手留了 **625 毫秒**。A 版的左手已经在 8 号键，松开就能再打。B 版的左手还在 5 号键，得从下方赶回去。

舍不得 B 版的问答感？让 AI 把交替改成**从下往上打**，让双手顺势回到 1 和 8，再倒回去检查上一句能不能接进来。交替的味道还在，双押前却少走了一趟回头路。

[查看六小节手顺对照](references/listening-and-playtest.md) · [打开带左右手标注的草稿](assets/gesture-ab.draft.txt)

## 副歌再来一遍，怎么让玩家又熟悉又惊喜？

《幽霊東京》DX MASTER 有两段各三小节的乐句，**18 个输入时刻一一对应**。第二遍却把双星前后的 6 个单点换成了 6 组双 TOUCH。玩家还能跟着熟悉的节奏走，手上的感觉已经变了。

把这个思路借到你的歌里。假如第二遍多了一层和声，就让一只手照旧打出招牌节奏，等和声唱进来，另一只手再加入。要是它还在划星星，也可以让滑尾正好落在和声进来的那一下。

[继续拆解官谱里的复现、爆发与停顿 →](references/official-arrangement.md)

## 从你最想打的那一句开始

[安装技能](#安装)后，把有权使用的音频或谱面交给 AI。挑一句最像你现在想做的事，直接发给它。

**我想把喜欢的歌做成自己的第一张谱**

> 用 $maimai-charting 写一张 MASTER 14。先核对 BPM、偏移和段落，告诉我整首歌最值得把力气留在哪儿。先做副歌前后 8–16 小节，给我能放进编辑器的草稿。

**我想保住这个转圈，可每次滑完都会蹭到 TAP**

> 用 $maimai-charting 连前后两拍一起查。指出哪只手会在什么时候经过那颗 TAP，给我两种尽量少改的方案。保留转圈和副歌第一拍的双押。

**我想让最后一遍副歌更过瘾**

> 用 $maimai-charting 对比两遍副歌，找出音乐里新出现的东西。保留第一次的招牌动作，给我一版靠扫键推进、一版靠停顿蓄力的写法。告诉我各自最值得上机试哪一拍。

想先看看效果？[用自带样谱试跑](#两分钟试跑)，不用准备歌曲。拿到自己的谱后，建议把改动前后连起来打一次。脚本能帮你找到值得复查的位置，最终手感由你来定。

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

## 版本更新日志

按版本从新到旧排列。点击版本名可展开或收起详情，也可[连续阅读全部记录](CHANGELOG.md)。

<details open>
<summary><strong>v2.4.1 · 本地音频对照、左右手回位与试玩反馈 · 2026-12-24</strong></summary>

这次集中解决两个容易误判的问题。音乐里有明显的变化，该用敲击、起滑还是松手来表现？谱面上有空拍，玩家的手能否及时回到下一句？

### 新功能

- `chart_review.py --audio` 可读取本地音频片段，将频段能量、瞬态与延续特征、局部变化峰和谱面动作放在同一时间轴。支持同曲两段对照、指定重音和静音识别。音频窗口超界或解码失败时停止导出。
- 带手标的草稿新增 `window.hands` 和 `second_window.hands`，分左右手列出输入数、空档和跨界持续任务。星头和滑动可分手，普通谱不猜手顺。
- 新增[同拍点手顺练习与试玩方法](references/listening-and-playtest.md)，用 625 毫秒回位例子比较扫键和交替，补充四首歌、五张参考谱的局部观察。加入初见、复打和改后复测记录。

### 兼容与验证

- 保留原命令和基础检查的标准库用法。音频分析另需 FFmpeg、NumPy ≥ 1.20、SciPy。新字段随对应选项出现。
- 新增 8 项自动测试，覆盖跨句占手、换手、同拍手顺、音频定位、静音、越界和失败时不导出。发布环境 58 项通过。六小节样例导出后经 MaiMuriDX 检查，44 个音符，静态及动态报告均为 0 条提示。
- 此次验证包括谱面解析、信号分析和模型检查。未做目标播放器导入、人工听审或真人试玩。

</details>

<details>
<summary><strong>v2.4.0 · 官谱编排研究、乐句复现与重音核对</strong></summary>

- 加入 SEGA 谱师公开说明、八首常规官谱的局部对照与一首作者自述案例，覆盖切分复现、触感变化、滑轨接力、难度分配、扫键与停顿。
- 创作流程从目标玩家和动作体验出发，写明哪些声音交给起滑、收尾、松手或留白，按实际声部变化选择复现方式。
- 时间轴新增 --compare、--cue 和片段持续任务统计。只读研究可识别部分时值前 BREAK 写法，并报告涉及的格子。
- 新增原创八小节练习及回归测试，演示同一主题如何保留拍点、减掉碎音并改变高潮出口。

</details>

<details>
<summary><strong>v2.3.0 · 手顺草稿、simai 导出与轨迹检查</strong></summary>

- 增加带左右手标注的草稿、普通 simai 导出和时间轴，支持星头与滑动换手。
- 复核双手占用、结束余量、滑尾接续和片段空档，可选用 MaiMuriDX 轨迹采样沿途接触。
- 加入合成短句、转圈出口对照和可复现回归测试。记录检查与真人试玩的验证范围。

</details>

<details>
<summary><strong>v2.2.0 · 参考谱研究与同节奏动作对照 · 2026-11-11</strong></summary>

- 新增具体谱例、可迁移方法和对照实验，分别标记作者说明、视频观察、用户提供的转写与设计推断。
- 研究流程增加同曲版本及时间对齐、采样范围、具体玩家反馈与五维案例研究。
- 增加同节奏动作方案的入口、持续占手、出口、候选手顺与下一输入比较；模型结果和几何距离不冒充试玩。
- 扩充参考研究卡、使用说明和行为试用题目；结构检查器未变。
- 研究材料包含局部画面、转写与合成动作实验；未因此证明实际听审、真人试玩或官方质量。新增试用题目为测试设计，不代表已运行通过。

</details>

<details>
<summary><strong>v2.1.0 · 短句设计、玩家反馈与换手复核 · 2026-11-10</strong></summary>

### 创作与迭代

- 新增完整短句方法与规划模板，把入口、发展、转折、出口及下一句准备时间连成上下文。
- 明确镜像可以保留主题；避免把加密、增加轨迹种类或固定技巧轮换当作趣味的充分条件。
- 加强整曲与局部的关系，按用户明确的短段或整曲范围交付，不循环未成立的试片代替整曲。
- 新增枯燥反馈的根因检查和认可基准管理，保留用户认可的结构与风格，按具体问题迭代。
- 记录一次短段未获认可、整曲重编获认可的反馈边界；不把该案例当作单项改动的因果证明或官方水平认证。

### 轨迹与验证说明

- 根据原生Simai定义细化外周弧向说明，要求核对实际轨迹、长度、经过区域与出口，加入具体长/短弧误判案例。
- 强化换手的交接条件与后续目标检查，避免用未经验证的换手解释不自然的配置。
- 补充独立E被部分解析器误读时的适配说明；保留原始交付文件和时刻，不要求所有工具删除E。
- 区分用户主观认可、自动分析、解析、预览与真人试玩；不承诺未定义的官方质量百分比。

### 文档与检查

- 更新SKILL入口、README、参考资料与段落/审查模板，新增四类技能行为试用场景。
- 自带quick_lint.py及其23项回归测试保持原样；本版没有新增音频听辨、几何检测或自动定级功能。
- 行为试用场景用于后续检查，不声称已经完成版本A/B评测或证明创作质量提高。

</details>

<details>
<summary><strong>v2.0.0 · 整曲规划、参考谱研究与结构检查 · 2026-11-10</strong></summary>

### 创作与研究

- 新增整曲段落规划，明确声音取舍、休息/留白/高潮/技术爆发及主题变奏。
- 新增参考谱研究流程，区分全曲结构与局部手法，记录来源、时间坐标和迁移条件。
- 新增连续手顺、滑条沿途感应、特殊启动引导和模型局限的实例。
- 新增段落表、参考卡与逐时刻审查表；按任务读取，简单修改不强制输出整套文档。
- 将验证记录细化为音乐、结构、完整解析/导入、动作/感应、画面、真人六类。
- 重写README，补充安装、功能、示例请求、完整工作流、交付与检查范围。
- 增加两类技能行为试用请求，供版本迭代时比较；结果不作为谱师水平或试玩认证。

### 正确性

- 修正maidata模板和SKILL示例的E位置，覆盖最后滑条名义结束。
- 区分显式等待、BPM、分母、数量和移动秒数，允许零等待，不再因提取数字丢失负号。
- 按顺序检查初始时间定义、相对网格与独立E之后的内容，区分E区TOUCH。
- 为已识别数字增加有限值检查，未知扩展维持警告。
- 扩展回归测试；不把轻量检查器扩展成完整音符、几何、对轴或无理判定器。

</details>

<details>
<summary><strong>v1.0.0 · 首版发布</strong></summary>

首版：simai/maidata草稿、基础设计建议、语法速查及轻量结构检查。

</details>

## 资料与版权

优先参考 [Celeca原始Simai规范](https://w.atwiki.jp/simai/pages/1002.html)、[Simai制作手册](https://w.atwiki.jp/simai/pages/27.html)、[Majdata教程](https://github.com/LingFeng-bbben/MajdataView/wiki/怎样写谱？)和可核实的实际谱例。更多研究来源及使用边界见 [参考谱研究](references/reference-study.md)与[工具说明](references/tools-and-sources.md)。

安装规范参考 [Agent Skills](https://agentskills.io/specification)与[GitHub Copilot Skills文档](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills)。

本项目原创说明、模板与脚本采用MIT许可。Simai记谱规范、游戏、音乐、商标和第三方资料仍归各自权利人；仓库不附带版权歌曲、完整官谱或游戏素材。请使用有权使用的素材。
