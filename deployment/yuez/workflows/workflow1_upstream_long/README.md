# Workflow 1 (长读)

长读(ONT/PacBio)上游预处理流程：flye 组装 -> contig 重命名 + 1kb 过滤。
下游与双端/单端共用 `contig_filter` -> W2 病毒识别。
