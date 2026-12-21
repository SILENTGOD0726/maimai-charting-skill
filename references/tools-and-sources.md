# 工具、来源与证据

## 基础来源

- [Celeca原生Simai规范](https://w.atwiki.jp/simai/pages/1002.html)：语法主要依据，扩展与目标引擎支持另验。
- [Majdata写谱教程](https://github.com/LingFeng-bbben/MajdataView/wiki/怎样写谱？)：制作实践；注意年代和实际版本。
- [Agent Skills规范](https://agentskills.io/specification)：技能入口与资源组织。
- [GitHub Copilot安装文档](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills)：对应平台安装方式。

参考谱与视频来源见[研究方法](reference-study.md)。社区教程和逆向模型不是SEGA公开内部判定规范；先确认其版本和适用范围。

## 工具角色

| 工具 | 适合做什么 | 注意 |
|---|---|---|
| 自带quick_lint.py | 基础结构、已识别时值和时间指令顺序 | 不完整解析，不计算长音尾覆盖 |
| [lcebot/maidata-parser](https://github.com/lcebot/maidata-parser) | 解析、转ma2及该项目实现的检查 | 原生高级用法与目标引擎支持需核对 |
| [simai-sharp-ts](https://github.com/Shikochin/simai-sharp-ts) | 解析与序列化、工程性往返检查 | 往返一致不等于音乐或手感正确 |
| [MaiMuriDX](https://github.com/Minepig/MaiMuriDX) | 特定预设动作与判定模型下的静态/动态风险筛查 | 留存代码版本与实际配置，不代表完整人体动作 |
| 目标编辑器/播放器 | 真实导入、画面、速度、时序和遮挡 | 自动播放不等于真人试玩 |
| 实际玩家/手元 | 身体动作、读谱、体力及主观体验 | 记录玩家、平台/版本、片段和反馈 |

这些工具均为可选项，不自动下载或安装。无法运行时标为未执行；不编造输出、版本或成功状态。不要强制用不支持某项语法的工具证明格式非法。

## 分开记录六类证据

1. 音乐与时间：实际听辨和核对的声部、拍点、偏移、落点；自动分析结果与人工确认分开。
2. 结构快检：文件结构、支持的时值形式与顺序。零错误可能仍有警告或未知语法。
3. 完整解析/目标导入：记录工具、版本、文件和结果；跨引擎不自动外推。
4. 连续动作与感应：记录上下文、两手候选方案、检测模型与参数、关联区域及人工解释。
5. 视觉预览：实际观察的位置、速度、遮挡与启动引导。抽帧仅证明抽到的位置。
6. 真人试玩：玩家、平台、具体反馈及修改后复验；模拟器自动输入与实际玩家分开。

补充工具遇到格式不兼容时，先确认原生规则，使用不改变谱意的适配副本并记录差异；不为通过检测删改原谱。某些解析器会把独立E误作TOUCH，遇到时仅在适配副本移除已确认的结束标记，保持时间不变，保留交付文件的E；不能对所有工具无条件删除E。

主观反馈单独记录版本与原话范围，不能把认可原因的推断当成实验结果，也不由“这版可以”推定听审、试玩和等级全部通过。

每项写“已执行、结果、剩余问题”或“未执行及原因”。引用其他聊天结论时不冒充本次重新验证。没有条件完成其中一项，不妨碍完成已授权且可执行的部分，但交付标签保持准确。

## 快检命令

在技能根目录运行：

~~~bash
python scripts/quick_lint.py path/to/maidata.txt
python scripts/chart_review.py path/to/maidata.txt
python -m unittest discover -s tests -v
~~~

`quick_lint.py` 的退出码 0 表示没有 ERROR，仍可能有 WARN。1 表示有 ERROR，2 表示输入无法读取。未知时值给 WARN。时间轴工具遇到不支持的记法会停止，另见[用法与退出码](review-cli.md)。带注释的源文件交给支持该格式的解析器，或用确认不改变谱意的导出副本检查。

## 最小实现

优先已有工具和标准库，不为几个规则创建完整解析器。Ponytail是可配合的独立技能，不是本技能运行依赖。参数调整要有明确校准依据，不能为清空报告而放宽手掌半径或判定模型。
