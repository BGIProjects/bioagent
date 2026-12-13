#!/usr/bin/env python3
"""
Workflow 1 上游预处理流程 - 结果汇总报告生成脚本
生成 Excel 和 PDF 格式的流程汇总报告
"""

import os
import sys
import json
import re
from pathlib import Path
from datetime import datetime

# 尝试导入必要库
try:
    import pandas as pd
except ImportError:
    print("Error: pandas not installed. Install with: pip install pandas")
    sys.exit(1)

try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
    from reportlab.lib.units import inch, cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
except ImportError:
    print("Error: reportlab not installed. Install with: pip install reportlab")
    sys.exit(1)


def register_cn_fonts():
    """注册中文字体"""
    # 尝试注册系统中的中文字体
    font_paths = [
        '/usr/share/fonts/truetype/wqy/wqy-microbb.ttc',
        '/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc',
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    ]

    for font_path in font_paths:
        if os.path.exists(font_path):
            try:
                # TTC文件需要指定subfontIndex
                if font_path.endswith('.ttc'):
                    pdfmetrics.registerFont(TTFont('ChineseFont', font_path, subfontIndex=0))
                else:
                    pdfmetrics.registerFont(TTFont('ChineseFont', font_path))
                return 'ChineseFont'
            except Exception as e:
                print(f"Font {font_path} failed: {e}")
                continue

    # 如果找不到中文字体，使用内置字体并返回None表示不支持中文
    return None


CN_FONT = register_cn_fonts()


def to_str(val):
    """安全转换为字符串，处理None值"""
    if val is None:
        return 'N/A'
    return str(val)


def format_number(num):
    """格式化数字，移除逗号"""
    if num is None:
        return 'N/A'
    s = str(num)
    return s.replace(',', '')


class WorkflowSummary:
    """Workflow 1 流程汇总类"""

    def __init__(self, output_dir="example"):
        self.output_dir = Path(output_dir)
        self.summary_data = {}
        self.sample_names = []

    def parse_samples(self, sample_list_path):
        """解析样本列表"""
        samples = {}
        with open(sample_list_path) as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 4:
                    run_id, sample_name = parts[0], parts[1]
                    if sample_name not in samples:
                        samples[sample_name] = []
                    samples[sample_name].append(run_id)
        self.sample_names = list(samples.keys())
        return samples

    def parse_seqkit_stat(self, stat_file):
        """解析seqkit统计文件 - 处理逗号分隔的数字"""
        data = {}
        if not Path(stat_file).exists():
            return data
        try:
            # 读取文件并移除逗号
            with open(stat_file) as f:
                content = f.read()

            # 移除数字中的逗号 (如 16,652 -> 16652)
            content_clean = content.replace(',', '')

            from io import StringIO
            df = pd.read_csv(StringIO(content_clean), sep=r'\s+')

            if 'num_seqs' in df.columns:
                data['num_seqs'] = int(df['num_seqs'].iloc[0])
            if 'sum_len' in df.columns:
                data['sum_len'] = int(df['sum_len'].iloc[0])
            if 'avg_len' in df.columns:
                data['avg_len'] = float(df['avg_len'].iloc[0])
            if 'min_len' in df.columns:
                data['min_len'] = int(df['min_len'].iloc[0])
            if 'max_len' in df.columns:
                data['max_len'] = int(df['max_len'].iloc[0])
        except Exception as e:
            print(f"Warning: Failed to parse {stat_file}: {e}")
        return data

    def _count_fasta_seqs(self, fasta_file):
        """计算FASTA文件的序列数和总长度"""
        data = {'num_seqs': 0, 'sum_len': 0}
        if not Path(fasta_file).exists():
            return data

        try:
            seq_len = 0
            with open(fasta_file) as f:
                for line in f:
                    if line.startswith('>'):
                        if seq_len > 0:
                            data['sum_len'] += seq_len
                            data['num_seqs'] += 1
                        seq_len = 0
                    else:
                        seq_len += len(line.strip())
            # 处理最后一条序列
            if seq_len > 0:
                data['sum_len'] += seq_len
                data['num_seqs'] += 1
        except Exception as e:
            print(f"Warning: Failed to count {fasta_file}: {e}")

        return data

    def parse_fastp_json(self, json_file):
        """解析fastp JSON报告"""
        data = {}
        if not Path(json_file).exists():
            return data
        try:
            with open(json_file) as f:
                json_data = json.load(f)
                summary = json_data.get('summary', {})
                before = summary.get('before_filtering', {})
                after = summary.get('after_filtering', {})

                data['raw_reads'] = before.get('total_reads', 0)
                data['raw_bases'] = before.get('total_bases', 0)
                data['raw_q20'] = before.get('q20_bases', 0)
                data['raw_q30'] = before.get('q30_bases', 0)
                data['clean_reads'] = after.get('total_reads', 0)
                data['clean_bases'] = after.get('total_bases', 0)
                data['clean_q20'] = after.get('q20_bases', 0)
                data['clean_q30'] = after.get('q30_bases', 0)
                data['clean_q20_rate'] = after.get('q20_rate', 0) * 100 if after.get('q20_rate') else 0
                data['clean_q30_rate'] = after.get('q30_rate', 0) * 100 if after.get('q30_rate') else 0

                # 计算通过率
                if data['raw_reads'] > 0:
                    data['pass_rate'] = data['clean_reads'] / data['raw_reads'] * 100
                else:
                    data['pass_rate'] = 0

                # 过滤原因
                filter_msg = json_data.get('filtering_result', {})
                data['low_quality'] = filter_msg.get('reads_failed_due_to_low_quality', 0)
                data['too_short'] = filter_msg.get('reads_failed_due_to_too_short', 0)
                data['adapter'] = filter_msg.get('reads_with_adapter', 0)

        except Exception as e:
            print(f"Warning: Failed to parse {json_file}: {e}")
        return data

    def collect_sample_data(self, sample_name, run_ids):
        """收集单个样本的所有数据"""
        sample_data = {
            'sample_name': sample_name,
            'run_ids': run_ids,
            'fastp': {},
            'bowtie2': {},
            'merge': {},
            'assembly': {}
        }

        # 处理每个run的fastp和bowtie2数据
        for run_id in run_ids:
            filter_dir = self.output_dir / 'filter' / run_id

            # Fastp 数据
            json_file = filter_dir / '01_fastp.json'
            stat_r1 = filter_dir / '01_fastp_r1.fq.stat.txt'
            stat_r2 = filter_dir / '01_fastp_r2.fq.stat.txt'

            fastp_data = self.parse_fastp_json(json_file)
            stat1 = self.parse_seqkit_stat(stat_r1)
            stat2 = self.parse_seqkit_stat(stat_r2)

            run_key = f"{run_id}_fastp"
            sample_data['fastp'][run_key] = {
                'raw_reads': fastp_data.get('raw_reads', 0),
                'clean_reads': fastp_data.get('clean_reads', 0),
                'pass_rate': fastp_data.get('pass_rate', 0),
                'low_quality': fastp_data.get('low_quality', 0),
                'too_short': fastp_data.get('too_short', 0),
                'adapter': fastp_data.get('adapter', 0),
                'q20_before': fastp_data.get('raw_q20', 0),
                'q30_before': fastp_data.get('raw_q30', 0),
                'q20_after': fastp_data.get('clean_q20', 0),
                'q30_after': fastp_data.get('clean_q30', 0),
                'clean_q20_rate': fastp_data.get('clean_q20_rate', 0),
                'clean_q30_rate': fastp_data.get('clean_q30_rate', 0),
            }

            # Bowtie2 数据
            clean_r1_stat = filter_dir / 'cleanreads_r1.fq.stat.txt'
            clean_r2_stat = filter_dir / 'cleanreads_r2.fq.stat.txt'

            clean_stat1 = self.parse_seqkit_stat(clean_r1_stat)
            clean_stat2 = self.parse_seqkit_stat(clean_r2_stat)

            sample_data['bowtie2'][run_key] = {
                'clean_reads_r1': clean_stat1.get('num_seqs', 0),
                'clean_reads_r2': clean_stat2.get('num_seqs', 0),
                'total_clean_reads': clean_stat1.get('num_seqs', 0) + clean_stat2.get('num_seqs', 0)
            }

        # Merge 数据
        merge_dir = self.output_dir / 'merge' / sample_name
        merge_stat1 = merge_dir / 'cleanreads_r1.fq.stat.txt'
        merge_stat2 = merge_dir / 'cleanreads_r2.fq.stat.txt'

        merge_data1 = self.parse_seqkit_stat(merge_stat1)
        merge_data2 = self.parse_seqkit_stat(merge_stat2)

        sample_data['merge'] = {
            'merged_reads_r1': merge_data1.get('num_seqs', 0),
            'merged_reads_r2': merge_data2.get('num_seqs', 0),
            'merged_bases': merge_data1.get('sum_len', 0) + merge_data2.get('sum_len', 0)
        }

        # Assembly 数据
        assembly_dir = self.output_dir / 'assembly' / sample_name
        contigs_stat = assembly_dir / f'{sample_name}.contigs.stat.txt'
        renamed_fa = assembly_dir / f'{sample_name}.contigs.1kb.renamed.fa'

        assembly_data = self.parse_seqkit_stat(contigs_stat)
        # 对于FASTA文件，手动计算序列数
        renamed_data = self._count_fasta_seqs(renamed_fa)

        sample_data['assembly'] = {
            'total_contigs': assembly_data.get('num_seqs', 0),
            'total_length': assembly_data.get('sum_len', 0),
            'avg_length': assembly_data.get('avg_len', 0),
            'min_length': assembly_data.get('min_len', 0),
            'max_length': assembly_data.get('max_len', 0),
            'filtered_contigs_1kb': renamed_data.get('num_seqs', 0),
            'filtered_length_1kb': renamed_data.get('sum_len', 0)
        }

        return sample_data

    def generate_summary(self, sample_list_path):
        """生成汇总数据"""
        samples = self.parse_samples(sample_list_path)

        for sample_name, run_ids in samples.items():
            self.summary_data[sample_name] = self.collect_sample_data(sample_name, run_ids)

        return self.summary_data

    def to_excel(self, output_path):
        """导出为Excel文件"""
        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            # Sheet 1: 执行总结
            self._write_summary_sheet(writer)

            # Sheet 2: Fastp质控详情
            self._write_fastp_sheet(writer)

            # Sheet 3: 去rRNA统计
            self._write_bowtie2_sheet(writer)

            # Sheet 4: 组装统计
            self._write_assembly_sheet(writer)

            # Sheet 5: 详细参数
            self._write_params_sheet(writer)

    def _write_summary_sheet(self, writer):
        """写总结Sheet"""
        data = [['Sample', 'Raw Reads', 'Clean Reads', 'Pass Rate(%)',
                 'After rRNA Removal', 'Total Contigs', '>=1kb Contigs', 'Quality']]

        for sample_name, sample_data in self.summary_data.items():
            # 汇总所有run的数据
            total_raw = 0
            total_clean = 0
            total_after_rrna = 0

            for run_key, fastp_info in sample_data['fastp'].items():
                total_raw += fastp_info['raw_reads']
                total_clean += fastp_info['clean_reads']

            for run_key, bt2_info in sample_data['bowtie2'].items():
                total_after_rrna += bt2_info['total_clean_reads']

            assembly = sample_data['assembly']
            pass_rate = (total_clean / total_raw * 100) if total_raw > 0 else 0

            # 简单质量评估
            if assembly['avg_length'] > 300:
                quality = 'Good'
            elif assembly['avg_length'] > 200:
                quality = 'Fair'
            else:
                quality = 'Poor'

            data.append([
                sample_name,
                total_raw,
                total_clean,
                round(pass_rate, 1),
                total_after_rrna,
                assembly['total_contigs'],
                assembly['filtered_contigs_1kb'],
                quality
            ])

        df = pd.DataFrame(data[1:], columns=data[0])
        df.to_excel(writer, sheet_name='Summary', index=False)

    def _write_fastp_sheet(self, writer):
        """写Fastp详情Sheet"""
        data = [['Sample', 'Run ID', 'Raw Reads', 'Clean Reads', 'Pass Rate(%)',
                 'Low Quality', 'Too Short', 'Adapter Trim', 'Q20 Rate(%)', 'Q30 Rate(%)']]

        for sample_name, sample_data in self.summary_data.items():
            for run_key, fastp_info in sample_data['fastp'].items():
                raw = fastp_info['raw_reads']
                clean = fastp_info['clean_reads']
                pass_rate = fastp_info['pass_rate']

                # 使用fastp JSON中直接提供的Q20/Q30率
                q20_rate = fastp_info.get('clean_q20_rate', 0)
                q30_rate = fastp_info.get('clean_q30_rate', 0)

                data.append([
                    sample_name,
                    run_key.replace('_fastp', ''),
                    raw,
                    clean,
                    round(pass_rate, 1),
                    fastp_info['low_quality'],
                    fastp_info['too_short'],
                    fastp_info['adapter'],
                    round(q20_rate, 1),
                    round(q30_rate, 1)
                ])

        df = pd.DataFrame(data[1:], columns=data[0])
        df.to_excel(writer, sheet_name='Fastp Details', index=False)

    def _write_bowtie2_sheet(self, writer):
        """写Bowtie2详情Sheet"""
        data = [['Sample', 'Run ID', 'After Fastp', 'After rRNA Removal', 'Retention(%)']]

        for sample_name, sample_data in self.summary_data.items():
            # 获取fastp后的reads数
            clean_reads = 0
            for run_key, fastp_info in sample_data['fastp'].items():
                clean_reads = fastp_info['clean_reads']
                break  # 只取第一个run

            for run_key, bt2_info in sample_data['bowtie2'].items():
                total_clean = bt2_info['total_clean_reads']
                keep_rate = (total_clean / clean_reads * 100) if clean_reads > 0 else 0

                data.append([
                    sample_name,
                    run_key.replace('_fastp', ''),
                    clean_reads,
                    total_clean,
                    round(keep_rate, 1)
                ])

        df = pd.DataFrame(data[1:], columns=data[0])
        df.to_excel(writer, sheet_name='rRNA Removal', index=False)

    def _write_assembly_sheet(self, writer):
        """写组装详情Sheet"""
        data = [['Sample', 'Merged Reads', 'Merged Bases', 'Total Contigs',
                 'Total Length', 'Avg Length', 'Min Length', 'Max Length',
                 '>=1kb Contigs', '>=1kb Total Length']]

        for sample_name, sample_data in self.summary_data.items():
            merge = sample_data['merge']
            assembly = sample_data['assembly']

            data.append([
                sample_name,
                merge['merged_reads_r1'],
                merge['merged_bases'],
                assembly['total_contigs'],
                assembly['total_length'],
                round(assembly['avg_length'], 1),
                assembly['min_length'],
                assembly['max_length'],
                assembly['filtered_contigs_1kb'],
                assembly['filtered_length_1kb']
            ])

        df = pd.DataFrame(data[1:], columns=data[0])
        df.to_excel(writer, sheet_name='Assembly', index=False)

    def _write_params_sheet(self, writer):
        """写参数配置Sheet"""
        config_path = Path('config/config.yaml')
        params_data = [['Step', 'Parameter', 'Value', 'Description']]

        if config_path.exists():
            # 解析主要参数
            params_data.append(['Fastp', 'Quality threshold', '-q 20', 'Remove bases below Q20'])
            params_data.append(['Fastp', 'Min length', '-l 50', 'Remove reads below 50bp'])
            params_data.append(['Fastp', 'Adapter detection', 'Enabled', 'Auto-detect PE adapters'])
            params_data.append(['Fastp', 'Front trimming', 'Enabled', 'Remove low-quality from front'])
            params_data.append(['Fastp', 'Tail trimming', 'Enabled', 'Remove low-quality from tail'])

            params_data.append(['Bowtie2', 'Alignment mode', '--very-sensitive-local', 'Sensitive local alignment'])
            params_data.append(['Bowtie2', 'rRNA database', 'zhongda_rRNAdb', 'Zhongda University rRNA DB'])

            params_data.append(['Megahit', 'Memory', '40GB', 'Available memory for assembly'])
            params_data.append(['Megahit', 'k-min', '27', 'Minimum k-mer length'])
            params_data.append(['Megahit', 'k-max', '141', 'Maximum k-mer length'])
            params_data.append(['Megahit', 'k-step', '12', 'k-mer step'])
            params_data.append(['Megahit', 'min-count', '2', 'Minimum occurrence count'])

        df = pd.DataFrame(params_data[1:], columns=params_data[0])
        df.to_excel(writer, sheet_name='Parameters', index=False)

    def _make_paragraph(self, text, styles, bold=False):
        """创建中英文支持的Paragraph"""
        if CN_FONT:
            font_name = 'ChineseFont'
        else:
            font_name = 'Helvetica'

        if bold:
            font_name = font_name + '-Bold' if CN_FONT else 'Helvetica-Bold'

        style = ParagraphStyle(
            'Custom',
            parent=styles['Normal'],
            fontName=font_name,
            fontSize=10,
            leading=14
        )
        return Paragraph(text, style)

    def to_pdf(self, output_path):
        """导出为PDF文件"""
        doc = SimpleDocTemplate(
            output_path,
            pagesize=landscape(A4),
            rightMargin=0.5*inch,
            leftMargin=0.5*inch,
            topMargin=0.5*inch,
            bottomMargin=0.5*inch
        )

        styles = getSampleStyleSheet()
        elements = []

        # 字体设置
        if CN_FONT:
            title_font = 'ChineseFont'
            normal_font = 'ChineseFont'
        else:
            title_font = 'Helvetica-Bold'
            normal_font = 'Helvetica'

        # 标题
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontName=title_font,
            fontSize=18,
            spaceAfter=20,
            alignment=1
        )
        elements.append(Paragraph("Workflow 1 Upstream Preprocessing Report", title_style))
        elements.append(Spacer(1, 0.2*inch))

        # 生成时间
        time_style = ParagraphStyle(
            'CustomTime',
            parent=styles['Normal'],
            fontName=normal_font,
            fontSize=10,
            alignment=1
        )
        elements.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", time_style))
        elements.append(Spacer(1, 0.3*inch))

        # 1. 执行总结表
        h2_style = ParagraphStyle('H2', parent=styles['Heading2'], fontName=title_font)
        elements.append(Paragraph("1. Execution Summary", h2_style))

        summary_data = [['Sample', 'Raw Reads', 'Clean Reads', 'Pass Rate', 'After rRNA', 'Contigs', '>=1kb', 'Quality']]

        for sample_name, sample_data in self.summary_data.items():
            total_raw = sum(f['raw_reads'] for f in sample_data['fastp'].values())
            total_clean = sum(f['clean_reads'] for f in sample_data['fastp'].values())
            total_after_rrna = sum(b['total_clean_reads'] for b in sample_data['bowtie2'].values())
            assembly = sample_data['assembly']
            pass_rate = (total_clean / total_raw * 100) if total_raw > 0 else 0

            if assembly['avg_length'] > 300:
                quality = 'Good'
            elif assembly['avg_length'] > 200:
                quality = 'Fair'
            else:
                quality = 'Poor'

            summary_data.append([
                sample_name,
                f"{total_raw:,}",
                f"{total_clean:,}",
                f"{pass_rate:.1f}%",
                f"{total_after_rrna:,}",
                f"{assembly['total_contigs']:,}",
                f"{assembly['filtered_contigs_1kb']:,}",
                quality
            ])

        summary_table = Table(summary_data, colWidths=[1.2*inch, 0.9*inch, 0.9*inch, 0.7*inch, 0.9*inch, 0.8*inch, 0.7*inch, 0.7*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4472C4')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), normal_font),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        elements.append(summary_table)
        elements.append(Spacer(1, 0.3*inch))

        # 2. 组装详情表
        elements.append(Paragraph("2. Assembly Details", h2_style))

        assembly_data = [['Sample', 'Merged Reads', 'Merged Bases(Mb)', 'Contigs', 'Total Length(Mb)', 'Avg Len', 'Min', 'Max', '>=1kb']]

        for sample_name, sample_data in self.summary_data.items():
            merge = sample_data['merge']
            assembly = sample_data['assembly']

            assembly_data.append([
                sample_name,
                f"{merge['merged_reads_r1']:,}",
                f"{merge['merged_bases']/1e6:.2f}",
                f"{assembly['total_contigs']:,}",
                f"{assembly['total_length']/1e6:.2f}",
                f"{assembly['avg_length']:.1f}",
                f"{assembly['min_length']}",
                f"{assembly['max_length']}",
                f"{assembly['filtered_contigs_1kb']:,}"
            ])

        assembly_table = Table(assembly_data, colWidths=[1.0*inch, 0.9*inch, 0.9*inch, 0.7*inch, 0.9*inch, 0.6*inch, 0.6*inch, 0.6*inch, 0.6*inch])
        assembly_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#70AD47')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), normal_font),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        elements.append(assembly_table)
        elements.append(Spacer(1, 0.3*inch))

        # 3. 流程参数表
        elements.append(PageBreak())
        elements.append(Paragraph("3. Parameters Configuration", h2_style))

        params_data = [['Step', 'Parameter', 'Value', 'Description']]

        params_data.append(['Fastp', 'Quality', '-q 20', 'Remove low quality bases'])
        params_data.append(['Fastp', 'Min Length', '-l 50', 'Remove short reads'])
        params_data.append(['Fastp', 'Adapter', 'Enabled', 'Auto-detect PE adapters'])
        params_data.append(['Bowtie2', 'Mode', 'very-sensitive', 'Sensitive rRNA detection'])
        params_data.append(['Bowtie2', 'Database', 'zhongda_rRNAdb', 'Zhongda rRNA database'])
        params_data.append(['Megahit', 'Memory', '40GB', 'Available memory'])
        params_data.append(['Megahit', 'k-range', '27-141', 'k-mer range'])
        params_data.append(['Megahit', 'k-step', '12', 'k-mer step'])

        params_table = Table(params_data, colWidths=[1*inch, 1.2*inch, 1.5*inch, 2.5*inch])
        params_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#ED7D31')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTNAME', (0, 1), (-1, -1), normal_font),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        elements.append(params_table)
        elements.append(Spacer(1, 0.3*inch))

        # 4. 结论
        elements.append(Paragraph("4. Conclusions", h2_style))

        for sample_name, sample_data in self.summary_data.items():
            assembly = sample_data['assembly']

            conclusion = f"""
            <b>Sample: {sample_name}</b><br/>
            - Assembled {assembly['total_contigs']:,} contigs, total length {assembly['total_length']/1e6:.2f} Mb<br/>
            - Average length {assembly['avg_length']:.1f} bp, max {assembly['max_length']} bp<br/>
            - Filtered to {assembly['filtered_contigs_1kb']:,} contigs >=1kb for downstream analysis<br/>
            """
            p_style = ParagraphStyle('Conc', parent=styles['Normal'], fontName=normal_font, fontSize=10, leading=14)
            elements.append(Paragraph(conclusion, p_style))
            elements.append(Spacer(1, 0.1*inch))

        # 页脚
        elements.append(Spacer(1, 0.5*inch))
        footer_style = ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontName=normal_font,
            fontSize=8,
            textColor=colors.grey,
            alignment=1
        )
        elements.append(Paragraph("Workflow 1 Upstream Preprocessing | Generated by Snakemake", footer_style))

        doc.build(elements)


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Generate workflow summary report')
    parser.add_argument('--output-dir', '-o', default='example', help='Output directory')
    parser.add_argument('--sample-list', '-s', default='data/samples.txt', help='Sample list')
    parser.add_argument('--excel', '-e', default='Workflow1_Summary.xlsx', help='Excel output path')
    parser.add_argument('--pdf', '-p', default='Workflow1_Summary.pdf', help='PDF output path')

    args = parser.parse_args()

    print(f"Analyzing output directory: {args.output_dir}")
    print(f"Sample list: {args.sample_list}")

    summarizer = WorkflowSummary(args.output_dir)
    summarizer.generate_summary(args.sample_list)

    # 输出Excel
    print(f"Generating Excel report: {args.excel}")
    summarizer.to_excel(args.excel)

    # 输出PDF
    print(f"Generating PDF report: {args.pdf}")
    summarizer.to_pdf(args.pdf)

    print("Report generation complete!")


if __name__ == '__main__':
    main()