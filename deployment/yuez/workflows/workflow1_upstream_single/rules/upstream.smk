# 上游预处理流程规则（单端）
# 流程: fastp -> bowtie2(rRNA去除) -> merge -> megahit -> rename_filter

# ============================================================
# U1 fastp 质控（单端）
# ============================================================
rule fastp:
    input:
        fq1 = lambda wildcards: RUN_INDEX[wildcards.run_index][0],
    output:
        fq1 = temp(os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r1.fq.gz')),
        stat1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r1.fq.stat.txt'),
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
        {params.sw} {params.pm} --thread {params.t} -i {input.fq1} -o {output.fq1} --json {output.json} --html {output.html}
        {params.sk} stat -j {params.t} {output.fq1} > {output.stat1}
        '''

# ============================================================
# U2 bowtie2 去除rRNA（单端）
# ============================================================
rule bowtie2:
    input:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_fastp_r1.fq.gz'),
    output:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r1.fq.gz'),
        stat1 = os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r1.fq.stat.txt'),
    params:
        sw = config['software']['bowtie2'],
        pm = config['params']['bowtie2'],
        t = config['resource']['bowtie2']['cpu'],
        dbs = config['database']['rrna_bowtie2'],
        sk = config['software']['seqkit'],
    priority: 5
    shell:
        '''
        {params.sw} {params.pm} --threads {params.t} -U {input.fq1} -x {params.dbs} --un-gz {output.fq1} -S /dev/null
        {params.sk} stat -j {params.t} {output.fq1} > {output.stat1}
        '''

# ============================================================
# U3 merge 合并样本（单端）
# ============================================================
rule merge:
    input:
        fq1_runs = lambda wildcards: expand(os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r1.fq.gz'), run_index=SAMPLE_TO_RUNS[wildcards.sample_index])
    output:
        fq1 = os.path.join(config['output_dir'], 'merge', "{sample_index}", 'cleanreads_r1.fq.gz'),
        stat1 = os.path.join(config['output_dir'], 'merge', "{sample_index}", 'cleanreads_r1.fq.stat.txt'),
    params:
        sk = config['software']['seqkit']
    shell:
        '''
        cat {input.fq1_runs} > {output.fq1}
        {params.sk} stats -j 1 -a {output.fq1} > {output.stat1}
        '''

# ============================================================
# U4 megahit 组装（单端）
# ============================================================
rule megahit:
    input:
        fq1 = os.path.join(config['output_dir'], "merge", "{sample_index}", 'cleanreads_r1.fq.gz'),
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
        {params.sw} {params.pm} -t {params.t} --out-dir {params.wd} --out-prefix {wildcards.sample_index} -r {input.fq1}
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
