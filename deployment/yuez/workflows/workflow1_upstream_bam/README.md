# Workflow 1 (BAM)

BAM/SAM/CRAM 输入上游预处理流程：bam_to_fastq -> fastp -> bowtie2 -> merge -> megahit -> rename_filter。
bam_to_fastq 用 `samtools fastq -n` 提取 properly-paired reads，收敛到标准双端流程。
