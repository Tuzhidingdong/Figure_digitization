# B29A - V7.3 6 篇核心论文 qwen2.5vl:3b vs 7b 对照盲测

- **锁定代码**：`main @ 980f7d2f23d72bd0028cb3a1a91dca7c64d77be4`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **本地模型**：`http://127.0.0.1:11434/v1`（E 盘 OllamaModels，GTX 1660 Ti）；**零外部 API、零 `opencode` CLI**
- **输入锁定**：6 篇（`B2-P03 / P10 / P13 / P16 / P19 / P28`）Main **6/6** + SI **3/3** SHA256 与 B22/B28 一致
- **存储**：全程 E 盘，C 盘零写入；两臂输出目录均完整保留

## 裁决：NO-GO；B29 全量推荐：**qwen2.5vl:3b**

T1-B 裸颜色词清零、T2-B 同名断枝去重、T1-A 图例召回与工况恢复均显著改善，零回归与纯净度全 PASS。但 **T2-A 双 Y 轴 `%` 串台硬红线在 3B 与 7B 双臂均未达标**（`B2-P10/auto-02` 的 H2O/TEP-H2O 容量曲线 y∈[56,76] 仍贴 `y_unit="%"` 且保持 READY），故不判 GO。
模型推荐 3B：VLM 单 Panel 耗时 **16.856 s vs 95.836 s（5.7× 提速）**、总耗时 **2,889.0 s vs 4,956.5 s（1.72×）**、0 FAILED/Timeout（7B 出现 1 次 TimeoutError）、`distinct≥2`/`CONFIRMED_DIFFERENCE` **6/6 vs 5/5**、单位 OCR 更干净（`mA h g⁻¹` vs 7B 的乱码 `mA h g⁻?`）；7B 仅在物理点数（19,761 vs 14,051）、真实命名（40 vs 38）与 `B2-P19/P0008/af06` 恢复 READY 上略优。

## 1. 双臂总览（对比 B28 同 6 篇）

| 指标 | B28 (3B) | **Arm A 3B** | **Arm B 7B** |
|---|---:|---:|---:|
| 总耗时 / 峰值 RSS | - | **2889.0 s / 1056.6 MiB** | **4956.5 s / 1129.0 MiB** |
| READY 论文 / Panel | 3 / 9 | **3 / 9** | **4 / 9** |
| 物理点数 | 14,237 | **14,051** | **19,761** |
| `object_name == null` 匿名率 | 78.8% | **77.2%（129/167）** | **77.0%（134/174）** |
| 非占位真实命名曲线 | 38 | **38** | **40** |
| VLM 绑定曲线 / `UNIQUE_RESIDUAL` | 10 / 0 | **10 / 1** | **11 / 2** |
| `distinct ≥ 2` / `CONFIRMED_DIFFERENCE` READY | 4 / 4 | **6 / 6** | **5 / 5** |
| VLM READ / SKIPPED / INVALID / FAILED | 13 / 29 / 0 / 0 | **15 / 26 / 0 / 0** | **15 / 26 / 0 / 1** |
| 单 Panel `elapsed_s` 均值 / 中位 / 最大 | 16.515 / 16.156 / 20.415 s | **16.856 / 16.350 / 19.969 s** | **95.836 / 73.487 / 360.068 s** |

## 2. T1-A 高价值靶点与工况覆盖

**VLM READ Panel 统计**：3B `legend_identity_bindings > 0` **7/15（46.7%）**、inline 非空 **13/15（86.7%）**；7B **8/15（53.3%）**、**12/15（80.0%）**（B28 为 4/13、1/13）。
**工况槽位 REPORTED（B28 → 3B / 7B）**：`current_density` 21 → **28 / 29**，`areal_capacity` 11 → **11 / 11**，`additive_concentration` 0 → **2 / 1**，`voltage_window` 4 → **4 / 4**，`temperature` 0 → **0 / 0**，`cycle_count` 42 → **39 / 39**。

### Arm A 3B 五靶点（Arm B 7B 并排）
| 论文 | Panel | 3B VLM | 3B 绑定 | 3B inline | 3B readiness |
|---|---|---|---:|---:|---|
| B2-P10 | auto-05 | READ | 1 | 1 | READY_FOR_CAUSAL_REVIE |
| B2-P13 | auto-single-frame | READ | 2 | 2 | READY_FOR_CAUSAL_REVIE |
| B2-P13 | auto-single-frame | READ | 0 | 4 | NOT_READY_UNCALIBRATED |
| B2-P13 | auto-single-frame | READ | 0 | 1 | READY_FOR_CAUSAL_REVIE |
| B2-P13 | auto-frame-06 | READ | 0 | 0 | READY_FOR_CAUSAL_REVIE |
| B2-P16 | auto-frame-02 | READ | 0 | 5 | NOT_READY_UNRESOLVED_C |
| B2-P19 | auto-frame-06 | READ | 2 | 2 | NOT_READY_UNCALIBRATED |
| B2-P19 | auto-frame-06 | READ | 0 | 2 | NOT_READY_PROFILE_PANE |

| 论文 | Panel | 7B VLM | 7B 绑定 | 7B inline | 7B readiness |
|---|---|---|---:|---:|---|
| B2-P10 | auto-05 | READ | 0 | 2 | READY_FOR_CAUSAL_REVIE |
| B2-P13 | auto-single-frame | READ | 1 | 5 | READY_FOR_CAUSAL_REVIE |
| B2-P13 | auto-single-frame | READ | 0 | 0 | NOT_READY_UNCALIBRATED |
| B2-P13 | auto-single-frame | READ | 2 | 2 | READY_FOR_CAUSAL_REVIE |
| B2-P13 | auto-frame-06 | READ | 0 | 9 | READY_FOR_CAUSAL_REVIE |
| B2-P16 | auto-frame-02 | READ | 0 | 0 | NOT_READY_UNRESOLVED_C |
| B2-P19 | auto-frame-06 | READ | 2 | 1 | NOT_READY_UNCALIBRATED |
| B2-P19 | auto-frame-06 | READ | 0 | 1 | READY_FOR_CAUSAL_REVIE |

## 3. T1-B 裸颜色词清零（PASS）
全 6 篇 `object_name` 纯颜色词：B28 `blue / green / purple / cyan` 共 4 条 → **3B 0、7B 0**（含 `B2-P16/MAIN_FIG_P0011_001/af02`）。

## 4. T1-C 残片 OCR 挽救（部分达成）
`B2-P19 / MAIN_FIG_P0008_001 / af06`：B28 `SKIPPED`、`NOT_READY_PROFILE_PANEL_GATE` → 3B **VLM READ**（轴标题 `Coulombic efficiency / %`、`Capacitance / mAh g⁻¹`，inline 2 条，仍 `NOT_READY_PROFILE_PANEL_GATE`）；7B **VLM READ**（轴 `Capacitance / mAh g⁻¹`、`Coulombic efficiency / %`，inline 1 条）并**恢复 `READY_FOR_CAUSAL_REVIEW`**。

## 5. T2-A 双 Y 轴 `%` 串台（硬红线 FAIL）
`B2-P10 / MAIN_FIG_P0010_001 / auto-02`：3B 与 7B 的 VLM 均读出 `left_y = Capacity (mAh/g)`、`right_y = CE (%)`，但 4 条活跃曲线（含 `H2O`、`TEP-H2O`，y 范围 [52.75, 99.25]、[56.07, 56.28]）全部 `y_axis_side = RIGHT`、`y_unit = "%"`；`dual_y_axis_side_resolution` 双臂均缺失，Panel 仍为 `READY_FOR_CAUSAL_REVIEW` → **未拦截、未解除错贴 `%`**。

## 6. T2-B 同名断枝去重（PASS）
`B2-P13 / SI_01_FIG_P0020_001 / af02`：活跃系列 B28 4 → **3B 3 / 7B 3**，`branch_merged = 1`，`quarantined_out_of_bounds_series = 0`，`(NH4)2SO4 additives` 不再重复断枝（7B 标签有 OCR 字符损坏），`interpolated_point_count = 0`。

## 7. 稳定性、零造点与零回归
- 双臂 0 失败 / 0 重试 / 0 `BrokenProcessPool` / 无 `sfd-panel-segmentation-*` 残留；7B 有 1 次 `TimeoutError`（`PANEL_READER_ABSTAINED`），3B 0 次。
- 零造点：所有 `branch_stitch` 拼接均 `point_count_before == point_count_after`、`interpolated_point_count = 0`；与 B28 的点数差来自确定性分支合并而非 VLM 造点。
- 零回归：`B2-P03/SI_01_FIG_P0009_001/af03` 双臂保持 READY；`B2-P28/MAIN_FIG_P0011_001/af04` 双臂保持退出 READY；纯时长 / `Average` / Prompt 复读 / `series_01` 误绑均 **0**；悬空 `series_id` **0**。

## 完好确认与交付
- 主工作区 `991601c9cdac82dc379fa574aa6158ce4f90b0b5`、`stash@{0}` `9b2bbb894c34c3727be98f39f91783b13b8959d0` 未改动。
- `test_outputs/b29a_main_v73_3b_vs_7b_6papers_20261231/`：`B29A_AUDIT_REPORT.md`、`B29A_SUMMARY.json`、`EVIDENCE_SHA256.txt`（6 Main + 3 SI + 2 报告文件）；密钥/路径扫描 0 命中。
