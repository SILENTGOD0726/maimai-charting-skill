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
- 普通谱可检查同头分支和扇形的名义时间。扇形几何、分支手标、无星头、伪 EACH、伪 HOLD、注释等记法请交给支持它们的解析器。

| 提示 | 如何复核 |
|---|---|
| hand_overlap、task_pressure | 核对两手持续任务、换手和近区多点操作。 |
| cut_by_E、no_tail_margin | 检查 E 是否截断任务或与尾部同刻。 |
| repeat_or_overlap、zero_transfer、short_transfer | 检查松手重打、前一任务出口与接续余量。 |
| near_tail、hold_tail_contact | 查看滑条尾部或 HOLD 释放附近的输入。 |
| launch_contact、path_launch | 确认同位点按和起滑能否合成一个动作。 |
| path_contact、path_pair | 根据时刻和区域，定位沿途输入与两条轨迹接近的位置。 |

退出码 0 表示完成检查，仍可带提示。1 表示有指定手重叠、E 截断或尾部无余量，此时不导出。2 表示输入、语法、模型或输出失败。200 毫秒阈值用于筛查，不是官方判定时间。正常导出后仍要处理其余提示并在目标编辑器核对。

## 可选几何采样

只传入可信的本地 [MaiMuriDX 源码](https://github.com/Minepig/MaiMuriDX)目录，按对应版本准备依赖。需包含 core.py、slides.py 和 config.json。已验证源码提交为 0ebab7ff6853a159ef6af76d9e3c43b23157bb5e。工具不会自动安装依赖。遇到扇形时，先单独做普通时间轴检查。

轨迹约以每秒 360 个点采样。比较 1080 坐标中的 60、90 像素半径，时间范围从输入前约 258 毫秒到输入后 25 毫秒，HOLD 检查到名义释放之后。报告中的半径和时间范围属于复查用参数。完整感应状态、实际掌形、身体动作和判定队列需要另验。
