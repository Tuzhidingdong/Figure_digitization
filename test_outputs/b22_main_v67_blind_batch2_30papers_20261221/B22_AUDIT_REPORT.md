# B22 - main V6.7 Batch 2 盲测泛化验收（30 篇全新未见论文）

- **锁定代码**：`main @ 15f08a42c79bd2d3f8be3ee94baeeb4ccc854a2e`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **抽样**：`papers_pdf` 3,305 个 PDF，文件名排序后以种子 **20261221** 确定性洗牌抽取 30 篇（不人为挑选 CE 论文）；配对 `papers_si` 的 SI PDF 一并只读复制。
- **零重叠校验**：30 篇 Main PDF SHA256 与 Batch 1（B1-P01..B1-P20）逐一比对，**0 篇重叠**、0 重复。
- **运行参数**：`--ocr --layout-backend yolo --layout-dpi 200 --semantic-provider none --workers 1 --min-free-memory-mb 256`；无 VLM / `opencode` CLI。

## 裁决：GO

全部硬红线 PASS：0 失败 / 0 重试 / 0 `BrokenProcessPool` / 无临时目录残留；0 可疑 READY、0 假 READY、0 异常曲线；护栏正常拦截。样本外 30 篇中 8 篇产出 16 个 READY Panel、25,465 个物理点。

## A. 样本构成与全局漏斗（对比 Batch 1 = B21）

| 指标 | B21（Batch 1，20 篇） | B22（Batch 2，30 篇） |
|---|---:|---:|
| 含 SI 论文 / 无 SI 论文 | 12 / 8 | **10 / 20** |
| CE 候选论文 | 12 | **12** |
| 双轴物理曲线论文 | 8 | **11** |
| READY 论文 | 8 | **8** |
| READY Panel | 18 | **16** |
| 物理系列 | 84 | **134** |
| 物理点数 | 17,528 | **25,465** |
| SI 非空 caption | 290/312 | **216/228** |
| SI X 校准 / 双轴 / SI READY | 57 / 37 / 9 | **56 / 52 / 10** |
| 总耗时 | 5,754.9 s | **7,146.9 s** |
| 篇均耗时 | 287.7 s | **238.2 s** |
| 单篇最长 | - | **549.0 s（B2-P03）** |
| 峰值 RSS | 1,500.7 MiB | **1,119.9 MiB** |

### CE 命中来源拆解

| 匹配来源 | 贡献论文数 | 贡献图数 |
|---|---:|---:|
| POSITIVE_PATTERN_MATCH | 6 | 11 |
| VECTOR_AXIS_TITLE_MATCH | 2 | 2 |
| RASTER_AXIS_TITLE_MATCH | 9 | 14 |

（同一论文可同时有多种命中来源。）

## B. 纯净度与防幻觉核查

### B1. 全部 READY Panel 逐一审计（16 个）

| 论文 | Figure | Panel | 来源 | profile_match_reason | target side | 双轴系列 | 物理点 | reported | Y 范围 | X 单调 |
|---|---|---|---|---|---|---:|---:|---:|---|---|
| B2-P03 | SI_01_FIG_P0009_001 | auto-frame-03 | SI | POSITIVE_PATTERN_MATCH | - | 8 | 295 | 27 | [25.437, 41.7435] | 8/8 |
| B2-P03 | SI_01_FIG_P0016_003 | auto-02 | SI | RASTER_AXIS_TITLE_MATCH | RIGHT | 4 | 800 | 5 | [63.2151, 101.2811] | 4/4 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-02 | MAIN | RASTER_AXIS_TITLE_MATCH | RIGHT | 13 | 3498 | 28 | [52.7535, 99.2532] | 13/13 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-05 | MAIN | RASTER_AXIS_TITLE_MATCH | RIGHT | 2 | 1579 | 6 | [82.7723, 99.3019] | 2/2 |
| B2-P12 | MAIN_FIG_P0009_001 | auto-frame-03 | MAIN | RASTER_AXIS_TITLE_MATCH | LEFT | 9 | 454 | 36 | [0.9006, 92.8558] | 9/9 |
| B2-P13 | SI_01_FIG_P0014_001 | auto-single-frame | SI | POSITIVE_PATTERN_MATCH | - | 3 | 1257 | 5 | [67.4404, 99.769] | 2/2 |
| B2-P13 | SI_01_FIG_P0015_001 | auto-frame-06 | SI | POSITIVE_PATTERN_MATCH | - | 2 | 607 | 3 | [88.595, 96.1001] | 2/2 |
| B2-P13 | SI_01_FIG_P0020_001 | auto-frame-02 | SI | POSITIVE_PATTERN_MATCH | - | 3 | 649 | 5 | [9.7434, 105.9985] | 3/3 |
| B2-P13 | SI_01_FIG_P0021_001 | auto-frame-03 | SI | POSITIVE_PATTERN_MATCH | - | 4 | 280 | 6 | [7.9257, 53.3552] | 4/4 |
| B2-P13 | SI_01_FIG_P0032_001 | auto-single-frame | SI | VECTOR_AXIS_TITLE_MATCH | RIGHT | 2 | 1840 | 3 | [53.4079, 99.735] | 2/2 |
| B2-P15 | SI_01_FIG_P0030_001 | auto-frame-01 | SI | RASTER_AXIS_TITLE_MATCH | LEFT | 6 | 753 | 8 | [54.3399, 100.7475] | 4/4 |
| B2-P15 | SI_01_FIG_P0030_001 | auto-frame-02 | SI | RASTER_AXIS_TITLE_MATCH | LEFT | 9 | 267 | 11 | [29.8975, 96.4349] | 8/8 |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-03 | SI | RASTER_AXIS_TITLE_MATCH | RIGHT | 5 | 222 | 12 | [11.6699, 20.6559] | 5/5 |
| B2-P19 | MAIN_FIG_P0008_001 | auto-frame-06 | MAIN | RASTER_AXIS_TITLE_MATCH | RIGHT | 3 | 838 | 4 | [67.6466, 100.5755] | 2/2 |
| B2-P28 | MAIN_FIG_P0011_001 | auto-frame-06 | MAIN | RASTER_AXIS_TITLE_MATCH | BOTH | 1 | 29 | 2 | [90.7704, 97.3818] | 1/1 |
| B2-P28 | MAIN_FIG_P0011_001 | auto-frame-07 | MAIN | RASTER_AXIS_TITLE_MATCH | BOTH | 2 | 156 | 3 | [49.0137, 72.0775] | 1/1 |

### B2. 可疑 READY 核查

- 按 Y 范围 0-110、负值/电压形态、> 120 容量形态、X 单调、`reported >= 1`、左右轴同时分配、目标侧无系列等规则逐项检查：**可疑 READY = 0**。
- 全部 16 个 READY Panel 的 Y 范围均落在 CE 合理区间（最小下界 0.9006，最大上界 106.0），无电压 / 容量 / 吸光度串台迹象。
- 观察项：`B2-P28` 两个 READY Panel 的 `target_y_axis_side` 为 BOTH，但已分配系列均为 LEFT（其余为 UNRESOLVED）；Y 范围仍在 CE 区间内，不构成红线。

### B3. 护栏与统计

| 指标 | 实测 |
|---|---|
| `TARGET_Y_AXIS_SIDE_SERIES_MISMATCH` 拦截 Panel | **5** |
| 双锚点 X 标定系列 / X 已校准系列 | **211 / 211**（单锚点 0） |
| 异常曲线（flagged series） | **0** |
| 假 READY（reported < 1） | **0** |

### B4. 运行健康

| 指标 | 实测 |
|---|---|
| 失败 / 永久失败 / 重试 / 跳过 | 0 / 0 / 0 / 0（30 篇 attempt_count 均为 1） |
| `BrokenProcessPool` / Traceback | 0 / 0 |
| `sfd-panel-segmentation-*` 残留 | 无 |
| 作业状态 | 12 COMPLETED + 18 NEEDS_REVIEW |

## C. 样本外阻塞分布（已召回但未 READY 的 Panel，Top 5）

| blocking_reason | Panel 次数 |
|---|---:|
| CURVES_MISSING_OR_UNCALIBRATED | 54 |
| NO_REPORTED_CONDITIONS | 25 |
| NON_TARGET_PANEL_AXIS_MISMATCH | 9 |
| TARGET_Y_AXIS_SIDE_SERIES_MISMATCH | 5 |
| PANEL_Y_RANGE_BELOW_TARGET_MIN | 2 |

- 最大提质杠杆仍是曲线/坐标校准（`CURVES_MISSING_OR_UNCALIBRATED`），其次为条件抽取（`NO_REPORTED_CONDITIONS`）。

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B22_AUDIT_REPORT.md`
- `B22_SUMMARY.json`
- `B22_READY_SAMPLE_REDACTED.json`
- `EVIDENCE_SHA256.txt`（30 篇 Main + 10 个配对 SI + 3 个报告文件）
