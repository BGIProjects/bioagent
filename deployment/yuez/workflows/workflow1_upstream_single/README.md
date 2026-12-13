# Workflow 1: 上游预处理流程

## 目录

1. [流程概述](#流程概述)
2. [目录结构](#目录结构)
3. [快速开始](#快速开始)
4. [详细配置](#详细配置)
5. [输入输出说明](#输入输出说明)
6. [各环节详解](#各环节详解)
7. [结果解读](#结果解读)
8. [常见问题](#常见问题)

---

## 流程概述

本流程用于病毒宏基因组学数据的预处理，包括：

```
原始测序数据 → Fastp质控 → Bowtie2去rRNA → 样本合并 → Megahit组装 → 重命名过滤
```

### 流程特点

- **自动化**: 全流程Snakemake管理
- **可追溯**: 每个步骤都有统计报告
- **可复现**: 配置驱动，便于分享和复现

---

## 目录结构

```
workflow1_upstream/
├── Snakefile              # 主入口（一般不需修改）
├── config/
│   └── config.yaml        # 配置文件（用户需修改）
├── rules/
│   └── upstream.smk       # 流程规则（一般不需修改）
├── data/
│   └── samples.txt        # 样本列表（用户需修改）
└── example/              # 输出目录（自动生成）
    ├── filter/            # 质控和过滤结果
    ├── merge/            # 样本合并结果
    └── assembly/         # 组装结果
```

---

## 快速开始

### 1. 修改样本列表

编辑 `data/samples.txt`：

```
run_id sample_name /path/to/R1.fastq.gz /path/to/R2.fastq.gz
```

**格式说明：**
- 第1列: `run_id` - 唯一标识符，用于区分不同测序批次
- 第2列: `sample_name` - 样本名称，用于最终结果汇总
- 第3列: R1文件路径（绝对路径）
- 第4列: R2文件路径（绝对路径）

**示例：**

```
SRR001 test_sample /data/project/sample_R1.fastq.gz /data/project/sample_R2.fastq.gz
SRR002 test_sample /data/project/sample2_R1.fastq.gz /data/project/sample2_R2.fastq.gz
```

> **注意**: 同一sample_name的多个run会被合并处理

### 2. 修改配置文件

编辑 `config/config.yaml`：

```yaml
# 样本和输入配置
sample_list: "data/samples.txt"      # 样本列表路径
output_dir: "example"                # 输出目录

# 软件路径配置
software:
  fastp: "/path/to/fastp"
  seqkit: "/path/to/seqkit"
  bowtie2: "/path/to/bowtie2"
  samtools: "/path/to/samtools"
  megahit: "/path/to/megahit"

# 数据库配置
database:
  rrna_bowtie2: "/path/to/rRNA/index"

# 资源参数
resource:
  fastp: {cpu: 8}
  bowtie2: {cpu: 12}
  megahit: {cpu: 16}

# 流程参数
params:
  fastp: "-q 20 -l 50 --detect_adapter_for_pe --cut_front --cut_tail"
  bowtie2: "--very-sensitive-local"
  megahit: "--memory 40000000000 --min-count 2 --k-min 27 --k-max 141 --k-step 12"
```

### 必改参数清单

首次运行前，建议至少确认以下条目：

- `data/samples.txt`
  - 每行格式为 `run_id sample_name fq1 fq2`
  - 路径必须是可读的绝对路径
- `config/config.yaml`
  - `sample_list`（应指向你的样本清单）
  - `output_dir`（输出目录名）
  - `database.rrna_bowtie2`（rRNA Bowtie2 索引前缀）
  - `software.fastp` / `software.bowtie2` / `software.samtools` / `software.megahit` / `software.seqkit`
  - `resource.fastp.cpu` / `resource.bowtie2.cpu` / `resource.megahit.cpu`
  - `params.fastp` / `params.bowtie2` / `params.megahit`

### 3. 运行流程

```bash
# 方式一：进入工作目录运行（推荐）
cd /data/user/guojindan/Projects/Workflows/workflow1_upstream
snakemake -j 4

# 方式二：从任意目录运行，指定Snakefile和配置文件
snakemake -j 4 \
    -s /data/user/guojindan/Projects/Workflows/workflow1_upstream/Snakefile \
    --configfile /data/user/guojindan/Projects/Workflows/workflow1_upstream/config/config.yaml

# 查看完整流程（dry-run）
snakemake -n -s /data/user/guojindan/Projects/Workflows/workflow1_upstream/Snakefile --configfile /data/user/guojindan/Projects/Workflows/workflow1_upstream/config/config.yaml

# 只运行到某个步骤（如只做质控）
snakemake -j 4 -s /data/user/guojindan/Projects/Workflows/workflow1_upstream/Snakefile --configfile /data/user/guojindan/Projects/Workflows/workflow1_upstream/config/config.yaml --until fastp
```

> **注意**: `-s` 指定 Snakefile 路径，`--configfile` 指定配置文件路径。必须同时指定这两个参数才能从任意目录运行。

---

## 详细配置

### 3.1 软件路径

推荐将所有软件安装在统一目录，如：

```
/data/user/guojindan/softwares/xvirmin/bin/
├── fastp
├── seqkit
├── bowtie2
├── samtools
└── megahit
```

### 3.2 rRNA数据库

推荐使用 `zhongda_rRNAdb`：

```
/data/user/guojindan/Databases/zhongda_rRNAdb/zhongda_rRNAdb
```


### 3.3 参数说明

#### Fastp参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-q` | 质量阈值 | 20 |
| `-l` | 最小长度 | 50 |
| `--detect_adapter_for_pe` | 自动检测PE接头 | 开启 |
| `--cut_front` | 去除前端低质量碱基 | 开启 |
| `--cut_tail` | 去除尾端低质量碱基 | 开启 |
| `--cut_window_size` | 滑动窗口大小 | 4 |
| `--cut_mean_quality` | 窗口平均质量阈值 | 20 |

#### Bowtie2参数

| 参数 | 说明 |
|------|------|
| `--very-sensitive-local` | 非常敏感的局部比对 |

#### Megahit参数

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| `--memory` | 可用内存（字节） | 40GB |
| `--min-count` | 最少出现次数 | 2 |
| `--k-min` | 最小k-mer | 27 |
| `--k-max` | 最大k-mer | 141 |
| `--k-step` | k-mer步长 | 12 |

---

## 输入输出说明

### 输入要求

| 项目 | 要求 |
|------|------|
| 测序类型 | PE (双端测序) |
| 文件格式 | FASTQ.gz |
| 质量编码 | Phred33 或 Phred64 |
| 序列长度 | 150bp (典型) |

### 输出结构

```
example/
├── filter/
│   └── {run_id}/
│       ├── 01_fastp_r1.fq.gz          # 质控后R1
│       ├── 01_fastp_r2.fq.gz          # 质控后R2
│       ├── 01_fastp_r1.fq.stat.txt    # R1统计
│       ├── 01_fastp_r2.fq.stat.txt    # R2统计
│       ├── 01_fastp.html             # 质控报告
│       ├── 01_fastp.json             # 质控JSON
│       ├── cleanreads_r1.fq.gz       # 去rRNA后R1
│       ├── cleanreads_r2.fq.gz       # 去rRNA后R2
│       ├── cleanreads_r1.fq.stat.txt
│       └── cleanreads_r2.fq.stat.txt
├── merge/
│   └── {sample_name}/
│       ├── cleanreads_r1.fq.gz       # 合并R1
│       ├── cleanreads_r2.fq.gz       # 合并R2
│       ├── cleanreads_r1.fq.stat.txt
│       └── cleanreads_r2.fq.stat.txt
└── assembly/
    └── {sample_name}/
        ├── {sample_name}.contigs.fa           # 所有contigs
        ├── {sample_name}.contigs.stat.txt      # contigs统计
        └── {sample_name}.contigs.1kb.renamed.fa # ≥1kb contigs（最终结果）
```

---

## 各环节详解

### 环节1: Fastp质控

**目的**: 去除低质量序列和接头污染

**统计文件说明** (`01_fastp_*.fq.stat.txt`)：

```
seq_id  format  type  num_seqs  sum_len  min_len  avg_len  max_len
```

**HTML报告** (`01_fastp.html`)：
- 可视化的质控图表
- 接头序列检测结果
- 质量分布图

**JSON报告** (`01_fastp.json`)：
- 机器可读的质控数据
- 可用于自动化检查

### 环节2: Bowtie2去rRNA

**目的**: 去除核糖体RNA污染

**原理**: 将reads比对到rRNA参考数据库，比对上的reads被移除

**参数**: `--very-sensitive-local` 确保敏感检测

**输出统计**: `cleanreads_*.fq.stat.txt`

**判断标准**: 通常应保留 70-90% 的reads

### 环节3: 样本合并

**目的**: 将同一样本的多个测序批次合并

**输入**: 同一sample_name的所有run_id的cleanreads

**输出**: `cleanreads_r1.fq.gz` / `cleanreads_r2.fq.gz`（拼接各 run 的 gzip 流）

### 环节4: Megahit组装

**目的**: 将reads组装成contigs

**k-mer策略**: 使用多个k值 (27, 39, 51, 63, 75, 87, 99, 111, 123, 135, 141)

**输出**:
- `*.contigs.fa` - 所有contigs
- `*.contigs.stat.txt` - 统计信息

**统计指标**:
- `num_seqs`: contig数量
- `sum_len`: 总长度
- `avg_len`: 平均长度
- `N50`: 重要指标，表示50%序列长度

### 环节5: 重命名过滤

**目的**:
1. 过滤 ≥1kb 的contigs
2. 添加样本前缀便于追踪

**输出**: `*.contigs.1kb.renamed.fa`

**格式**: `>{sample_name}-k{kmer}_{contig_id}`

---

## 结果解读

### 最终结果文件

`example/assembly/{sample}/{sample}.contigs.1kb.renamed.fa`

这是下游分析（如病毒鉴定）的输入文件。

### 质控报告解读

**通过标准**:
- Q20 > 95%
- Q30 > 85%
- 接头序列 < 1%
- 有效reads率 > 70%

### 组装质量评估

| 指标 | 良好 | 一般 | 较差 |
|------|------|------|------|
| Contig数量 | < 5000 | 5000-20000 | > 20000 |
| N50 | > 500bp | 200-500bp | < 200bp |
| 总长度 | > 5Mb | 1-5Mb | < 1Mb |

---

## 常见问题

### Q1: 流程中断如何恢复？

```bash
# 查看已完成的步骤
snakemake -j 1 --report example/report.html

# 从中断处继续
snakemake -j 4
```

### Q2: 如何只运行特定样本？

修改 `samples.txt` 只保留目标样本。

### Q3: 内存不足怎么办？

减小 `config.yaml` 中的 megahit memory 参数：

```yaml
megahit: "--memory 20000000000 ..."  # 改为20GB
```

### Q4: 结果文件很大怎么办？

删除中间文件（流程会自动重新生成）：

```bash
rm -rf example/filter/example/merge
snakemake -j 4  # 重新运行
```

### Q5: 如何查看详细日志？

```bash
# snakemake日志
cat .snakemake/log/*.log

# 各软件日志
cat example/assembly/{sample}/*.log
```

---

## 生成汇总报告

流程运行完成后，可使用汇总脚本生成 Excel 和 PDF 格式的报告。

### 脚本位置

```
scripts/summarize_workflow.py
```

### 使用方法

```bash
# 进入工作目录
cd /data/user/guojindan/Projects/Workflows/workflow1_upstream

# 运行汇总脚本
python scripts/summarize_workflow.py \
    -o example \
    -s data/samples.txt \
    -e example/Workflow1_Summary.xlsx \
    -p example/Workflow1_Summary.pdf
```

### 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `-o, --output-dir` | 流程输出目录 | example |
| `-s, --sample-list` | 样本列表文件 | data/samples.txt |
| `-e, --excel` | Excel输出路径 | Workflow1_Summary.xlsx |
| `-p, --pdf` | PDF输出路径 | Workflow1_Summary.pdf |

### 报告内容

**Excel报告包含以下Sheet：**
- `Summary` - 各样本执行总结
- `Fastp Details` - 质控详细数据
- `rRNA Removal` - 去rRNA统计
- `Assembly` - 组装统计
- `Parameters` - 流程参数配置

**PDF报告包含：**
- 执行总结表
- 组装详情表
- 流程参数配置表
- 结论与建议

---

## 联系方式

如有问题请联系管理员guojindan@genomics.cn
