# PDF Atlas · PDF 自动可视化智能体

[English](README.md) · [两页示例 PDF](examples/quarterly-brief.pdf) · [自动化验证](https://github.com/Curtain798/fieldwork-analytics/actions/workflows/pdf-atlas.yml)

选一份 PDF，就能得到数字图表、作者的推理关系和逐页证据。图上每个数值都能点回原表格单元格或原句。如果原文解释了某个时期的指标变化，程序会核对指标、时期和变化方向，把符合条件的解释与那次变化放在一起。

![季度报告中的营收图和原文证据](examples/preview.png)

**只想先看成品？** 解压项目后直接打开 `pdf-atlas/examples/quarterly-report.zh.html`，无需安装。点击营收图旁的证据链接，可查看数字对应的表格和作者原句。

## 在 Windows 上试第一份 PDF

1. [下载项目 ZIP](https://github.com/Curtain798/fieldwork-analytics/archive/refs/heads/main.zip) 并解压，打开 **pdf-atlas** 文件夹。需要 Python 3.10 或更高版本。
2. 双击 **start-windows.cmd**。首次启动会联网安装读取 PDF 的组件，之后的分析在本机完成。
3. 在打开的浏览器中选择你自己的 PDF，也可以先选 **examples** 文件夹里的 **quarterly-brief.pdf**。看英文报告时也可以把报告界面设为「中文」，原文和引用仍保留英文。
4. 生成报告后点击图表中的证据链接查看原文，可分别下载 HTML 报告、数字 CSV 和完整证据 JSON。

如果浏览器没有自动打开，终端会显示本地地址 `http://127.0.0.1:8765`。网页一次处理一份文件，单份上限 32 MiB，默认分析前 100 页，可调至 1,000 页。命令行默认分析全部页面。关闭终端即可停止本地服务。报告包含原文摘录，分享时可以先打开查看。

## 示例怎样解释一个数字

第一页的营收表以**千美元**为单位，三季原始数值分别是 **120、150、132**。图上换算为 **120,000、150,000、132,000 美元**。第二季增加了 **30,000 美元**。报告把前后两个单元格和作者提到「第二季需求回升」的原句放在一起：表格能够验证涨幅，原因是作者对这次涨幅的解释。订单量单独制图，第二页中文段落中的投诉率也能按年度作图。

## 命令行

在解压目录的 **pdf-atlas** 文件夹中运行。macOS 或 Linux 用户也可以在 Python 虚拟环境中执行。

```sh
python -m pip install .
python -m pdfatlas serve --open
python -m pdfatlas "我的报告.pdf" --out build/my-report --language zh
```

打开输出目录下的 **report.html** 看图，**numbers.csv** 可用 Excel 打开，**evidence.json** 适合进一步用 Python、R 或其他 Agent 分析。JSON 保留页码、行号、表格单元格、原句、单位、读取方式和文件指纹。遇到有明确编号章节的定性文档，还可以通过报告大纲跳回标题所在行。

| 遇到的情况 | 用法 |
| --- | --- |
| 中文或中英文扫描件 | 安装 Tesseract 及简体中文、英文语言包，运行 `tesseract --list-langs` 确认有 `chi_sim` 和 `eng`。在网页填写 `chi_sim+eng`，或在命令行加 `--ocr-lang chi_sim+eng`。 |
| 有打开密码的 PDF | 在本地网页输入密码，或在命令行加 `--ask-password`，按提示输入。 |
| 很长的文档 | 可以先加 `--max-pages 20` 分析前 20 页。报告会标明分析范围。 |
| 只看原生文字层 | 加 `--ocr off`；需要逐页额外尝试图像识别时用 `--ocr always`。 |

普通文字 PDF 无需 OCR。数字单位冲突、样本不足或表格列无法可靠对应时，程序会保留能提取的证据。对于只有曲线图片的旧报告、手写表格或复杂合并单元格，可能只得到部分文字；应结合原 PDF 核实。文本逻辑识别面向中英文的显式表述，图中“原因”代表原作者的解释。

对于能从单元格边界确认的两层表头，报告保留上级标题和具体列名的引用。对于排列清楚的扫描表格，表头和数据词的 OCR 置信度都达到 85/100，且行列通过完整性检查时，才尝试按列绘图。

[Tesseract 安装说明](https://tesseract-ocr.github.io/tessdoc/Installation.html) · [项目许可证](../LICENSE)
