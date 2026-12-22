# B24 - main V7.0（T1+T2+T2b+T3）Batch 2 全量 30 篇端到端实测与下游供料验收

- **锁定代码**：`main @ 96e6090bb3d8fa9161e38e2f93fc7917c13552b3`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **输入锁定**：Batch 2 30 篇（Main **30/30** + SI **10/10** SHA256 与 B22 `EVIDENCE_SHA256.txt` 一致）
- **运行参数**：与 B22 一致（`--ocr --layout-backend yolo --layout-dpi 200 --semantic-provider none --workers 1 --min-free-memory-mb 256`）；零 VLM、零 `opencode` CLI
- **原始输出**：全新独立目录，不复用 B22 输出，保留供下游读取

## 裁决：CONDITIONAL GO

A/C/D 全部硬红线 PASS（0 失败 / 0 重试 / 0 跳过 / 0 `BrokenProcessPool` / 无临时目录残留；占位符与悬空引用清零；可疑 READY 0）。附带两项观察：`B2-P19/MAIN_FIG_P0008_001/af06` 由 READY 变为 `NON_TARGET_PANEL_AXIS_MISMATCH` 拦截（READY 论文 8 → 7，疑为 T3 门禁假阴性，需 Owner 判定）；READY Panel 的连续曲线 `y_unit` 透传率仅 27/76。

## A. 全局漏斗与运行健康（对比 B22）

| 指标 | B22 | **B24** |
|---|---:|---:|
| CE 候选论文 | 12 | **12** |
| 双轴物理曲线论文 | 11 | **11** |
| READY 论文 | 8 | **7** |
| READY Panel | 16 | **16** |
| 物理系列 | 134 | **134** |
| 物理点数 | 25,465 | **25,465** |
| SI READY | 10 | **11** |
| 总耗时 | 7,146.9 s | **7,490.2 s** |
| 篇均耗时 | 238.2 s | **249.7 s** |
| 单篇最长 | 549.0 s | **592.0 s（B2-P27）** |
| 峰值 RSS | 1,119.9 MiB | **1,298.2 MiB** |

- 作业状态：12 COMPLETED + 18 NEEDS_REVIEW；失败 0、永久失败 0、重试 0（attempt 均 1）、跳过 0、`BrokenProcessPool` 0、`sfd-panel-segmentation-*` 残留无。
- READY 集合变化：新增 `B2-P17/SI_01_FIG_P0015_001/af04`；失去 `B2-P19/MAIN_FIG_P0008_001/af06`（`NON_TARGET_PANEL_AXIS_MISMATCH`，其 y_label 为 OCR 片段 `ffi`、y_unit 为空）。
## B. V7.0-T1/T2/T2b 图例身份与因果准入

### B1. 全部 READY Panel（16 个）

| 论文 | Figure | Panel | 双轴 XY | 命名 | distinct | CONFIRMED_DIFFERENCE | entry_count | sources_available | BOUND 来源 |
|---|---|---|---:|---:|---:|---|---|---|---|
| B2-P03 | SI_01_FIG_P0009_001 | auto-frame-03 | 8 | 1 | 1 | 否 | 1 | INPLOT_SWATCH | INPLOT_SWATCH:1 |
| B2-P03 | SI_01_FIG_P0016_003 | auto-02 | 4 | 1 | 1 | 否 | 2 | CHROMATIC_TEXT_DIRECT,INPLOT_SWATCH | INPLOT_SWATCH:1 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-02 | 13 | 2 | 2 | 是 | 4 | CHROMATIC_TEXT_DIRECT,INPLOT_SWATCH | INPLOT_SWATCH:2 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-05 | 2 | 0 | 0 | 否 | 0 | - | - |
| B2-P12 | MAIN_FIG_P0009_001 | auto-frame-03 | 9 | 4 | 4 | 是 | 2 | CHROMATIC_TEXT_DIRECT,OUT_OF_PLOT_SWATCH | OUT_OF_PLOT_SWATCH:1, CHROMATIC_TEXT_DIRECT:1 |
| B2-P13 | SI_01_FIG_P0014_001 | auto-single-frame | 3 | 4 | 4 | 是 | 3 | CHROMATIC_TEXT_DIRECT | CHROMATIC_TEXT_DIRECT:3 |
| B2-P13 | SI_01_FIG_P0015_001 | auto-frame-06 | 2 | 1 | 1 | 否 | 3 | INPLOT_SWATCH | INPLOT_SWATCH:1 |
| B2-P13 | SI_01_FIG_P0020_001 | auto-frame-02 | 3 | 2 | 2 | 否 | 1 | INPLOT_SWATCH | INPLOT_SWATCH:1 |
| B2-P13 | SI_01_FIG_P0021_001 | auto-frame-03 | 4 | 1 | 1 | 否 | 0 | - | - |
| B2-P13 | SI_01_FIG_P0032_001 | auto-single-frame | 2 | 0 | 0 | 否 | 0 | - | - |
| B2-P15 | SI_01_FIG_P0030_001 | auto-frame-01 | 6 | 2 | 2 | 否 | 1 | INPLOT_SWATCH | INPLOT_SWATCH:1 |
| B2-P15 | SI_01_FIG_P0030_001 | auto-frame-02 | 9 | 1 | 1 | 否 | 0 | - | - |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-03 | 5 | 0 | 0 | 否 | 0 | - | - |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-04 | 3 | 3 | 3 | 是 | 2 | INPLOT_SWATCH | INPLOT_SWATCH:2 |
| B2-P28 | MAIN_FIG_P0011_001 | auto-frame-06 | 1 | 0 | 0 | 否 | 0 | - | - |
| B2-P28 | MAIN_FIG_P0011_001 | auto-frame-07 | 2 | 2 | 2 | 是 | 6 | CHROMATIC_TEXT_DIRECT,OUT_OF_PLOT_SWATCH | OUT_OF_PLOT_SWATCH:1, CHROMATIC_TEXT_DIRECT:1 |

### B2. 汇总

- **`distinct_names >= 2` 的 READY Panel：7**（B22：1）；其中排除 `series_NN` 合成名后仍有 >= 2 个真实异名的是 **5** 个。
- **`CONFIRMED_DIFFERENCE` 的 READY Panel：5**（按字面字段；B22 字面为 7，但这 7 个中没有任何一个拥有 >= 2 个真实异名（多为单一 `series_NN` 或重复 `BE`），真实异名基线为 **0**，与本派单给出的 B22 基线一致）。
- 图例来源分布（BOUND）：INPLOT_SWATCH、CHROMATIC_TEXT_DIRECT、OUT_OF_PLOT_SWATCH 均出现在上表；多数 Panel 同时具备 INPLOT_SWATCH 与 CHROMATIC_TEXT_DIRECT 候选。
- `entry_count = 0` 的 Panel（未检出图例）：`B2-P10/af05`、`B2-P13/SI_01_FIG_P0021_001/af03`、`B2-P13/SI_01_FIG_P0032_001/single`、`B2-P15/af02`、`B2-P17/af03`、`B2-P28/af06`。

### B3. 点名核验

1. `B2-P03 / SI_01_FIG_P0009_001 / af03`：标签仅 `BE`，**0 重复图例名** → 1-to-1 互斥 PASS。
2. `B2-P15 / SI_01_FIG_P0030_001 / af01`：绑定标签为 `IHF/Zn 0 GP/Zn`、`series_01`，`-2 -2` 与 `3 mA cm² for 3 mAh cm` 等工况注释串**已被过滤** → PASS（`series_01` 为合成名，仍待后续清理）。

## C. V7.0-T3 轴单位透传与非目标单位门禁

| 指标 | B22 | **B24** |
|---|---:|---:|
| READY Panel 连续曲线 `y_unit` 非空 | 0/76 | **27/76（35.5%）** |
| `y_unit` 取值分布 | 全空 | **{"%": 27, "null": 49}** |
| `axis_calibration.y.unit`（`y_calibration.unit`）非空 | 0/76 | **27/76** |
| `NON_TARGET_PANEL_AXIS_MISMATCH` 拦截 | 9 | **15** |
| `TARGET_Y_AXIS_SIDE_SERIES_MISMATCH` 拦截 | 5 | **5** |

- `B2-P09`（B22 曾见 y ∈ [0.17, 0.99]）：`y_label = M`（摩尔浓度）、`y_unit = null`；Panel `auto-01-sub-02` y ∈ [0.447, 1.3182]、`auto-02-sub-02` y ∈ [0.1696, 0.2297]，全部 **NOT_READY**（`PANEL_Y_RANGE_BELOW_TARGET_MIN` / `NO_REPORTED_CONDITIONS` / `CURVES_MISSING_OR_UNCALIBRATED`）→ 非 CE 曲线未被放行。

## D. 纯净度硬红线（全部导出 Panel）

| 项目 | 要求 | 实测 | 结果 |
|---|---|---:|---|
| `marker:*` / `marker-overlap-*` / `track-*` / `unnamed*` 占位符 | 0 | **0 / 0 / 0 / 0**（B22 合计 53） | **PASS** |
| 悬空 `series_id`（contrast + unresolved by_series） | 0 | **0 / 3,107** | **PASS** |
| 异常曲线（flagged series） | 0 | **0** | **PASS** |
| 假 READY（reported < 1） | 0 | **0** | **PASS** |
| 可疑 READY（Y 越界 / X 非单调 / reported < 1） | 0 | **0**（16 个 READY Panel 全部 Y ∈ 0-110、X 单调 n/n、reported >= 2） | **PASS** |

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B24_AUDIT_REPORT.md`
- `B24_SUMMARY.json`
- `B24_READY_SAMPLE_REDACTED.json`
- `EVIDENCE_SHA256.txt`（30 篇 Main + 10 篇 SI + 3 个报告文件）
