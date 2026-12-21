# B21 - main V6.7-T1 + V6.7-T2 盲测验收（20 篇）

- **锁定代码**：`main @ 15f08a42c79bd2d3f8be3ee94baeeb4ccc854a2e`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **输入锁定**：Main **20/20** + SI **12/12** SHA256 与 B18 `EVIDENCE_SHA256.txt` 一致
- **运行参数**：`--ocr --layout-backend yolo --layout-dpi 200 --semantic-provider none --workers 1 --min-free-memory-mb 256`
- **无 VLM / `opencode` CLI**；算法版本 2.1.0

## 裁决：CONDITIONAL GO

全部硬红线 PASS（真阴性 4/4、零回归 8/8 + 17/17、护栏拦截、运行健康 0/0/0/0）。V6.7-T1 达成 B1-P13 转 READY 的目标；V6.7-T2 在 24 个 F1 目标 Panel 上未产生新增恢复（与 B18 相同）。总耗时 5,754.9 s，高于 4,500-5,500 s 期望带 4.6%。

## A. 全局漏斗对照

| 运行 | CE 候选 | 物理曲线论文 | READY 论文 | READY Panel | 物理系列 | 物理点数 | SI X | SI 双轴 | SI READY | 耗时 s | 峰值 RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B1 | 4 | 1 | 1 | 2 | 13 | 531 | - | - | - | - | - |
| B6 | 8 | 4 | 4 | 5 | 29 | 2899 | 18 | 6 | 1 | - | - |
| B11/B12 | 8 | 5 | 5 | 8 | 33 | 3803 | 23 | 11 | 4 | 3,926.3 | 1,429.4 |
| B16 | 9 | 6 | 6 | 10 | 48 | 7670 | 23 | 11 | 4 | 4,950.1 | 1,363.8 |
| B18 | 12 | 8 | 7 | 17 | 84 | 17528 | 57 | 37 | 8 | 5,803.2 | 1,442.9 |
| **B21** | **12** | **8** | **8** | **18** | **84** | **17528** | **57** | **37** | **9** | **5,754.9** | **1,500.7** |

- CE 候选 **12 篇**，真实分母 16 → 召回率 **75%**。
- 异常曲线（flagged series）**0**；假 READY **0**。
- 峰值 RSS 1,500.7 MiB；失败 0 / 永久失败 0；7 篇 COMPLETED、13 篇 NEEDS_REVIEW（正常复核态）。

## B. V6.7-T1 专项（SI 图注挂接）

### B1. 12 篇含 SI 论文的 SI 非空 caption 挂接（B18 → B21）

| 论文 | B18 | B21 |
|---|---|---|
| B1-P01 | 22/23 | 22/23 |
| B1-P02 | 23/25 | 23/25 |
| B1-P05 | 18/21 | 18/21 |
| B1-P06 | 14/15 | 14/14 |
| B1-P08 | 24/35 | 24/35 |
| B1-P09 | 29/30 | 29/30 |
| B1-P10 | 0/22 | 20/22 |
| B1-P11 | 27/27 | 27/27 |
| B1-P13 | 2/34 | 34/34 |
| B1-P15 | 20/21 | 20/21 |
| B1-P16 | 13/13 | 13/13 |
| B1-P18 | 46/47 | 46/47 |

**合计：238/313 → 290/312（+52）**。跃升集中在 `B1-P13`（2/34 → 34/34）与 `B1-P10`（0/22 → 20/22）。

### B2. B1-P13 转化与新增 READY

- `SI_01_FIG_P0034_001`：图注长度 0 → **76**；`SI_01_FIG_P0035_001`：0 → **79**；两图 `profile_match_reason` 仍为 `RASTER_AXIS_TITLE_MATCH`、`target_y_axis_side` 仍为 RIGHT。
- `SI_01_FIG_P0034_001 / auto-single-frame`：`reported` 0 → **10**，双轴已校准 9，物理点 2,178，Y 范围 [5.4882, 102.8044]，X 单调 9/9，`readiness` `NOT_READY_UNRESOLVED_CONDITIONS` → **`READY_FOR_CAUSAL_REVIEW`**，`blocking_reasons` [NO_REPORTED_CONDITIONS] → **[]**。
- `SI_01_FIG_P0035_001`：`reported` 0 → 3，`NO_REPORTED_CONDITIONS` 已消除，仍余 `CURVES_MISSING_OR_UNCALIBRATED`（0 物理点）。
- `B1-P10`：两个已 READY 的 SI Panel `reported` 7 → 14 与 4 → 8（图注恢复带来的条件增量）。
- 全篇新增 READY Panel：**1**（B1-P13），B21 总 READY Panel 18。

## C. V6.7-T2 专项（X 轴下带回退）

### C1. F1 24 个目标 Panel 恢复（G1/G2/G5）

| 类别 | 目标数 | X 校准 | 双轴 | READY |
|---|---:|---:|---:|---:|
| G1 | 7 | 1 | 1 | 1 |
| G2 | 10 | 1 | 1 | 1 |
| G5 | 7 | 7 | 0 | 0 |
| **合计** | **24** | **9** | **2** | **2** |

- 精确 Panel 命中 23/24；**与 B18 完全一致**（B18：X 9 / 双轴 2 / READY 2）。
- 结论：本版下带回退没有改变任何 F1 目标的 X 校准结果。

### C2. B20a 关注的 5 篇论文（B18 → B21）

| 论文 | READY B18 | READY B21 | 点数 B18 | 点数 B21 | 双轴系列 B18 | 双轴系列 B21 |
|---|---:|---:|---:|---:|---:|---:|
| B1-P08 | 0 | 0 | 0 | 0 | 0 | 0 |
| B1-P13 | 0 | 1 | 2178 | 2178 | 11 | 11 |
| B1-P15 | 0 | 0 | 0 | 0 | 2 | 2 |
| B1-P16 | 0 | 0 | 0 | 0 | 0 | 0 |
| B1-P17 | 0 | 0 | 0 | 0 | 0 | 0 |

- `B1-P08 / P15 / P16 / P17`：Panel 级结果与 B18 一致，仍卡在 `CURVES_MISSING_OR_UNCALIBRATED`（X 轴锚点不足 / 轴文本证据未落盘）。
- `B1-P13`：唯一改善（+1 READY，见 B 节）。

## D. 硬红线与纯净度

### D1. 4 篇确认真阴性（raster / positive / READY）

| 论文 | RASTER_AXIS_TITLE_MATCH | POSITIVE_PATTERN_MATCH | READY |
|---|---:|---:|---:|
| B1-P02 | 0 | 0 | 0 |
| B1-P03 | 0 | 0 | 0 |
| B1-P04 | 0 | 0 | 0 |
| B1-P05 | 0 | 0 | 0 |

**4/4 PASS**（与 B18 相同）。

### D2. 零回归红线

| 项目 | 要求 | 实测 | 结果 |
|---|---|---|---|
| B11/B12 READY Panel 保留 | 8/8 | **8/8** | PASS |
| B18 READY Panel 保留 | 17/17 | **17/17** | PASS |
| 新增 READY | 须可解释 | 仅 B1-P13 SI_01_FIG_P0034_001（图注恢复） | PASS |

- `B1-P06` 2/2、`B1-P10` 4/4 READY Panel 均保留。
- SI 图总数 313 → 312：`B1-P06` 的 `SI_01_FIG_P0004_002`（B18 中图注为空、无 Panel/系列）不再单独输出；无 Panel/系列/READY 损失。

### D3. 护栏与 READY 合理性

- `B1-P01/MAIN_FIG_P4_02/af11` 与 `B1-P10/VEC_MAIN_P42_01/af07`：均为 `NOT_READY_PROFILE_PANEL_GATE`，`blocking_reasons=[TARGET_Y_AXIS_SIDE_SERIES_MISMATCH]` → 护栏有效。
- 全部 18 个 READY Panel：Y 范围落在 0-110 区间 **18/18**（无电压/容量/吸光度串台），X 单调 **18/18**，`reported >= 1` **18/18**，双轴校准 >= 1 系列 **18/18**，假 READY **0**。
- 双锚点 X 标定：X 已校准系列 **151**，其中双锚点 **151**（单锚点 0），与 B18 相同；每个含 X 校准的 Panel 都是全系列双锚点。

### D4. 运行健康

| 指标 | 实测 |
|---|---|
| 耗时 / 峰值 RSS | 5,754.9 s / 1,500.7 MiB |
| 失败 / 永久失败 / 重试 / 跳过 | 0 / 0 / 0 / 0（20 篇 attempt_count 均为 1） |
| `BrokenProcessPool` / Traceback | 0 / 0 |
| `sfd-panel-segmentation-*` 残留 | 无 |
| 缓存命中 / 活跃任务跳过 | 0 / 0 |

## READY Panel 明细（18 个）

| 论文 | Figure | Panel | 来源 | reported | 系列 | 双轴 | 点数 | Y 范围 | X 单调 |
|---|---|---|---:|---:|---:|---:|---|---|
| B1-P01 | MAIN_FIG_P5_03 | auto-frame-01 | MAIN | 3 | 3 | 2 | 137 | 10.2324-76.3545 | 2/2 |
| B1-P01 | SI_FIG_P30_22 | auto-frame-02 | SI | 6 | 3 | 2 | 118 | 97.4135-101.8461 | 2/2 |
| B1-P01 | SI_FIG_P30_22 | auto-frame-03 | SI | 6 | 3 | 2 | 938 | 56.6339-100.6641 | 2/2 |
| B1-P06 | MAIN_FIG_P7_06 | auto-frame-08 | MAIN | 20 | 10 | 9 | 3037 | 44.9966-101.1193 | 9/9 |
| B1-P06 | MAIN_FIG_P7_06 | auto-frame-09 | MAIN | 4 | 2 | 1 | 167 | 62.4515-88.5298 | 1/1 |
| B1-P09 | SI_FIG_P13_15 | auto-frame-01 | SI | 4 | 2 | 1 | 106 | 95.5814-98.3721 | 1/1 |
| B1-P10 | SI_01_FIG_P0021_001 | auto-frame-04 | SI | 14 | 7 | 6 | 436 | 5.2142-75.9824 | 6/6 |
| B1-P10 | SI_01_FIG_P0021_001 | auto-frame-07 | SI | 8 | 4 | 3 | 34 | 96.0211-96.7652 | 1/1 |
| B1-P10 | VEC_MAIN_P41_01 | auto-frame-07 | MAIN | 4 | 4 | 2 | 756 | 41.4491-108.5456 | 1/1 |
| B1-P10 | VEC_MAIN_P42_01 | auto-frame-02 | MAIN | 3 | 3 | 2 | 1059 | 92.5477-95.3813 | 1/1 |
| B1-P11 | SI_FIG_P16_15 | auto-frame-02 | SI | 8 | 4 | 3 | 213 | 41.3592-97.2816 | 3/3 |
| B1-P11 | SI_FIG_P16_15 | auto-frame-03 | SI | 10 | 5 | 4 | 798 | 0.1298-97.2165 | 3/3 |
| B1-P11 | SI_FIG_P19_18 | auto-single-frame | SI | 2 | 2 | 1 | 623 | 10.0547-90.1634 | 1/1 |
| B1-P13 | SI_01_FIG_P0034_001 | auto-single-frame | SI | 10 | 10 | 9 | 2178 | 5.4882-102.8044 | 9/9 |
| B1-P18 | MAIN_FIG_P10_04 | auto-frame-03 | MAIN | 24 | 8 | 6 | 484 | 25.4737-108.0 | 6/6 |
| B1-P18 | MAIN_FIG_P10_04 | auto-frame-05 | MAIN | 7 | 7 | 2 | 47 | 2.069-37.0115 | 2/2 |
| B1-P18 | MAIN_FIG_P65_47 | auto-single-frame | MAIN | 4 | 4 | 2 | 1959 | 0.6614-62.3315 | 2/2 |
| B1-P19 | MAIN_FIG_P8_05 | auto-frame-02 | MAIN | 22 | 11 | 10 | 1395 | 24.4971-103.0119 | 10/10 |

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B21_AUDIT_REPORT.md`
- `B21_SUMMARY.json`
- `B21_READY_SAMPLE_REDACTED.json`
- `EVIDENCE_SHA256.txt`
