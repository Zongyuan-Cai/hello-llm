# 数据集

本文件是仓库里关于预训练语料的唯一文档，记录每个数据集的来源、版本、存放位置、字段、示例和已知限制。数据本身不进 git，放在服务器的 `/opt/dpcvol/models/hello-llm-data/` 下；逐文件的清单和 sha256 在每个数据集目录的 `MANIFEST.tsv` 里。

六个数据集已于 2026-11-29 全部下载完成并通过 sha256 校验：共 1,913 个文件，3,155,400,720,021 字节。

## 数据集一览

| # | 名称 | 领域 | HF 仓库 | 下载范围 | 字节来源 | 文件数 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `fineweb` | 英文通用 | `HuggingFaceFW/fineweb` | `sample/350BT/` 全部 | hf | 510 |
| 2 | `fineweb-2` | 中文通用 | `HuggingFaceFW/fineweb-2` | `data/cmn_Hani/train/` 全部 | ms | 370 |
| 3 | `codeparrot-github-code-clean` | 代码 | `codeparrot/github-code-clean` | 全部 | hf | 880 |
| 4 | `finemath` | 数学 | `HuggingFaceTB/finemath` | `finemath-3plus/` 全部 | ms | 128 |
| 5 | `finepdfs-en` | 英文科学/专业文献 | `HuggingFaceFW/finepdfs` | `data/eng_Latn/train/` 随机抽 8 个分片 | ms | 8 |
| 6 | `finepdfs-zh` | 中文科学/专业文献 | `HuggingFaceFW/finepdfs` | `data/cmn_Hani/train/` 全部 | ms | 17 |

| 名称 | 字节数 | 一行是 | 行数 | parquet 压缩 | 自带 `token_count` | 规模估算 |
| --- | --- | --- | --- | --- | --- | --- |
| `fineweb` | 1,061,360,917,731 | 一个英文网页的正文 | 518,458,467 | Snappy | 有 | 约 3680 亿 tokens |
| `fineweb-2` | 1,621,984,299,196 | 一个中文网页的正文 | 636,058,984 | Zstd | 无 | 约 9600 亿字符 |
| `codeparrot-github-code-clean` | 313,663,761,086 | 一个源代码文件 | 111,693,344 | Snappy | 无 | 约 8900 亿字符 |
| `finemath` | 65,039,196,945 | 一个数学相关网页 | 21,405,610 | Snappy | 有 | 约 350 亿 tokens |
| `finepdfs-en` | 38,775,618,644 | 一份 PDF 提取出的文本 | 3,200,000 | Snappy | 有 | 约 190 亿 tokens |
| `finepdfs-zh` | 54,576,926,419 | 同上，中文 | 4,913,567 | Snappy | 有 | 约 320 亿 tokens |

行数是从全部文件的 parquet 元数据里读出的精确值。规模估算是用样本里 `token_count` 或字符数的均值乘行数，只是量级参考。

许可证以各数据集的 Hugging Face 卡片为准。已核对：`fineweb-2`、`finepdfs`、`finemath` 标注为 ODC-By，`github-code-clean` 标注为 Apache-2.0。

## 存放位置

服务器（昇腾 Pod）的 DPC 共享存储：

| 用途 | 路径 |
| --- | --- |
| 数据根目录 | `/opt/dpcvol/models/hello-llm-data/raw/` |
| 单个数据集 | `raw/<名称>/`，目录结构和文件名与 Hugging Face 仓库一致 |
| 文件清单 | `raw/<名称>/MANIFEST.tsv`：状态、字节数、sha256、路径 |
| 下载元数据 | `raw/<名称>/_manifest.json`：仓库、版本、筛选规则、逐文件大小与 sha256 |
| 下载结果 | `raw/<名称>/_download_summary.json`：`state`、成功和失败的文件数、结束时间 |
| 下载期间的进度 | `raw/<名称>/_download_status.json`（只在下载期间更新） |
| 日志 | `/opt/dpcvol/models/hello-llm-data/logs/<名称>.log` |

约定：数据集的内容只通过“换版本重新下载”来改变，不原地修改已下载的文件。要换版本，就改本文件里对应的条目，并在新目录重新下载。

## 下载与校验方式

工具是 `tools/download_dataset.py`，由 `tools/start_downloads.sh` 启动，每个数据集一个独立进程，互不影响。文件大小符合后才会改成正式文件名；随后按清单里公布的 sha256 逐个校验，不一致就删掉重下。校验要读回文件，和下载抢这个 Pod 的 CPU 配额（22 核），所以某个数据集的下载全部结束后才开始校验。

字节来源有两种：

- **hf**：Hugging Face 的镜像站 `hf-mirror.com`（服务器连不上 huggingface.co）。服务器对这个镜像站的并发超过约 24 路会被限流，所以两个 hf 任务共用 24 路的额度：都在跑时各用 12 路，只剩一个时用 24 路。实测 24 路时约 217 MB/s。
- **ms**：ModelScope 上的同名仓库，国内速度快，总速度在约 0.7 GB/s 封顶（约 48 路就到顶）。`fineweb-2` 用 40 路。使用前下载器会把 ModelScope 的文件清单和 HF 的清单逐文件比对（大小和 sha256），有任何不一致就拒绝下载；比对所用的 HF 版本记在下文“版本与筛选规则”里。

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

## 字段与示例

所有数据集都是 parquet 格式，一行一个文档（代码集是一行一个源代码文件）。字段类型是 parquet 里的 Arrow 类型。各小节里的示例都是服务器上的真实记录：正文只保留开头一小段，其余字段原样。长度和比例是从每个数据集的中间一个分片里抽约 20 万行统计的。

### `fineweb`

路径 `raw/fineweb/sample/350BT/`。分片名 `000_00000.parquet` 到 `016_00029.parquet`，每个分片约 1,016 个行组，每组 1000 行。

| 列 | 类型 | 含义 |
| --- | --- | --- |
| `text` | string | 网页正文 |
| `id` | string | 文档唯一标识，形如 `<urn:uuid:…>` |
| `dump` | string | 所属的 Common Crawl 批次，如 `CC-MAIN-2021-21` |
| `url` | string | 来源网页地址 |
| `date` | string | 抓取时间，ISO 8601 |
| `file_path` | string | Common Crawl 中包含该文档的 WARC 文件的 S3 路径 |
| `language` | string | 语言（ISO 639-3），全部为 `en` |
| `language_score` | double | 语言识别置信度 |
| `token_count` | int64 | 正文的 token 数。按 FineWeb 卡片，用的是 gpt2 tokenizer |

```
id              <urn:uuid:6dada90b-8fc6-4efc-8c05-a59b0ac95a63>
dump            CC-MAIN-2018-05
url             http://robertshaw.website/new-page-97
date            2018-01-19T18:56:59Z
file_path       s3://commoncrawl/crawl-data/CC-MAIN-2018-05/segments/1516084888113.39/warc/CC-MAIN-20180119184632-20180119204632-00235.warc.gz
language        en
language_score  0.9799779653549194
token_count     1743
text            Q: Let’s begin by talking about the Brahms Requiem. I don’t want to refer to the Brahms Requiem as your “party piece” but it is a work to which you continually …（截断）
```

### `fineweb-2`

路径 `raw/fineweb-2/data/cmn_Hani/train/`。分片名形如 `002_00037.parquet`，前三位是 Common Crawl 批次的序号；每个分片约 1,719 个行组，每组 1000 行。比 `fineweb` 少 `token_count`，多 `language_script`、`minhash_cluster_size`、`top_langs`。

| 列 | 类型 | 含义 |
| --- | --- | --- |
| `text` | string | 网页正文 |
| `id` | string | 文档唯一标识 |
| `dump` | string | 所属的 Common Crawl 批次 |
| `url` | string | 来源网页地址 |
| `date` | string | 抓取时间 |
| `file_path` | string | Common Crawl 中 WARC 文件的 S3 路径 |
| `language` | string | 语言（ISO 639-3），全部为 `cmn` |
| `language_script` | string | 正文的书写系统，全部为 `Hani`（汉字）。简体和繁体都在这个范围内 |
| `language_score` | double | 语言识别置信度（GlotLID 分类器） |
| `minhash_cluster_size` | int64 | 该文档所在的 MinHash 近重复簇里有多少个文档 |
| `top_langs` | string | 语言分类器给出的“语言-书写系统”对，JSON 字符串；本次取到的示例里是 `{}` |

```
id                   <urn:uuid:8f3976cb-b2a9-43e3-9207-033ebe89c4f9>
dump                 CC-MAIN-2022-05
url                  https://www.cincainews.com/news/showbiz/2021/10/28/25th-detective-conan-movie-new-poster-make-fan-guess-the-plot/2016668
date                 2022-01-21T05:21:14Z
file_path            s3://commoncrawl/crawl-data/CC-MAIN-2022-05/segments/1642320302723.60/warc/CC-MAIN-20220121040956-20220121070956-00659.warc.gz
language             cmn
language_score       0.9836152195930481
language_script      Hani
minhash_cluster_size 2
top_langs            {}
text                 人气动漫《名侦探柯南》宣布首次联动抖音（TikTok）展开万圣节活动后，于26日（周二）在新剧场版《名侦探柯南 2022（暂定）》官方推特分享《警察学校篇》5人组海报，引起粉丝猜测新作剧情，…（截断）
```

### `codeparrot-github-code-clean`

路径 `raw/codeparrot-github-code-clean/data/`。分片名 `train-00000-of-00880.parquet` 起，每个分片 13 个行组，每组 10,000 行。数据来自 Google BigQuery 的 GitHub 快照，仓库最后更新时间在 2022 年前后，比 StarCoderData 和 The Stack 旧。

| 列 | 类型 | 含义 |
| --- | --- | --- |
| `code` | string | 源文件的全部内容 |
| `repo_name` | string | GitHub 仓库，形如 `所有者/仓库名` |
| `path` | string | 文件在仓库里的路径 |
| `language` | string | 编程语言或标记语言的名称 |
| `license` | string | 所在仓库的许可证，SPDX 标识，如 `mit` |
| `size` | int32 | 文件大小，单位字节 |

```
repo_name  wizard2014/ls.local
path       module/Application/src/Application/Controller/CronController.php
language   PHP
license    bsd-3-clause
size       4005
code       <?php

           namespace Application\Controller;

           use Zend\Mvc\Controller\AbstractActionController;
           …（截断）
```

样本里语言和许可证的分布：

| 语言 | 占比 | 许可证 | 占比 |
| --- | --- | --- | --- |
| Java | 16.8% | mit | 35.1% |
| C | 12.8% | apache-2.0 | 21.2% |
| PHP | 9.9% | gpl-2.0 | 15.3% |
| JavaScript | 9.8% | gpl-3.0 | 11.0% |
| HTML | 9.7% | bsd-3-clause | 6.6% |
| Markdown | 7.1% | agpl-3.0 | 2.7% |
| C++ | 6.6% | lgpl-3.0 | 1.8% |
| Python | 6.5% | lgpl-2.1 | 1.7% |
| C# | 5.8% | bsd-2-clause | 1.5% |
| Ruby | 4.1% | mpl-2.0 | 0.9% |

样本里共出现 30 种语言、15 种许可证。MIT、Apache-2.0 和 BSD 类合计约 64%，GPL、LGPL、AGPL 类合计约 33%。

### `finemath`

路径 `raw/finemath/finemath-3plus/`。分片名 `train-00000-of-00128.parquet` 起，每个分片 168 个行组，每组 1000 行。这个数据集的列结构和 FineWeb 系不同，字段含义按 FineMath 卡片的“Dataset Schema”。

| 列 | 类型 | 含义 |
| --- | --- | --- |
| `url` | string | 来源网页地址 |
| `fetch_time` | int64 | 抓取时间戳 |
| `content_mime_type` | string | MIME 类型 |
| `warc_filename` | string | Common Crawl 的 WARC 文件 |
| `warc_record_offset` | int32 | 该记录在 WARC 文件中的偏移，字节 |
| `warc_record_length` | int32 | 该记录在 WARC 文件中的长度，字节 |
| `text` | string | 网页正文 |
| `token_count` | int64 | 正文的 token 数。按 FineMath 卡片，用的是 Llama tokenizer |
| `char_count` | int32 | 正文字符数 |
| `metadata` | string | JSON 字符串，记录正文中各种数学标记的出现次数（如 `found_math`、`script_math_tex`、`mathml`） |
| `score` | double | 质量分类器的原始分数 |
| `int_score` | int64 | 取整后的质量分数 |
| `crawl` | string | Common Crawl 批次 |
| `snapshot_type` | string | 该网页是此 URL 的最新快照还是最大的快照 |
| `language` | string | 语言，全部为 `en` |
| `language_score` | double | 语言识别概率 |

```
url                 https://www.coursehero.com/file/5697346/lec1print/
fetch_time          1513123600000000000
content_mime_type   text/html
warc_filename       crawl-data/CC-MAIN-2017-51/segments/1512948520042.35/warc/CC-MAIN-20171212231544-20171213011544-00213.warc.gz
warc_record_offset  722449705
warc_record_length  23876
token_count         737
char_count          3618
metadata            {"found_math": false, "script_math_tex": 0, "script_math_asciimath": 0, "math_annotations": 0, "math_alttext": 0, "mathml": 0, …（截断）}
score               3.0625
int_score           3
crawl               CC-MAIN-2017-51
snapshot_type       latest
language            en
language_score      0.8265988230705261
text                lec1print

                    # lec1print - Discrete probability Introduction to discrete...

                    This preview shows pages 1–9. Sign up to view the full content.
                    …（截断）
```

### `finepdfs-en` 与 `finepdfs-zh`

路径分别是 `raw/finepdfs-en/data/eng_Latn/train/` 和 `raw/finepdfs-zh/data/cmn_Hani/train/`。分片名形如 `003_00002.parquet`，每组 1000 行。两个子集的列完全相同，共 22 列。字段含义按 FinePDFs 卡片的“Data Fields”，卡片里没有说明的列标了“卡片未说明”。

| 列 | 类型 | 含义 |
| --- | --- | --- |
| `text` | string | 从 PDF 提取出的全文 |
| `id` | string | 文档唯一标识 |
| `dump` | string | 所属的 Common Crawl 批次 |
| `url` | string | PDF 的来源地址 |
| `date` | string | 抓取时间 |
| `file_path` | string | Common Crawl 中 WARC 文件的路径 |
| `offset` | int64 | 该记录在 WARC 文件中的偏移 |
| `token_count` | int64 | 正文的 token 数。卡片里前面说 gpt2 tokenizer，后面说 Llama 3.2 tokenizer，两处不一致 |
| `language` | string | 语言和书写系统，ISO 639-3 加脚本代码。`en` 子集全部为 `eng_Latn`，`zh` 子集全部为 `cmn_Hani` |
| `page_average_lid` | string | 按页的语言识别分数取平均后得到的语言 |
| `page_average_lid_score` | double | 上一列对应的分数 |
| `full_doc_lid` | string | 对文档前 4 万字符做语言识别得到的语言 |
| `full_doc_lid_score` | double | 上一列对应的分数 |
| `per_page_languages` | list&lt;string&gt; | 每一页的语言 |
| `is_truncated` | bool | 该 PDF 在 Common Crawl 中是否被截断 |
| `extractor` | string（字典编码） | 提取文本用的工具，取值 `docling` 或 `rolmOCR`。卡片里这一列叫 `processor` |
| `page_ends` | list&lt;int64&gt; | 每一页在 `text` 中结束的位置（不含） |
| `fw_edu_scores` | list&lt;double&gt; | FineWeb-Edu 分类器的分数。卡片未说明 |
| `fw_edu_v2_scores` | list&lt;double&gt; | FineWeb-Edu v2 分类器的分数。卡片未说明 |
| `dclm_scores` | list&lt;double&gt; | DCLM 分类器的分数。卡片未说明 |
| `ocr_quality_scores` | list&lt;double&gt; | OCR 质量分。卡片未说明 |
| `minhash_cluster_size` | int64 | 该文档所在的 MinHash 近重复簇的大小。卡片未说明 |
| `duplicate_count` | int64 | 重复文档数。卡片未说明 |

`fw_edu_v2_scores`、`dclm_scores`、`ocr_quality_scores` 三列在 `finepdfs-zh` 的样本里全部为空，在 `finepdfs-en` 里有值。

`finepdfs-en` 的示例：

```
id                      <urn:uuid:295bedd2-813c-42d9-ab98-e7d9ec5c27ed>
dump                    CC-MAIN-2024-18
url                     https://www.petsmag.co.uk/wp-content/uploads/2024/04/PETSMAGMediaPack2024.pdf
date                    2024-04-13T00:51:02+00:00
file_path               crawl-data/CC-MAIN-2024-18/segments/1712296816465.91/warc/CC-MAIN-20240412225756-20240413015756-00020.warc.gz
offset                  882038985
token_count             364
language                eng_Latn
page_average_lid        eng_Latn
page_average_lid_score  0.5812135115265846
full_doc_lid            eng_Latn
full_doc_lid_score      0.9969407916069031
per_page_languages      ['eng_Latn', 'eng_Latn']
is_truncated            False
extractor               docling
page_ends               [95, 1665]
fw_edu_scores           [0.66015625]
fw_edu_v2_scores        [0.77734375]
dclm_scores             [1.1015625]
ocr_quality_scores      [2.359375]
minhash_cluster_size    2
duplicate_count         0
text                    PETS MAGAZINE | www.petsmag.co.uk

                        Twitter: @pets_mag

                        Facebook: www.facebook.com/petsmag.co.uk
                        …（截断）
```

`finepdfs-zh` 的示例（注意这份是繁体中文）：

```
id                      <urn:uuid:45a0a188-8926-4d6c-b843-0d110ebce809>
dump                    CC-MAIN-2017-39
url                     http://kcginfo.kcg.gov.tw/Upload/UserFiles/…（截断）
date                    2017-09-20T07:27:01Z
file_path               crawl-data/CC-MAIN-2017-39/segments/1505818686705.10/warc/CC-MAIN-20170920071017-20170920091017-00675.warc.gz
offset                  184407632
token_count             12902
language                cmn_Hani
page_average_lid        cmn_Hani
page_average_lid_score  0.9737495899200439
full_doc_lid            cmn_Hani
full_doc_lid_score      0.9865890145301819
per_page_languages      ['cmn_Hani', 'cmn_Hani', 'unknown', 'cmn_Hani', …（截断）]
is_truncated            False
extractor               docling
page_ends               [49, 673, 677, 1410, 2221, 2922, …（截断）]
fw_edu_scores           [0.8515625]
fw_edu_v2_scores        None
dclm_scores             None
ocr_quality_scores      None
minhash_cluster_size    1
duplicate_count         1
text                    高雄市政府運用新聞 媒體加強政策行銷之 研究分析

                        撰研人員:呂淑芬

                        提報單位:高雄市政府新聞局
                        …（截断）
```

## 文本长度

正文字符数的分布：

| 数据集 | 平均 | 中位 | P90 | P99 | 样本里最长 |
| --- | --- | --- | --- | --- | --- |
| `fineweb` | 3129 | 1822 | 6147 | 22349 | 47 万 |
| `fineweb-2` | 1516 | 879 | 2891 | 12728 | 18.5 万 |
| `codeparrot-github-code-clean` | 7986 | 2293 | 15927 | 100113 | 102 万 |
| `finemath` | 5736 | 2959 | 10792 | 43202 | 104 万 |
| `finepdfs-en` | 25059 | 5410 | 46502 | 315031 | 5793 万 |
| `finepdfs-zh` | 9639 | 1948 | 15885 | 152318 | 895 万 |

样本里各数据集的正文列都没有空值。

## 处理时要注意的地方

- **`fineweb-2` 和 `codeparrot-github-code-clean` 没有 `token_count`**。这两个的 token 数要用本项目的 tokenizer 实测。`fineweb-2` 按字符数是最大的一份。
- **`finepdfs-en` 超出了 10B tokens 的目标**。抽的 8 个分片按自带的 `token_count` 估约 190 亿 tokens，预处理时要按实测 token 数截取。
- **FinePDFs 的文本很长，长尾很重**。英文 P99 达 31 万字符，最长 5800 万字符。`page_ends` 可以用来按页切分，`is_truncated` 标记了是否被截断过。
- **`finepdfs-zh` 里简体和繁体混在一起**。`cmn_Hani` 同时覆盖两者，样本里常见的来源有港交所公告、台湾政府和专利文件。
- **`fineweb` 不能换成 ModelScope 的副本**。`swift/fineweb` 的同名 510 个分片是 FineWeb v1.3.0（2025-01-31）之前的版本，文档和顺序与 HF 一致，但每个分片多出约 310 到 445 行（199 个分片合计多 0.036%）。抽查第 0 片前 2 万行，多出来的 7 行全部来自 Torstar 旗下的域名（`thestar.com`、`thespec.com`、`mykawartha.com` 等），这些正是 FineWeb 在 v1.3.0 里因下架通知移除的内容。
- **代码集里约三分之一是 GPL 类许可证**，还包含 HTML 和 Markdown。只保留宽松许可证或只保留编程语言，需要在预处理时按 `license` 和 `language` 列筛选。

## 重新下载与查看进度

- **恢复或重新开始**：执行 `bash tools/start_downloads.sh`。已经完成的任务会被跳过，其余任务从 `.part` 文件续传。
- **重新下载某个数据集**：删掉它在 `raw/` 下的目录，再执行上面的脚本。
- **停止某个任务**：`kill -- -$(cat /opt/dpcvol/models/hello-llm-data/run/<名称>.pid)`，这会结束该任务的整个进程组。
- 每个任务外面有一层守护循环：一次运行以错误退出时，60 秒后自动重启并续传，最多 30 次。
- **看板**：`tools/dashboard.py` 随启动脚本一起启动，每 10 秒重写 Notebook 工作目录下的 `dashboard.html`（服务器上是 `/home/naie/work/dashboard.html`），显示每个数据集的进度、速度、状态和最近日志。在校园网内登录 ModelMate 平台，进入这个 Notebook 的 JupyterLab，在左侧文件列表里双击 `dashboard.html` 即可打开。

## 已知限制与未验证项

- **token 数不是实测值**。表里的规模估算来自样本均值乘行数，没有用本项目的 tokenizer 统计过。`fineweb-2` 和代码集没有自带的 `token_count`，只估了字符数。
- **各数据集的 `token_count` 用的 tokenizer 不同**，且都以卡片为准：FineWeb 是 gpt2，FineMath 是 Llama，FinePDFs 的卡片前后说法不一致。
- **分布数字来自单个分片的样本**。长度、语言、许可证等分布各取自中间一个分片的前约 20 万行，不能代表整个数据集的精确分布。
- **FinePDFs 有 6 列在卡片里没有说明**，含义是按列名推断的。
- **`hf` 来源的 sha256 取自镜像站转发的 HF 接口**，没有再和 huggingface.co 直连核对（服务器连不上）。
