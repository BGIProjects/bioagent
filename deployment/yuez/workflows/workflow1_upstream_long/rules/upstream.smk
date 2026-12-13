# 上游预处理流程规则（长读）
# 流程: long_qc(seqkit) -> minimap2_rrna(去rRNA) -> merge -> flye(长读组装) -> rename_filter

# ============================================================
# L1 long_qc 长读质控
# ============================================================
rule long_qc:
    input:
        fq1 = lambda wildcards: RUN_INDEX[wildcards.run_index][0],
    output:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_long_qc_r1.fq.gz'),
        stat1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_long_qc_r1.fq.stat.txt'),
    params:
        sk = config['software']['seqkit'],
        pm = config['params']['long_qc'],
        t  = config['resource']['long_qc']['cpu'],
    priority: 3
    shell:
        '''
        {params.sk} seq -j {params.t} {params.pm} {input.fq1} -o {output.fq1}
        {params.sk} stat -j {params.t} {output.fq1} > {output.stat1}
        '''

# ============================================================
# L2 minimap2_rrna 去除 rRNA（长读）
# ============================================================
rule minimap2_rrna:
    input:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", '01_long_qc_r1.fq.gz'),
    output:
        fq1 = os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r1.fq.gz'),
        stat1 = os.path.join(config['output_dir'], 'filter', "{run_index}", 'cleanreads_r1.fq.stat.txt'),
    params:
        mm = config['software']['minimap2'],
        st = config['software']['samtools'],
        sk = config['software']['seqkit'],
        pm = config['params']['minimap2_rrna'],
        dbs = config['database']['rrna_mmi'],
        t = config['resource']['minimap2_rrna']['cpu'],
    priority: 4
    shell:
        '''
        {params.mm} --secondary=no -a {params.pm} -t {params.t} {params.dbs} {input.fq1}             | {params.st} view -b -f 4 -             | {params.st} fastq -0 {output.fq1} -
        {params.sk} stat -j {params.t} {output.fq1} > {output.stat1}
        '''

# ============================================================
# L3 merge 合并样本（长读）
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
# L4 flye 长读组装
# ============================================================
rule flye:
    input:
        reads = os.path.join(config['output_dir'], 'merge', "{sample_index}", 'cleanreads_r1.fq.gz'),
    output:
        fa = os.path.join(config['output_dir'], 'assembly', '{sample_index}', '{sample_index}.contigs.fa'),
        stat = os.path.join(config['output_dir'], 'assembly', '{sample_index}', '{sample_index}.contigs.stat.txt'),
    params:
        sw = config['software']['flye'],
        pm = config['params']['flye'],
        t  = config['resource']['flye']['cpu'],
        sk = config['software']['seqkit'],
        bd = config['software']['flye_bindir'],
        wd = os.path.join(config['output_dir'], 'assembly', '{sample_index}', 'flye_out'),
    priority: 6
    shell:
        '''
        if [ -e "{params.wd}" ]; then
            rm -rf "{params.wd}"
        fi
        export PATH={params.bd}:$PATH
        {params.sw} {params.pm} {input.reads} --out-dir {params.wd} --threads {params.t}
        cp {params.wd}/assembly.fasta {output.fa}
        {params.sk} stat -j {params.t} {output.fa} > {output.stat}
        '''

# ============================================================
# L5 rename_filter 重命名+过滤1kb
# ============================================================
rule rename_filter:
    input:
        rules.flye.output.fa
    output:
        os.path.join(config['output_dir'], 'assembly', '{sample_index}', '{sample_index}.contigs.1kb.renamed.fa')
    params:
        seqkit = config['software']['seqkit']
    shell:
        '''
        {params.seqkit} seq -j 1 -m 1000 {input} | sed 's/^>/>{wildcards.sample_index}-/g' > {output}
        '''
