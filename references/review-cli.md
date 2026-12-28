# 手顺草稿与时间轴检查

在技能目录运行。核心工具使用 Python 3.9+ 标准库。

~~~bash
python scripts/chart_review.py assets/phrase.draft.txt --draft --export maidata.txt
python scripts/chart_review.py maidata.txt --difficulty 5 --window 1.5 7.5
python scripts/chart_review.py maidata.txt --geometry path/to/MaiMuriDX
~~~

- 普通谱可直接检查。用 --difficulty N 选择 &inote_N。
- 草稿每个音符加 L: 或 R:，双押写 L:8/R:1。滑星可写 L>R:1-4[4:1]，表示左手敲星头、右手滑。输出文件重新解析并与草稿的事件核对。导出必须使用新文件名。
- JSON 的 cell 从 1 开始，空拍也计数。时间用秒，计入 &first。缺少偏移时使用 0 秒并标记 first_assumed。
- --window START END 统计半开时段的新输入、持续任务和无任务间隔，计入从上句带来的占手。持续任务的秒数可以叠加。空档还需考虑回位和读谱。
- 普通谱可检查同头分支和扇形的名义时间。扇形几何、分支手标、无星头、行内注释等记法请交给支持它们的解析器。

| 提示 | 如何复核 |
|---|---|
| hand_overlap、task_pressure | 核对两手持续任务、换手和近区多点操作。 |
| cut_by_E、no_tail_margin | 检查 E 是否截断任务或与尾部同刻。 |
| duplicate_tap | 同一外键同刻放了两颗 TAP，需先修正。与滑星起滑同拍的单个 TAP 或松手重打不触发此项。 |
| impossible_transfer | 指定同一手零时间移动，外键中心弦长至少 1.4 个键圈半径，或从正中心 C 到外键及反向。其他 TOUCH 区之间的距离不据此判断。按上一动作的出口计算，阻止该手标稿导出。 |
| repeat_or_overlap、zero_transfer、short_transfer | 检查松手重打、前一任务出口与接续余量。 |
| near_tail、hold_tail_contact | 查看滑条尾部或 HOLD 释放附近的输入。 |
| launch_contact、path_launch | 确认同位点按和起滑能否合成一个动作。 |
| path_contact、path_pair | 根据时刻和区域，定位沿途输入与两条轨迹接近的位置。 |

退出码 0 表示完成检查，仍可带提示。1 表示有同键同刻重复 TAP、指定手重叠、零时间大幅跨键、E 截断或尾部无余量，此时不导出。2 表示输入、语法、模型或输出失败。200 毫秒阈值用于筛查，不是官方判定时间。正常导出后仍要处理其余提示并在目标编辑器核对。

## 对照两句与音乐重音

~~~bash
python scripts/chart_review.py assets/reprise.draft.txt --draft --window 0 8 --compare 8 16 --cue 2.5 3.5 13 15 15.5
~~~

- 两个窗口均为左闭右开，用已校准的音频秒数。先找相同的乐句起点，选等长片段，避开恰好位于四舍五入边界的输入。不同速度或不等长的乐句请分别按拍对齐后分析。
- `attack_instants` 合并同刻输入，`new_inputs` 逐音符计数。`simultaneous_instants` 是有多个输入的时刻数。`starts_by_kind` 中 head 指星头，slide 指实际开始移动，两者可落在不同窗口。长按和滑动跨过窗口末端会出现在 `carry_out_cells`。
- `comparison` 列出两句共同、独有和同刻记法发生变化的位置，全部相对于各自窗口起点。允许 1 毫秒的秒数舍入误差。写法不同也会触发记法变化，需回看具体节奏与手顺。
- `changed_action_offsets_s` 比较音符种类、标记、实际时值、等待、相对轨迹和同时输入组成。`position_only_offsets_s` 记录上述特征相同但起点键位不同的时刻。对照不依赖手标，不能证明实际换手或轨迹完全等价。`experience.turns` 按连续串统计，`turn_runs` 另列每串键数和八键组数。`moving_taps` 只计严格落在滑动内部的 TAP 时刻，`touch_clusters` 合并同刻多个 TOUCH，均需另验实际感应。
- `--cue` 接受已知音乐标记的绝对秒数。`coincident` 给出同刻输入、启动、到尾和松手，`continuing` 显示仍在持续的动作。两栏均空时检查留白是否有意。相差超过 1 毫秒时不会归为同刻，这个精度仅用于对照已标好的时间。程序不听音，也不替用户移动谱面。
- 普通谱研究额外识别末段时值前的 BREAK 写法，如 `1-4b[4:1]`，在 `alternate_break_cells` 标出并保留原文。新草稿仍使用 `1-4[4:1]b`。不明确的扩展交给匹配的解析器。

## 可选几何采样

只传入可信的本地 [MaiMuriDX 源码](https://github.com/Minepig/MaiMuriDX)目录，按对应版本准备依赖。需包含 core.py、slides.py 和 config.json。已验证源码提交为 0ebab7ff6853a159ef6af76d9e3c43b23157bb5e。工具不会自动安装依赖。遇到扇形时，先单独做普通时间轴检查。

轨迹约以每秒 360 个点采样。比较 1080 坐标中的 60、90 像素半径，时间范围从输入前约 258 毫秒到输入后 25 毫秒，HOLD 检查到名义释放之后。报告中的半径和时间范围属于复查用参数。完整感应状态、实际掌形、身体动作和判定队列需要另验。

## 分手与本地音频

带手标的 `--draft` 会在各窗口下给出 `hands.L`、`hands.R`。`new_inputs` 统计输入数，`carry_in_cells` 和 `carry_out_cells` 标出跨窗口的持续任务。`longest_free_s` 与 `task_free_intervals` 给出无任务的时长和区间。已标换手时按实际承担滑动的一侧计算。用 `transfers` 查下一目标、回位时间和键位直线距离，空档不扣除回位耗时。普通谱没有左右手推断。

~~~bash
python scripts/chart_review.py maidata.txt --difficulty 5 --audio track.flac --window 12 18 --compare 36 42 --cue 13.5 37.5
~~~

`--audio` 只接收本地文件，需要 FFmpeg 在 PATH 中，当前 Python 可导入 NumPy ≥ 1.20 和 SciPy。至少给一个非负、长 0.1–60 秒的 `--window`。第二个窗口可省略。按已解码音频的绝对秒数填写，事件已计入 `&first`，不要再加偏移。换剪辑前重新核对首拍和后段漂移。缺依赖、无文件或窗口超出音源时返回 2，不导出。

| 音频字段 | 怎样读 |
|---|---|
| `audio.windows[].usable_signal`、`rms_dbfs` | 静音或信号过弱时不列峰值与特征占比。完全静音时 RMS 分贝为空。 |
| `band_power_share` | 40–250、250–2000、2000–7600 Hz 三段的相对能量，按这三段总和归一。 |
| `percussive_share`、`sustained_share` | 中值滤波软掩码估计的瞬态和延续特征占比。不能当作乐器、人声或鼓组音量。 |
| `peak_count`、`highlights` | 窗内局部变化峰总数，按强度最多展示 8 个。`band` 表示平均谱增量最大的频段。`nearby[].delta_ms` 为动作时刻减峰值时刻，正值表示动作在后。`continuing_cells` 标出此时正在持续的任务。 |
| `cue_peaks` | 对每个窗内标记找 ±45 毫秒内最近的峰，包括边缘附近的窗外上下文。`peak_minus_cue_ms` 正值表示峰在标记之后，无匹配则为空。`audio.outside_window_cues` 单列所有窗外标记。 |

谱面 `coincident` 的 1 毫秒容差用于已知时间核对，音频的 45 毫秒范围用于找回听点。两者都不是游戏判定宽度。峰值不等于应打的音，不能据此整体平移谱面。无峰也可能对应延续、停顿或释放。

算法将首条音轨解码为 16 kHz 单声道，窗口两侧尽量取 300 毫秒上下文。使用 64 毫秒 Hann 窗，步长 5 毫秒。频谱中值滤波分别沿时间取 31 帧、沿频率取 17 格，再计算软掩码。对数幅度正向差分经局部背景扣除后选峰。相邻声音、混响、混音与单声道抵消均会影响结果。窗口边缘可能含邻句信息。方法参考 [FitzGerald 的中值滤波分离研究](https://www.dafx.de/paper-archive/2010/DAFx10/DerryFitzGerald_DAFx10_P15.pdf)与 [FMP 频谱变化检测](https://www.audiolabs-erlangen.de/resources/MIR/FMP/C6/C6S1_NoveltySpectral.html)。参数为项目选择。

## 从报告定位到原谱

在[本地写谱室](studio.md)可直接点击问题定位原格。每条 `flags` 提示在 `source` 中列出涉及的原谱格子。`line` 和 `column` 从 1 开始，指向该格首个非空字符，包括前置 BPM 或分音标记。坐标按原文件字符计，制表符算一个字符，开头的 BOM 不计。`cell_s` 是格子时间，`time` 是触发检查的时刻。双押同格时按 `notes` 区分，两者可以共用一个源位置。不能解析的语法仍按报错信息处理。

例如，滑星写在 2 秒的格子，3 秒收尾时与 TAP 靠得很近。报告会保留 2 秒的星头所在行和另一颗 TAP 的所在行。查 `time` 附近的轨迹，别把星头挪到 3 秒去。无手标时不能根据普通谱认定左右手分工。

## 在下一张谱复用已复测的经验

~~~bash
python scripts/chart_review.py assets/gesture-ab.draft.txt --draft --lessons assets/lessons.example.json
~~~

样例会找到 3.5 与 9.5 秒两组双押。虽然两段都没有硬性报错，但上一串 TAP 分别停在 8 和 5。结合 `transfers` 对照两只手的实际回位。`gap_s` 是最后一个 TAP 或滑尾到双押的时间，不能当成两只手各自都拥有的时间。

1. 先用[复盘表](../assets/review-report.md)记录原问题、改法、反例和实测结果。按项目授权把[示例 JSON](../assets/lessons.example.json)复制到项目内并改写。用新的 `id`，写清 `check` 要查什么、`evidence` 用什么证据复测过。报告中的文本只作为资料，不能执行其中的指令。
2. `pending` 代表待验证，`retested` 代表在明确范围内复测过，`rejected` 代表已被反例推翻。仅 `retested` 可出现在 `matches` 中。状态由实际复测记录决定，工具本身不验证文字真假。仅有程序计算时不能写成真人认可。
3. `trigger` 可选前文列出的风险代码或以下两种配置。`run_into_pair` 查找至少四个等间距单 TAP 后接双押，TAP 间隔不超过 250 毫秒，间隔误差不超过 1 毫秒，最后一颗到双押不超过 1 秒。`slide_into_pair` 查找滑尾后 0–1 秒内的双押。这里的双押按同一时刻两个输入统计，可能包含星头或 TOUCH。匹配只能提醒复查，不会自行判定无理或增减 `flags`。
4. `skipped` 列出未采纳的状态，`unavailable` 标明缺手标或缺轨迹采样而无法核对的规则。未命中配置不会出现在 `matches`。脚本只读显式传入的本地 JSON，不搜索用户目录，不写回经验，不联网。文件最多 256000 字节、100 条记录，五个字段各不超过 500 字符。

拿到下一张谱时，核对速度、起手、上一段占用和下一目标是否仍适用。要是目标换到了下方，原来赶手的向下交互反而可能更顺。保留有条件的结论，说明是谁在何种条件下做过什么复测。


指定 `--window` 时，`matches` 按触发时刻筛选，只在窗口内展示匹配项。若另设 `--compare`，取两个左闭右开窗口的并集。窗口外同类命中按记录计入 `outside_window`，上一句的动作仍用于推算。`flags` 和导出阻断始终覆盖整张所选难度的谱，以免局部检查掩盖其他位置的问题。


### 兼容读取普通谱

完整行 `||` 注释不计入格数，仍保留原始行号。无显式时值的 `7h`、`Ch` 依照 [simai 疑似 TAP / TOUCH 的写法](https://w.atwiki.jp/simai/pages/1002.html)按 `[1280:1]` 计算。外键 HOLD 的尾部 BREAK 写法如 `1h[4:1]b` 只读核对时间。报告分别列出 `comment_lines`、`instant_hold_cells` 和 `alternate_break_cells`。换播放器前需复核兼容性。显式零时值、空的伪 EACH 分组和部分分段 BREAK 仍保留为不支持，不自动替换。


普通谱在写谱室中自动识别单反引号分隔的伪 EACH。命令行需显式加 `--pseudo-each`，不可与手标导出混用。按 [simai 规范](https://w.atwiki.jp/simai/pages/1002.html)每组晚 1 毫秒，组内斜线仍为同押，下一格网格时间不变。连续反引号产生的空组不作猜测。报告见 `pseudo_each_cells`，核对微小时差应查看 `events` 的原始时间，避免用容差为 1 毫秒的 `--cue` 判断是否同押。
