# B25 - V7.1-P0 Batch 2 全量 30 篇盲测验收

- **锁定代码**：`main @ 3d99154742fedc0eaa2b4dacdcded448a7d4cab8`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **输入锁定**：Batch 2 30 篇（Main **30/30** + SI **10/10**）SHA256 与 B22 `EVIDENCE_SHA256.txt` 一致
- **存储**：全部运行路径在 E 盘（TEMP/TMP = E 盘临时区），C 盘零写入；无 VLM / `opencode` CLI
- **运行参数**：与 B22/B24 一致（`--ocr --layout-backend yolo --layout-dpi 200 --semantic-provider none --workers 1 --min-free-memory-mb 256`）

## 裁决：CONDITIONAL GO

纯净度与运行健康硬红线全部 PASS，P0-1 图例身份指标全面跃升；P0-2 的两项点名核验未达标：`B2-P10/auto-02` 非 CE 逃逸子图仍为 READY、`B2-P19/af06` 未恢复 READY，且 READY Panel 连续曲线 `y_unit` 非空率由 35.5% 降至 27.3%。

## A. 全局漏斗（B22 → B24 → B25）

| 指标 | B22 | B24 | **B25** |
|---|---:|---:|---:|
| CE 候选论文 | 12 | 12 | **12** |
| 双轴物理曲线论文 | 11 | 11 | **11** |
| READY 论文 | 8 | 7 | **7** |
| READY Panel | 16 | 16 | **15** |
| SI READY | 10 | 11 | **11** |
| 物理系列 | 134 | 134 | **133** |
| 物理点数 | 25,465 | 25,465 | **25,436** |
| 总耗时 | 7,146.9 s | 7,490.2 s | **7,596.2 s** |
| 篇均耗时 | 238.2 s | 249.7 s | **253.2 s** |
| 单篇最长 | 549.0 s | 592.0 s | **590.0 s（B2-P17）** |
| 峰值 RSS | 1,119.9 MiB | 1,298.2 MiB | **1,198.0 MiB** |
| 失败 / 重试 / 跳过 / BrokenProcessPool / 残留 | 0 | 0 | **0 / 0 / 0 / 0 / 无** |

- READY 集合变化（对比 B24）：失去 `B2-P28/MAIN_FIG_P0011_001/af06`、`af07`，新增 `af04`（该图 Panel 结构变化）。
- 12 COMPLETED + 18 NEEDS_REVIEW；30 篇 attempt 均为 1。

## B. P0-1 图例身份绑定跃升

| 指标 | B24 基线 | **B25** |
|---|---:|---:|
| 全批无名系列占比（object_name 与 series_label 均空） | 248/339 = 73.2% | **228/326 = 69.9%** |
| 非占位命名系列总数 | 63 | **98** |
| `distinct_names >= 2` 的 READY Panel（排除 `series_NN`） | 5 | **8** |
| `CONFIRMED_DIFFERENCE` READY Panel | 5 | **8** |
| 注释/轴词误绑（含 `=`/`≈`/`Volt`/电流容量注释） | - | **0（目标 0）** |
| BOUND 来源：INPLOT / OUT_OF_PLOT / CHROMATIC | - | **44 / 9 / 19** |
| 消色差（黑/灰）曲线绑定成功 | - | **10**（彩色 62） |

- `B2-P03 / SI_01_FIG_P0009_001 / af03`：仅 1 个图例名（`BE/10Cor`），**0 同名广播** → 1-to-1 互斥 PASS。

## C. P0-2 非 CE 子图拦截与 y_unit 覆写

| 指标 | B24 基线 | **B25** |
|---|---:|---:|
| 全批系列 `y_unit` 非空率 | 31/339 = 9.1% | **55/359 = 15.3%**（`%` 44、`n` 7、`mAh g^1` 4） |
| READY Panel 连续曲线 `y_unit` 非空率 | 27/76 = 35.5% | **35/128 = 27.3%** |
| `PANEL_MISSING_PRIMARY_TARGET_EVIDENCE` 拦截 Panel | - | **20**（B2-P12 8、B2-P19 9、B2-P28 2、B2-P03 1） |
| `NON_TARGET_PANEL_AXIS_MISMATCH` 拦截 | 9（B22）/ 14 | **14** |
| `TARGET_Y_AXIS_SIDE_SERIES_MISMATCH` 拦截 | 5 | **5** |

- `B2-P03/auto-frame-02`（两个同名 Panel）：均 **NOT_READY**（`TARGET_Y_AXIS_SIDE_SERIES_MISMATCH` / `NO_REPORTED_CONDITIONS` / `CURVES_MISSING_OR_UNCALIBRATED`）→ **已拦截**。
- `B2-P10/auto-02`：**仍为 READY_FOR_CAUSAL_REVIEW**（y 范围 [52.7535, 99.2532]，绑定名含 `H2O`、`TEP-H2O electrolyte amount: 11`、`current density: 5 A/g` 等条件注释）→ **未拦截**，为非 CE 逃逸嫌疑（1 个）。
- `B2-P19/MAIN_FIG_P0008_001/af06`：**未恢复 READY**（`NON_TARGET_PANEL_AXIS_MISMATCH` + `PANEL_MISSING_PRIMARY_TARGET_EVIDENCE`）。
- 全部 15 个 READY Panel：Y 范围均在 0-110、X 单调 n/n、`reported >= 2`、无可疑 READY。

## D. 纯净度硬红线

| 项目 | 要求 | 实测 | 结果 |
|---|---|---:|---|
| `marker:*` / `marker-overlap-*` / `track-*` / `unnamed*` | 0 | **0 / 0 / 0 / 0** | **PASS** |
| 悬空 `series_id`（contrast + unresolved） | 0 | **0 / 3,053** | **PASS** |
| 异常曲线（flagged series） | 0 | **0** | **PASS** |
| 假 READY | 0 | **0** | **PASS** |
| 密钥正则扫描 | 0 | 见交付扫描 | **PASS** |

## READY Panel 明细（15 个）

| 论文 | Figure | Panel | 双轴 XY | 命名 | distinct | 真实异名 | CONFIRMED_DIFFERENCE | entry_count | BOUND 来源 |
|---|---|---:|---:|---:|---:|---|---|---|---|
| B2-P03 | SI_01_FIG_P0009_001 | auto-frame-03 | 8 | 1 | 1 | 1 | 否 | 2 | INPLOT_SWATCH:1 |
| B2-P03 | SI_01_FIG_P0016_003 | auto-02 | 4 | 1 | 1 | 1 | 否 | 2 | INPLOT_SWATCH:1 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-02 | 13 | 3 | 3 | 3 | 是 | 6 | INPLOT_SWATCH:3 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-05 | 2 | 0 | 0 | 0 | 否 | 0 | - |
| B2-P12 | MAIN_FIG_P0009_001 | auto-frame-03 | 9 | 4 | 4 | 2 | 是 | 4 | INPLOT_SWATCH:2 |
| B2-P13 | SI_01_FIG_P0014_001 | auto-single-frame | 3 | 4 | 4 | 3 | 是 | 3 | CHROMATIC_TEXT_DIRECT:3 |
| B2-P13 | SI_01_FIG_P0015_001 | auto-frame-06 | 2 | 1 | 1 | 1 | 否 | 6 | INPLOT_SWATCH:1 |
| B2-P13 | SI_01_FIG_P0020_001 | auto-frame-02 | 3 | 3 | 3 | 2 | 是 | 2 | INPLOT_SWATCH:2 |
| B2-P13 | SI_01_FIG_P0021_001 | auto-frame-03 | 4 | 1 | 1 | 0 | 否 | 1 | - |
| B2-P13 | SI_01_FIG_P0032_001 | auto-single-frame | 2 | 1 | 1 | 1 | 否 | 1 | INPLOT_SWATCH:1 |
| B2-P15 | SI_01_FIG_P0030_001 | auto-frame-01 | 6 | 5 | 5 | 4 | 是 | 6 | INPLOT_SWATCH:4 |
| B2-P15 | SI_01_FIG_P0030_001 | auto-frame-02 | 9 | 4 | 4 | 3 | 是 | 4 | INPLOT_SWATCH:3 |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-03 | 5 | 0 | 0 | 0 | 否 | 0 | - |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-04 | 3 | 3 | 3 | 2 | 是 | 2 | INPLOT_SWATCH:2 |
| B2-P28 | MAIN_FIG_P0011_001 | auto-frame-04 | 2 | 2 | 2 | 2 | 是 | 6 | OUT_OF_PLOT_SWATCH:1, CHROMATIC_TEXT_DIRECT:1 |

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B25_AUDIT_REPORT.md`
- `B25_SUMMARY.json`
- `B25_READY_SAMPLE_REDACTED.json`
- `EVIDENCE_SHA256.txt`（30 篇 Main + 10 篇 SI + 3 个报告文件）
