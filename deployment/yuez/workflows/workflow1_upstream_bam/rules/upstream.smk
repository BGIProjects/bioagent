# 上游预处理流程规则
# 流程: fastp -> bowtie2(rRNA去除) -> merge -> megahit -> rename_filter

# ============================================================
# U0 bam_to_fastq 转换 (BAM/SAM/CRAM -> paired FASTQ)
# ============================================================
rule bam_to_fastq:
    input:
        bam = lambda wildcards: RUN_INDEX[wildcards.run_index][0],
    output:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '00_bamtofastq_r1.fq.gz'),
        fq2 = os.path.join(config['output_dir'], 'filter', "{run_index}", '00_bamtofastq_r2.fq.gz'),
    params:
        st = config['software']['samtools'],
    priority: 1
    shell:
        '''
        {params.st} sort -n -o - {input.bam} | {params.st} fastq -1 {output.fq1} -2 {output.fq2} -0 /dev/null -s /dev/null -@ 4
        '''

# ============================================================
# U1 fastp 质控
# ============================================================
rule fastp:
    input:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '00_bamtofastq_r1.fq.gz'),
        fq2 = os.path.join(config['output_dir'], 'filter', "{run_index}", '00_bamtofastq_r2.fq.gz'),
    output:
        fq1 = temp(os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r1.fq.gz')),
        fq2 = temp(os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r2.fq.gz')),
        stat1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r1.fq.stat.txt'),
        stat2 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r2.fq.stat.txt'),
        html= os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp.html'),
        json= os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp.json'),
    params:
        sw = config['software']['fastp'],
        pm = config['params']['fastp'],
        t  = config['resource']['fastp']['cpu'],
        sk = config['software']['seqkit'],
    priority: 3
    shell:
        '''
        {params.sw} {params.pm} --thread {params.t} -i {input.fq1} -o {output.fq1} -I {input.fq2} -O {output.fq2} --json {output.json} --html {output.html}
        {params.sk} stat -j {params.t} {output.fq1} > {output.stat1}
        {params.sk} stat -j {params.t} {output.fq2} > {output.stat2}
        '''

# ============================================================
# U2 bowtie2 去除rRNA
# ============================================================
rule bowtie2:
    input:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r1.fq.gz'),
        fq2 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r2.fq.gz'),
    output:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r1.fq.gz'),
        fq2 = os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r2.fq.gz'),
        stat1 = os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r1.fq.stat.txt'),
        stat2 = os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r2.fq.stat.txt'),
    params:
        sw = config['software']['bowtie2'],
        pm = config['params']['bowtie2'],
        t = config['resource']['bowtie2']['cpu'],
        dbs = config['database']['rrna_bowtie2'],
        sk = config['software']['seqkit'],
        st = config['software']['samtools'],
        wd = os.path.join(config['output_dir'], 'filter', "{run_index}"),
    priority: 5
    shell:
        '''
        {params.sw} {params.pm} --threads {params.t} -1 {input.fq1} -2 {input.fq2} -x {params.dbs} |\
        {params.st} fastq -f 12 -1 {output.fq1} -2 {output.fq2} -@ 3
        {params.sk} stat -j {params.t} {output.fq1} > {output.stat1}
        {params.sk} stat -j {params.t} {output.fq2} > {output.stat2}
        '''

# ============================================================
# U3 merge 合并样本 (拼接各 run 的 gzip 流，输出 .fq.gz)
# ============================================================
rule merge:
    input:
        fq1_runs = lambda wildcards: expand(os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r1.fq.gz'), run_index=SAMPLE_TO_RUNS[wildcards.sample_index]),
        fq2_runs = lambda wildcards: expand(os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r2.fq.gz'), run_index=SAMPLE_TO_RUNS[wildcards.sample_index])
    output:
        fq1 = os.path.join(config['output_dir'], 'merge', "{sample_index}", 'cleanreads_r1.fq.gz'),
        fq2 = os.path.join(config['output_dir'], 'merge', "{sample_index}", 'cleanreads_r2.fq.gz'),
        stat1 = os.path.join(config['output_dir'], 'merge', "{sample_index}", 'cleanreads_r1.fq.stat.txt'),
        stat2 = os.path.join(config['output_dir'], 'merge', "{sample_index}", 'cleanreads_r2.fq.stat.txt'),
    params:
        sk = config['software']['seqkit']
    shell:
        '''
        cat {input.fq1_runs} > {output.fq1}
        {params.sk} stats -j 1 -a {output.fq1} > {output.stat1}
        cat {input.fq2_runs} > {output.fq2}
        {params.sk} stats -j 1 -a {output.fq2} > {output.stat2}
        '''

# ============================================================
# U4 megahit 组装
# ============================================================
rule megahit:
    input:
        fq1 = os.path.join(config['output_dir'], "merge", "{sample_index}", 'cleanreads_r1.fq.gz'),
        fq2 = os.path.join(config['output_dir'], "merge", "{sample_index}", 'cleanreads_r2.fq.gz'),
    output:
        fa = os.path.join(config['output_dir'], 'assembly', '{sample_index}', '{sample_index}.contigs.fa'),
        stat = os.path.join(config['output_dir'], 'assembly', '{sample_index}', '{sample_index}.contigs.stat.txt'),
    params:
        sw = config['software']['megahit'],
        pm = config['params']['megahit'],
        t  = config['resource']['megahit']['cpu'],
        sk = config['software']['seqkit'],
        wd = os.path.join(config['output_dir'], 'assembly', '{sample_index}'),
        tmp= os.path.join(config['output_dir'], 'assembly', '{sample_index}', 'intermediate_contigs'),
    priority: 6
    shell:
        '''
        if [ -e "{params.wd}" ]; then
            rm -rf "{params.wd}"
        fi
        {params.sw} {params.pm} -t {params.t} --out-dir {params.wd} --out-prefix {wildcards.sample_index} -1 {input.fq1} -2 {input.fq2}
        {params.sk} stat -j {params.t} {output.fa} > {output.stat}
        if [ -e "{params.tmp}" ]; then
            rm -rf "{params.tmp}"
        fi
        '''

# ============================================================
# U5 rename_filter 重命名+过滤1kb
# ============================================================
rule rename_filter:
    input:
        rules.megahit.output.fa
    output:
        os.path.join(config['output_dir'], 'assembly', '{sample_index}', '{sample_index}.contigs.1kb.renamed.fa')
    params:
        seqkit = config['software']['seqkit']
    shell:
        '''
        {params.seqkit} seq -j 1 -m 1000 {input} | sed 's/^>/>{wildcards.sample_index}-/g' > {output}
        '''