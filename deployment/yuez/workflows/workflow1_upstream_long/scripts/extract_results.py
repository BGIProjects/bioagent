#!/usr/bin/env python3
"""
从 workflow1_upstream 结果目录提取结构化指标与关键产物路径。

仅需提供流程输出根目录（含 filter/、merge/、assembly/），即可用于本流程或其他平台
跑出的结果；缺失文件对应字段留空，不中断提取。

用法:
  python extract_results.py -i /path/to/workflow1_output
  python extract_results.py -i /path/to/output -o /path/to/extracted --sample-list samples.txt
  python extract_results.py -i /path/to/output --format json xlsx
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import pandas as pd
except ImportError:
    pd = None  # type: ignore


WORKFLOW_NAME = "workflow1_upstream"
VERSION = "1.0.0"


def parse_seqkit_stat(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    lines = [ln for ln in path.read_text(errors="replace").splitlines() if ln.strip()]
    if len(lines) < 2 or not lines[0].startswith("file"):
        return {}

    header = lines[0].split()
    data = lines[-1].split()
    n_vals = len(header) - 1
    if len(data) < n_vals:
        return {}
    vals = data[-n_vals:]
    row = dict(zip(header[1:], vals))

    def _num(key: str, as_int: bool = True) -> Optional[float]:
        if key not in row:
            return None
        v = row[key].replace(",", "")
        return int(v) if as_int else float(v)

    out: Dict[str, Any] = {
        "num_seqs": _num("num_seqs"),
        "sum_len_bp": _num("sum_len"),
        "avg_len": _num("avg_len", as_int=False),
        "min_len": _num("min_len"),
        "max_len": _num("max_len"),
    }
    if "Q20(%)" in row:
        out["q20_pct"] = float(row["Q20(%)"])
    if "Q30(%)" in row:
        out["q30_pct"] = float(row["Q30(%)"])
    if "GC(%)" in row:
        out["gc_pct"] = float(row["GC(%)"])
    return out


def count_fasta(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    n, total, mx, mn = 0, 0, 0, None
    cur_len = 0
    try:
        with path.open() as fh:
            for line in fh:
                if line.startswith(">"):
                    if cur_len > 0:
                        total += cur_len
                        mx = max(mx, cur_len)
                        mn = cur_len if mn is None else min(mn, cur_len)
                        n += 1
                    cur_len = 0
                else:
                    cur_len += len(line.strip())
        if cur_len > 0:
            total += cur_len
            mx = max(mx, cur_len)
            mn = cur_len if mn is None else min(mn, cur_len)
            n += 1
    except OSError:
        return {}
    if n == 0:
        return {"num_seqs": 0, "sum_len_bp": 0, "avg_len": 0.0, "min_len": 0, "max_len": 0}
    return {
        "num_seqs": n,
        "sum_len_bp": total,
        "avg_len": total / n,
        "min_len": mn,
        "max_len": mx,
    }


def parse_fastp_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return {}

    summary = data.get("summary", {})
    before = summary.get("before_filtering", {})
    after = summary.get("after_filtering", {})
    fr = data.get("filtering_result", {})
    dup = data.get("duplication", {})
    ac = data.get("adapter_cutting", {})

    reads_before = before.get("total_reads")
    reads_after = after.get("total_reads")
    retention = (reads_after / reads_before) if reads_before else None

    return {
        "reads_before": reads_before,
        "bases_before": before.get("total_bases"),
        "q20_before": before.get("q20_rate"),
        "q30_before": before.get("q30_rate"),
        "gc_before": before.get("gc_content"),
        "reads_after_fastp": reads_after,
        "bases_after_fastp": after.get("total_bases"),
        "q20_after_fastp": after.get("q20_rate"),
        "q30_after_fastp": after.get("q30_rate"),
        "gc_after_fastp": after.get("gc_content"),
        "read_retention_fastp": retention,
        "passed_filter_reads": fr.get("passed_filter_reads"),
        "low_quality_reads": fr.get("low_quality_reads") or fr.get("reads_failed_due_to_low_quality"),
        "too_short_reads": fr.get("too_short_reads") or fr.get("reads_failed_due_to_too_short"),
        "adapter_trimmed_reads": ac.get("adapter_trimmed_reads") or fr.get("reads_with_adapter"),
        "duplication_rate": dup.get("rate"),
    }


def load_sample_manifest(sample_list: Optional[Path]) -> Tuple[Dict[str, List[str]], List[str]]:
    """run_id -> sample_name 映射，以及样本顺序列表。"""
    sample_to_runs: Dict[str, List[str]] = {}
    if not sample_list or not sample_list.is_file():
        return sample_to_runs, []

    for line in sample_list.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        run_id, sample_name = parts[0], parts[1]
        sample_to_runs.setdefault(sample_name, []).append(run_id)

    sample_order = list(sample_to_runs.keys())
    return sample_to_runs, sample_order


def discover_from_dirs(result_dir: Path) -> Tuple[List[str], List[str], Dict[str, List[str]]]:
    """从目录结构发现 run / sample；无 manifest 时 sample_to_runs 为空。"""
    filter_dir = result_dir / "filter"
    merge_dir = result_dir / "merge"
    assembly_dir = result_dir / "assembly"

    runs = sorted([p.name for p in filter_dir.iterdir() if p.is_dir()]) if filter_dir.is_dir() else []
    merge_samples = sorted([p.name for p in merge_dir.iterdir() if p.is_dir()]) if merge_dir.is_dir() else []
    assembly_samples = sorted([p.name for p in assembly_dir.iterdir() if p.is_dir()]) if assembly_dir.is_dir() else []
    samples = sorted(set(merge_samples) | set(assembly_samples))
    return runs, samples, {}


def find_sample_list(result_dir: Path, explicit: Optional[Path]) -> Optional[Path]:
    if explicit and explicit.is_file():
        return explicit
    candidates = [
        result_dir / "samples.txt",
        result_dir.parent / "lists" / "w1_samples.txt",
        result_dir / "data" / "samples.txt",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def artifact_paths(result_dir: Path, sample_id: str) -> Dict[str, Any]:
    merge_dir = result_dir / "merge" / sample_id
    assembly_dir = result_dir / "assembly" / sample_id
    paths = {
        "merge_r1_fq": merge_dir / "cleanreads_r1.fq.gz",
        "merge_r2_fq": merge_dir / "cleanreads_r2.fq.gz",
        "merge_r1_stat": merge_dir / "cleanreads_r1.fq.stat.txt",
        "merge_r2_stat": merge_dir / "cleanreads_r2.fq.stat.txt",
        "assembly_fa": assembly_dir / f"{sample_id}.contigs.fa",
        "assembly_stat": assembly_dir / f"{sample_id}.contigs.stat.txt",
        "assembly_fa_1kb_renamed": assembly_dir / f"{sample_id}.contigs.1kb.renamed.fa",
    }
    row: Dict[str, Any] = {"sample_id": sample_id}
    for key, path in paths.items():
        row[f"{key}_path"] = str(path) if path.is_file() else None
        row[f"{key}_exists"] = path.is_file()
    return row


def extract_run_qc(result_dir: Path, run_id: str, sample_id: Optional[str]) -> Dict[str, Any]:
    row: Dict[str, Any] = {"run_id": run_id, "sample_id": sample_id}
    filter_dir = result_dir / "filter" / run_id

    fastp = parse_fastp_json(filter_dir / "01_fastp.json")
    row.update(fastp)

    for suffix, prefix in [
        ("01_fastp_r1.fq.stat.txt", "fastp_r1"),
        ("01_fastp_r2.fq.stat.txt", "fastp_r2"),
        ("cleanreads_r1.fq.stat.txt", "clean_r1"),
        ("cleanreads_r2.fq.stat.txt", "clean_r2"),
    ]:
        st = parse_seqkit_stat(filter_dir / suffix)
        if st:
            row[f"{prefix}_reads"] = st.get("num_seqs")
            row[f"{prefix}_bases"] = st.get("sum_len_bp")
            row[f"{prefix}_avg_len"] = st.get("avg_len")

    if row.get("fastp_r1_reads") and row.get("clean_r1_reads"):
        row["rrna_retention_r1"] = row["clean_r1_reads"] / row["fastp_r1_reads"]
    if row.get("fastp_r2_reads") and row.get("clean_r2_reads"):
        row["rrna_retention_r2"] = row["clean_r2_reads"] / row["fastp_r2_reads"]

    row["fastp_json_exists"] = (filter_dir / "01_fastp.json").is_file()
    row["cleanreads_stat_exists"] = (filter_dir / "cleanreads_r1.fq.stat.txt").is_file()
    return row


def extract_sample(result_dir: Path, sample_id: str, run_ids: List[str]) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "sample_id": sample_id,
        "n_runs": len(run_ids),
        "run_ids": ",".join(run_ids) if run_ids else None,
    }

    merge_dir = result_dir / "merge" / sample_id
    for end in ("r1", "r2"):
        st = parse_seqkit_stat(merge_dir / f"cleanreads_{end}.fq.stat.txt")
        if st:
            row[f"merge_{end}_reads"] = st.get("num_seqs")
            row[f"merge_{end}_bases"] = st.get("sum_len_bp")
            row[f"merge_{end}_q30_pct"] = st.get("q30_pct")
            row[f"merge_{end}_gc_pct"] = st.get("gc_pct")

    assembly_dir = result_dir / "assembly" / sample_id
    ast = parse_seqkit_stat(assembly_dir / f"{sample_id}.contigs.stat.txt")
    if not ast:
        ast = parse_seqkit_stat(assembly_dir / f"{sample_id}.contigs.1kb.stat.txt")
    if ast:
        row["contigs_all_n"] = ast.get("num_seqs")
        row["contigs_all_bp"] = ast.get("sum_len_bp")
        row["contigs_avg_len"] = ast.get("avg_len")
        row["contigs_min_len"] = ast.get("min_len")
        row["contigs_max_len"] = ast.get("max_len")

    fa1k = assembly_dir / f"{sample_id}.contigs.1kb.renamed.fa"
    fa1k_stat = count_fasta(fa1k)
    if fa1k_stat:
        row["contigs_ge1kb_n"] = fa1k_stat.get("num_seqs")
        row["contigs_ge1kb_bp"] = fa1k_stat.get("sum_len_bp")
        row["contigs_ge1kb_avg_len"] = fa1k_stat.get("avg_len")
        row["contigs_ge1kb_max_len"] = fa1k_stat.get("max_len")

    row.update(artifact_paths(result_dir, sample_id))
    return row


def build_summary_row(sample_row: Dict[str, Any]) -> Dict[str, Any]:
    sid = sample_row.get("sample_id")
    r1 = sample_row.get("merge_r1_reads")
    r2 = sample_row.get("merge_r2_reads")
    merged_read_pairs = None
    if r1 is not None and r2 is not None:
        merged_read_pairs = min(r1, r2)
    elif r1 is not None:
        merged_read_pairs = r1
    merged_reads_total = None
    if r1 is not None or r2 is not None:
        merged_reads_total = (r1 or 0) + (r2 or 0)
    return {
        "sample_id": sid,
        "n_runs": sample_row.get("n_runs"),
        "merged_reads_r1": r1,
        "merged_reads_r2": r2,
        "merged_read_pairs": merged_read_pairs,
        "merged_reads_total": merged_reads_total if merged_reads_total else None,
        "merged_bases_total": (
            (sample_row.get("merge_r1_bases") or 0) + (sample_row.get("merge_r2_bases") or 0)
            if sample_row.get("merge_r1_bases") or sample_row.get("merge_r2_bases")
            else None
        ),
        "contigs_all_n": sample_row.get("contigs_all_n"),
        "contigs_all_bp": sample_row.get("contigs_all_bp"),
        "contigs_avg_len": sample_row.get("contigs_avg_len"),
        "contigs_ge1kb_n": sample_row.get("contigs_ge1kb_n"),
        "contigs_ge1kb_bp": sample_row.get("contigs_ge1kb_bp"),
        "assembly_fa_1kb_renamed_exists": sample_row.get("assembly_fa_1kb_renamed_exists"),
        "assembly_fa_1kb_renamed_path": sample_row.get("assembly_fa_1kb_renamed_path"),
    }


def extract_all(
    result_dir: Path,
    sample_list: Optional[Path] = None,
) -> Dict[str, Any]:
    result_dir = result_dir.resolve()
    if not result_dir.is_dir():
        raise FileNotFoundError(f"结果目录不存在: {result_dir}")

    manifest_path = find_sample_list(result_dir, sample_list)
    sample_to_runs, manifest_samples = load_sample_manifest(manifest_path)
    discovered_runs, discovered_samples, _ = discover_from_dirs(result_dir)

    runs = sorted(set(discovered_runs) | {r for rs in sample_to_runs.values() for r in rs})
    samples = sorted(set(discovered_samples) | set(manifest_samples) | set(sample_to_runs.keys()))

    run_to_sample: Dict[str, Optional[str]] = {}
    for sample_id, run_ids in sample_to_runs.items():
        for run_id in run_ids:
            run_to_sample[run_id] = sample_id

    run_qc_rows = [extract_run_qc(result_dir, run_id, run_to_sample.get(run_id)) for run_id in runs]
    sample_rows = [
        extract_sample(result_dir, sid, sample_to_runs.get(sid, [])) for sid in samples
    ]
    summary_rows = [build_summary_row(r) for r in sample_rows]

    return {
        "workflow": WORKFLOW_NAME,
        "version": VERSION,
        "result_dir": str(result_dir),
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "sample_list": str(manifest_path) if manifest_path else None,
        "counts": {
            "runs": len(runs),
            "samples": len(samples),
        },
        "tables": {
            "run_qc": run_qc_rows,
            "samples": sample_rows,
            "summary": summary_rows,
        },
    }


def write_json(payload: Dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))


def write_xlsx(payload: Dict[str, Any], path: Path) -> None:
    if pd is None:
        raise RuntimeError("导出 Excel 需要 pandas 与 openpyxl: pip install pandas openpyxl")

    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "workflow": payload.get("workflow"),
        "version": payload.get("version"),
        "result_dir": payload.get("result_dir"),
        "extracted_at": payload.get("extracted_at"),
        "sample_list": payload.get("sample_list"),
        "runs": payload.get("counts", {}).get("runs"),
        "samples": payload.get("counts", {}).get("samples"),
    }
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        pd.DataFrame([meta]).to_excel(writer, sheet_name="meta", index=False)
        for sheet, key in [
            ("run_qc", "run_qc"),
            ("samples", "samples"),
            ("summary", "summary"),
        ]:
            rows = payload.get("tables", {}).get(key, [])
            df = pd.DataFrame(rows) if rows else pd.DataFrame()
            df.to_excel(writer, sheet_name=sheet, index=False)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="从 workflow1_upstream 结果目录提取结构化指标与产物路径",
    )
    parser.add_argument(
        "-i", "--result-dir",
        required=True,
        help="workflow1 输出根目录（含 filter/ merge/ assembly/）",
    )
    parser.add_argument(
        "-o", "--output-dir",
        default=None,
        help="提取结果输出目录（默认: <result-dir>/extracted）",
    )
    parser.add_argument(
        "-s", "--sample-list",
        default=None,
        help="可选样本表（run_id sample_name fq1 fq2），用于 run→sample 映射",
    )
    parser.add_argument(
        "--format",
        nargs="+",
        choices=["json", "xlsx"],
        default=["json", "xlsx"],
        help="输出格式（默认 json + xlsx）",
    )
    parser.add_argument(
        "--prefix",
        default="workflow1_upstream",
        help="输出文件名前缀",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result_dir = Path(args.result_dir)
    output_dir = Path(args.output_dir or (result_dir / "extracted"))
    sample_list = Path(args.sample_list) if args.sample_list else None

    payload = extract_all(result_dir, sample_list)

    written: List[str] = []
    if "json" in args.format:
        json_path = output_dir / f"{args.prefix}_extracted.json"
        write_json(payload, json_path)
        written.append(str(json_path))
    if "xlsx" in args.format:
        xlsx_path = output_dir / f"{args.prefix}_extracted.xlsx"
        write_xlsx(payload, xlsx_path)
        written.append(str(xlsx_path))

    print(f"提取完成: {payload['counts']['runs']} runs, {payload['counts']['samples']} samples")
    for p in written:
        print(f"  -> {p}")


if __name__ == "__main__":
    main()
