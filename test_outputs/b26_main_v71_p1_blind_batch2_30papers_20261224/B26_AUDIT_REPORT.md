# B26 - V7.1-P1 Batch 2 全量 30 篇盲测验收

- **锁定代码**：`main @ 0667048bb590f83b7330f79d485ad1960e9008ae`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **输入锁定**：Batch 2 30 篇（Main **30/30** + SI **10/10**）SHA256 与 B22/B25 `EVIDENCE_SHA256.txt` 一致（两份清单相同）
- **存储**：全程 E 盘（TEMP/TMP 与缓存目录均指向 E 盘运行区），C 盘零写入；无 VLM / `opencode` CLI
- **运行参数**：与 B22/B24/B25 一致（`--ocr --layout-backend yolo --layout-dpi 200 --semantic-provider none --workers 1 --min-free-memory-mb 256`）

## 裁决：CONDITIONAL GO

纯净度与运行健康硬红线全部 PASS，T1 两项清零目标完全达成，T3 同源 `_branch_XX` 拼接 0 插值达成；但 T2/T3 仍存未闭环项：READY Panel 连续曲线 `y_unit` 非空率未提升（35.8% vs B25 36.0%）、`B2-P13` 5 个 READY Panel `y_unit` 均未补回、`B2-P10/auto-02` 非 CE 逃逸未拦截、`B2-P15/af02` 的 `AS-IHF/Zn` 未彻底过滤、命名指标轻微回落。

## A. 全局漏斗（B22 → B24 → B25 → B26）

| 指标 | B22 | B24 | B25 | **B26** |
|---|---:|---:|---:|---:|
| CE 候选论文 | 12 | 12 | 12 | **12** |
| 双轴物理曲线论文 | 11 | 11 | 11 | **11** |
| READY 论文 | 8 | 7 | 7 | **7** |
| READY Panel | 16 | 16 | 15 | **15** |
| SI READY | 10 | 11 | 11 | **11** |
| 物理系列 | 134 | 134 | 133 | **134** |
| 物理点数 | 25,465 | 25,465 | 25,436 | **25,436** |
| 总耗时 | 7,146.9 s | 7,490.2 s | 7,596.2 s | **7,908.9 s** |
| 篇均耗时 | 238.2 s | 249.7 s | 253.1 s | **263.5 s** |
| 单篇最长 | 549.0 s | 592.0 s | 590.0 s | **635.0 s（B2-P03）** |
| 峰值 RSS | 1,119.9 MiB | 1,298.2 MiB | 1,198.0 MiB | **1,154.6 MiB** |
| 失败 / 重试 / 跳过 / `BrokenProcessPool` / 残留 | 0 | 0 | 0 | **0 / 0 / 0 / 0 / 无** |

- READY Panel 集合与 B25 完全一致（15 个）；12 COMPLETED + 18 NEEDS_REVIEW；30 篇 attempt 均 1。

## B. T1 核验（图例注释收口 + 阻断 `y_unit="n"`）

| 项目 | B25 | **B26** | 目标 | 结果 |
|---|---:|---:|---:|---|
| 冒号键值对误绑（`current density: 5 A/g`、`TEP-H2O electrolyte amount: 11.5g/Ah`、`10 min Average CE: 97.85%`） | 4 | **0** | 0 | PASS |
| 无等号统计摘要误绑（`Average 99.4%` 等） | 6 | **0** | 0 | PASS |
| 多词坐标轴标题误绑（`Cycle number (n)`） | 1 | **0** | 0 | PASS |
| 全批 `y_unit == "n"` 系列 | 7 | **0** | 0 | PASS |

- `B2-P12 / MAIN_FIG_P0011_001 / auto-frame-03`：B25 的 7 条 `y_unit="n"` 全部出自该 Panel，本轮已 **清零**。

## C. T2 核验（Panel 级竖条补读）

| 指标 | B25 | **B26** |
|---|---:|---:|
| 全批系列 `y_unit` 非空率（digitization.json） | 55/359 = 15.3% | **70/345 = 20.3%**（`%` 45、`mAh g-1` 12、`°` 6、`mAh g^1` 4、`mAh g{1` 3） |
| READY Panel 双轴校准连续曲线 `y_unit` 非空率 | 27/75 = 36.0% | **24/67 = 35.8%**（`%` 22、`mAh g{1` 2） |
| `PANEL_VERTICAL_AXIS_STRIP_BACKFILL` 触发 Panel | 0 | **5** |

- 补回 5 个 Panel：`B2-P13/SI_01_FIG_P0020_001/af03`（`%` 文本）、`B2-P13/SI_01_FIG_P0021_001/af02`（OCR 读作 `°`）、`B2-P19/MAIN_FIG_P0010_001/af07`（`%`×4）、`B2-P28/MAIN_FIG_P0011_001/af02`、`B2-P28/MAIN_FIG_P0011_001/af04`（`mAh g{1`×2）。其中 3 个补回文本因无双轴校准系列，未形成 `y_unit` 落盘。
- `B2-P13` 5 个 READY Panel：`y_unit` **补回 0 个**（仍全部为 null），补读落在非 READY 的 af03/af02。
- `B2-P10 / auto-02`：仍为 **READY_FOR_CAUSAL_REVIEW**（y [52.7535, 99.2532]，命名已收口为 `TEP-H2O`、`H2O`）→ 非 CE 逃逸未拦截。
- `B2-P19 / MAIN_FIG_P0008_001 / af06`：**未恢复 READY**（`NON_TARGET_PANEL_AXIS_MISMATCH` + `PANEL_MISSING_PRIMARY_TARGET_EVIDENCE`）。
- 观察项：`B2-P28/MAIN_FIG_P0011_001/af04` 为 READY，但 `y_unit = mAh g{1`（容量单位），Y 范围 [49.014, 72.077]；按 Y 区间规则未触发可疑标记，但单位属非 CE。

## D. T3 核验（同源 `_branch_XX` 拼接 + `cell_configuration` 防护）

| 指标 | B25 | **B26** |
|---|---:|---:|
| `merged_branch_ids` 拼接系列数 | 0 | **5**（5 个拼接簇，消耗 14 个碎片） |
| 全批 `_branch_XX` 碎片总数（拼接前 → 后） | 68 → 68 | **73 → 59** |
| `interpolated_point_count` | - | **0（零插值造点 PASS）** |
| 全批无名系列占比 | 228/326 = 69.9% | **226/317 = 71.3%** |
| 非占位命名系列总数 | 98 | **91** |
| `distinct_names ≥ 2` README Panel（排除 `series_NN`） | 8 | **6** |
| `CONFIRMED_DIFFERENCE` READY Panel | 8 | **6** |

- 拼接簇分布：`B2-P03/af02`（2）、`B2-P10/auto-02`（3 簇×2）、`B2-P15/auto-frame-02`（6），每簇 `point_count_before == point_count_after`、`interpolated_point_count == 0`。
- `cell_configuration`：`N/P` 误抽 **0**；真实构型零回归（`Zn//Cu` 45、`Zn||Cu` 11、`Zn‖Cu` 11、`Zn//Zn` 2，与 B25 一致）。但 `AS-IHF/Zn` 仍有 **8** 处，其中 `B2-P15/auto-frame-02` 仍有 **4**（B25 为 7），未彻底过滤。

## E. 纯净度硬红线

| 项目 | 要求 | 实测 | 结果 |
|---|---|---:|---|
| `marker:*` / `marker-overlap-*` / `track-*` / `unnamed*` | 0 | **0 / 0 / 0 / 0** | **PASS** |
| 悬空 `series_id`（contrast + unresolved） | 0 | **0 / 2,965** | **PASS** |
| 异常曲线 / 假 READY / 可疑 READY | 0 | **0 / 0 / 0** | **PASS** |
| 密钥/路径正则扫描 | 0 | 0（见交付扫描） | **PASS** |

## READY Panel 明细（15 个）

| 论文 | Figure | Panel | 双轴 XY | 命名 | distinct | 真实异名 | CONFIRMED_DIFFERENCE | entry_count | BOUND 来源 |
|---|---|---|---:|---:|---:|---|---|---|---|
| B2-P03 | SI_01_FIG_P0009_001 | auto-frame-03 | 8 | 1 | 1 | 1 | 否 | 2 | INPLOT_SWATCH:1 |
| B2-P03 | SI_01_FIG_P0016_003 | auto-02 | 4 | 1 | 1 | 1 | 否 | 1 | INPLOT_SWATCH:1 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-02 | 10 | 2 | 2 | 2 | 是 | 3 | INPLOT_SWATCH:2 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-05 | 2 | 0 | 0 | 0 | 否 | 0 | - |
| B2-P12 | MAIN_FIG_P0009_001 | auto-frame-03 | 9 | 4 | 4 | 2 | 是 | 4 | INPLOT_SWATCH:2 |
| B2-P13 | SI_01_FIG_P0014_001 | auto-single-frame | 3 | 1 | 1 | 0 | 否 | 0 | - |
| B2-P13 | SI_01_FIG_P0015_001 | auto-frame-06 | 2 | 1 | 1 | 1 | 否 | 3 | INPLOT_SWATCH:1 |
| B2-P13 | SI_01_FIG_P0020_001 | auto-frame-02 | 3 | 2 | 2 | 1 | 否 | 1 | INPLOT_SWATCH:1 |
| B2-P13 | SI_01_FIG_P0021_001 | auto-frame-03 | 4 | 1 | 1 | 0 | 否 | 1 | - |
| B2-P13 | SI_01_FIG_P0032_001 | auto-single-frame | 2 | 1 | 1 | 1 | 否 | 1 | INPLOT_SWATCH:1 |
| B2-P15 | SI_01_FIG_P0030_001 | auto-frame-01 | 6 | 5 | 5 | 4 | 是 | 6 | INPLOT_SWATCH:4 |
| B2-P15 | SI_01_FIG_P0030_001 | auto-frame-02 | 4 | 4 | 4 | 3 | 是 | 4 | INPLOT_SWATCH:3 |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-03 | 5 | 0 | 0 | 0 | 否 | 0 | - |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-04 | 3 | 3 | 3 | 2 | 是 | 2 | INPLOT_SWATCH:2 |
| B2-P28 | MAIN_FIG_P0011_001 | auto-frame-04 | 2 | 2 | 2 | 2 | 是 | 5 | OUT_OF_PLOT_SWATCH:1, CHROMATIC_TEXT_DIRECT:1 |

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B26_AUDIT_REPORT.md`
- `B26_SUMMARY.json`
- `B26_READY_SAMPLE_REDACTED.json`
- `EVIDENCE_SHA256.txt`（30 篇 Main + 10 篇 SI + 3 个报告文件）
