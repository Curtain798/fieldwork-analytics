# Fieldwork Analytics · 自动化分析工具

[English](README.md)

**[PDF Atlas · PDF 自动可视化智能体](pdf-atlas/README.zh-CN.md)** 可以从本地浏览器选择 PDF，自动生成数字图表、作者的推理关系和可点击的原文证据。Windows 用户可双击项目里的 `start-windows.cmd` 启动。

**两个客群的转化率都上升了，为什么整体转化率却从 45% 跌到 21%？** 用六行示例数据，你就可以在本机重现这个问题，从 HTML 报告看结论，再用 SQLite 查回每一组的原始计数。

**想先看成品？** [下载项目 ZIP](https://github.com/Curtain798/fieldwork-analytics/archive/refs/heads/main.zip)，解压后双击 `funnel-audit/demo/report.html`。另外两份示例位于 `seat-risk/demo/report.html` 和 `volume-atlas/examples/report.html`，均可离线打开。

## 第一次运行

下载并解压项目，在包含 `demo.py` 的目录打开终端。安装 Python 3.10 或更高版本后，运行：

```sh
python demo.py
```

双击打开 `build/funnel-audit/report.html`。示例中，回访用户的转化率从 80% 升到 90%，但这组用户占总访问量的比例从 50% 降到 10%。两个客群自身转化率的提升合计贡献了 **+5.33 个百分点**，流量结构变化贡献了 **−29.33 个百分点**，合计正好解释了 **24 个百分点的降幅**。

## 四个工具分别解决什么问题

| 工具 | 适合什么时候用 | 输出 |
| --- | --- | --- |
| [PDF Atlas](pdf-atlas/README.zh-CN.md) | 希望看懂 PDF 中的数字变化和作者给出的解释，并回到原文核实 | 可点击的图表、逻辑关系、页码和单元格证据、CSV 和 JSON |
| [Funnel Audit](funnel-audit/) | 对比两个时期的转化率，调查指标下降来自哪个客群、来自客群表现还是流量结构 | HTML、分组贡献 CSV、可供 Agent 读取的 JSON、SQLite 数据库和复算 SQL |
| [Seat Risk](seat-risk/) | 在指定拒载风险上限下比较订座上限，再看高到场率或高补偿成本如何改变结果 | 每种方案的拒载概率、预期拒载人数、预期净贡献及推荐订座上限 |
| [Volume Atlas](volume-atlas/) | 从单只股票的日线数据探索成交量与涨跌幅、波动幅度的同期关系 | 六价阶、窗内成交量分组、滚动相关系数、热力图及四张 CSV |

## 更换参数或数据

```sh
python demo.py seat-risk --risk-limit 0.005
python demo.py volume-atlas
```

第一条把「至少有一人被拒载」的概率上限设为 0.5%。第二条需要安装 R，在每个窗口内重新计算价格和成交量分位点。仅使用量价工具也可以直接运行 `Rscript volume-atlas/run.R --out build/volume-atlas`。如果 Windows 找不到 `Rscript`，可以在 `python demo.py volume-atlas` 后面加上 `--rscript` 和本机 `Rscript.exe` 的完整路径。

三个示例均为合成数据。替换为自己的 CSV 时，进入对应项目查看必填字段、单位和样本假设。日常使用可以直接本地生成报告。仓库也附有 GitHub Actions 工作流，每次提交或发起拉取请求会测试算法并重建示例。在 Actions 中手动运行时可以修改拒载风险上限，完成后下载 **fieldwork-reports** 获取报告和数据表。
