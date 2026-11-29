# DATASETS

本文件是仓库里关于预训练语料的唯一文档。数据本身不进 git，下面的“存放位置”指向服务器上的目录；逐文件的清单和 sha256 在每个数据集目录的 `MANIFEST.tsv` 里（下载结束时生成）。

## 存放位置

服务器（昇腾 Pod）的 DPC 共享存储：

| 用途 | 路径 |
| --- | --- |
| 数据根目录 | `/opt/dpcvol/models/hello-llm-data/raw/` |
| 单个数据集 | `raw/<名称>/`，目录结构和文件名与 Hugging Face 仓库一致 |
| 文件清单 | `raw/<名称>/MANIFEST.tsv`：状态、字节数、sha256、路径 |
| 下载元数据 | `raw/<名称>/_manifest.json`：仓库、版本、筛选规则、逐文件大小与 sha256 |
| 下载结果 | `raw/<名称>/_download_summary.json`（下载结束时生成） |
| 实时进度 | `raw/<名称>/_download_status.json`（每 2 秒更新） |
| 日志 | `/opt/dpcvol/models/hello-llm-data/logs/<名称>.log` |

约定：数据集的内容只通过“换版本重新下载”来改变，不原地修改已下载的文件。要换版本，就改本文件里对应的条目，并在新目录重新下载。

## 下载与校验方式

工具是 `tools/download_dataset.py`，由 `tools/start_downloads.sh` 启动，每个数据集一个独立进程，互不影响。文件大小符合后才会改成正式文件名；随后按清单里公布的 sha256 逐个校验，不一致就删掉重下。校验要读回文件，和下载抢这个 Pod 的 CPU 配额（22 核），所以某个数据集的下载全部结束后才开始校验。

字节来源有两种：

- **hf**：Hugging Face 的镜像站 `hf-mirror.com`（服务器连不上 huggingface.co）。服务器对这个镜像站的并发超过约 24 路会被限流，所以两个 hf 任务共用 24 路的额度：都在跑时各用 12 路，只剩一个时用 24 路。实测 24 路时约 217 MB/s。
- **ms**：ModelScope 上的同名仓库，国内速度快，总速度在约 0.7 GB/s 封顶（约 48 路就到顶）。`fineweb-2` 用 40 路。使用前下载器会把 ModelScope 的文件清单和 HF 的清单逐文件比对（大小和 sha256），有任何不一致就拒绝下载；比对所用的 HF 版本记在下文“版本与筛选规则”里。

## 数据集一览

2026-11-29 开始下载。

| # | 名称 | 领域 | HF 仓库 | 下载范围 | 文件数 | 字节数 | 字节来源 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `fineweb` | 英文通用 | `HuggingFaceFW/fineweb` | `sample/350BT/` 全部 | 510 | 1,061,360,917,731 | hf |
| 2 | `fineweb-2` | 中文通用 | `HuggingFaceFW/fineweb-2` | `data/cmn_Hani/train/` 全部 | 370 | 1,621,984,299,196 | ms |
| 3 | `codeparrot-github-code-clean` | 代码 | `codeparrot/github-code-clean` | 全部 | 880 | 313,663,761,086 | hf |
| 4 | `finemath` | 数学 | `HuggingFaceTB/finemath` | `finemath-3plus/` 全部 | 128 | 65,039,196,945 | ms |
| 5 | `finepdfs-en` | 英文科学/专业文献 | `HuggingFaceFW/finepdfs` | `data/eng_Latn/train/` 随机抽 8 个分片 | 8 | 38,775,618,644 | ms |
| 6 | `finepdfs-zh` | 中文科学/专业文献 | `HuggingFaceFW/finepdfs` | `data/cmn_Hani/train/` 全部 | 17 | 54,576,926,419 | ms |
| | 合计 | | | | 1,913 | 3,155,400,720,021 | |

许可证以各数据集的 Hugging Face 卡片为准。已核对：`fineweb-2`、`finepdfs`、`finemath` 标注为 ODC-By，`github-code-clean` 标注为 Apache-2.0。

## 版本与筛选规则

| 名称 | HF 版本（commit） | 说明 |
| --- | --- | --- |
| `fineweb` | `9bb295ddab0e05d785b879661af7260fed5140fc` | |
| `fineweb-2` | `af9c13333eb981300149d5ca60a8e9d659b276b9` | ModelScope 副本经逐文件比对与该版本一致。`test` 划分（1 个文件）未下载。 |
| `codeparrot-github-code-clean` | `c48d40f9e70f0196f8236901ee35807f7d6c44c0` | |
| `finemath` | `e92b25a616738fe95dc186b64dfb19f9c8525594` | ModelScope 副本经逐文件比对与该版本一致。 |
| `finepdfs-en` | `220bac3acbf07789502c621d2d33952f51ac7f86` | 从 `data/eng_Latn/train/` 的 579 个分片中随机抽 8 个，见下。ModelScope 副本经逐文件比对与该版本一致。 |
| `finepdfs-zh` | `220bac3acbf07789502c621d2d33952f51ac7f86` | ModelScope 副本经逐文件比对与该版本一致。`test` 划分（1 个文件）未下载。 |

`finepdfs-en` 的抽样规则：把 579 个 train 分片按路径排序，用 `random.Random(20261129).sample(files, 8)` 无放回抽 8 个（Python 3.11.4）。抽中的文件：

```
data/eng_Latn/train/000_00023.parquet
data/eng_Latn/train/000_00046.parquet
data/eng_Latn/train/001_00060.parquet
data/eng_Latn/train/001_00062.parquet
data/eng_Latn/train/003_00002.parquet
data/eng_Latn/train/003_00013.parquet
data/eng_Latn/train/004_00004.parquet
data/eng_Latn/train/004_00035.parquet
```

## 各数据集说明

- **`fineweb`**：FineWeb 的 `sample/350BT`，英文网页文本，parquet 分片名为 `000_00000.parquet` 到 `016_00029.parquet`。只从 `hf` 来源下载，不能换成 ModelScope 的副本：`swift/fineweb` 的同名 510 个分片是 FineWeb v1.3.0（2025-01-31）之前的版本，文档和顺序与 HF 一致，但每个分片多出约 310 到 445 行（199 个分片合计多 0.036%）。抽查第 0 片前 2 万行，多出来的 7 行全部来自 Torstar 旗下的域名（`thestar.com`、`thespec.com`、`mykawartha.com` 等），这些正是 FineWeb 在 v1.3.0 里因下架通知移除的内容。
- **`fineweb-2`**：FineWeb2 的简体中文（`cmn_Hani`）train 划分，分片名形如 `000_00000.parquet`、`001_00025.parquet`，前缀是 Common Crawl 批次。
- **`codeparrot-github-code-clean`**：CodeParrot 的 GitHub 代码数据集清洗版，32 种语言、约 1.15 亿个文件，每行一个文件，带 `language`、`license`、`size` 等列。数据来自 Google BigQuery 的 GitHub 快照，仓库最后更新时间在 2022 年前后，比 StarCoderData、The Stack 旧。许可证是混合的，只保留宽松许可证需要在预处理时按 `license` 列筛选。
- **`finemath`**：FineMath 的 `finemath-3plus`，数学网页文本。
- **`finepdfs-en` / `finepdfs-zh`**：FinePDFs 从 PDF 提取的文本，`en` 是英文抽样子集，`zh` 是简体中文 train 划分。

## 查看进度

看板由 `tools/dashboard.py` 生成，随 `tools/start_downloads.sh` 一起启动：每 10 秒重写 Notebook 工作目录下的 `dashboard.html`（服务器上是 `/home/naie/work/dashboard.html`），显示每个数据集的进度、速度、预计剩余时间、状态和最近日志。

在校园网内打开：登录 ModelMate 平台，进入这个 Notebook 的 JupyterLab，在左侧文件列表里双击 `dashboard.html`。页面每 10 秒自动刷新。

## 中断与恢复

- **恢复或重新开始**：再执行一次 `bash tools/start_downloads.sh`。还在运行的和已经完成的任务会被跳过，其余任务从 `.part` 文件续传。
- **停止某个任务**：`kill -- -$(cat /opt/dpcvol/models/hello-llm-data/run/<名称>.pid)`，这会结束该任务的整个进程组。
- 每个任务外面有一层守护循环：一次运行以错误退出时，60 秒后自动重启并续传，最多 30 次。

## 已知限制与未验证项

- **token 数未实测**。各数据集的 token 规模（如 350B、10B）来自数据集名称或卡片，没有用本项目的 tokenizer 统计过。
- **`finepdfs-en` 的“10B tokens”是估计值**。8 个分片共 38.8 GB，实际 token 数取决于 tokenizer，预处理时按实测 token 数截取。
- **写本文件时下载仍在进行**。每个数据集的最终状态以它目录里的 `_download_summary.json` 和 `MANIFEST.tsv` 为准：`state` 为 `finished_ok` 且 `MANIFEST.tsv` 里各行都是 `ok`，才算下载并校验完成。
- **`hf` 来源的 sha256 取自镜像站转发的 HF 接口**，没有再和 huggingface.co 直连核对（服务器连不上）。
