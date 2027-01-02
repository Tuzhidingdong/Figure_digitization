# B30C - V8.0-P3-fix Batch 2 全量 30 篇两阶段盲测

- **锁定代码**：`main @ b16c243bb1785c7a3dbe5ebfa2056cc3bdb47d52`（PR #160，detached worktree 40 位校验一致；`pytest tests/test_legend_mask.py -q` **16 passed**）
- **本地模型**：`qwen2.5vl:3b` @ `http://127.0.0.1:11434/v1`（E 盘 OllamaModels，GTX 1660 Ti）；零外部付费 API / `opencode` CLI
- **输入锁定**：Batch 2 全量 30 篇 Main **30/30** + SI **10/10** 与 B22/B28/B29c/B30/B30b 一致；全程 E 盘，C 盘零写入
- **Stage 1 全 4 门禁 PASS**：(a) 6 条 `CALIBRATION_AXIS_SIDE_MISMATCH` 隔离、活跃双轴标定 0；(b) `10 min` 与 `5 min` 均恢复 `INPLOT_SWATCH` 绑定（2/2）；(c) 4 槽中 3 槽破零（`cycle_count` 29/39 全 `AXIS_RANGE_DERIVED`、`voltage_window` 21/39、`additive_concentration` 2/39），context index entries 1,341 / 1,004 / 1,323；(d) 0 失败/重试/`BrokenProcessPool` → 自动启动 Stage 2

## 裁决：**GO**

B29c 的 4 大工况槽位破零、时间梯度图例恢复、错轴点列隔离与 READY 召回全面达成，纯净度与零插值硬红线全 PASS。保留资源观察：总耗时 14,315.5 s（篇均 477.1 s，最长 B2-P17 1,977 s）与峰值 RSS 7,215.6 MiB 显著高于前轮，但未发生任何失败或重试。

## 1. VLM 稳定性与全局漏斗（B29c → B30c）
| 指标 | B29c | **B30c** |
|---|---:|---:|
| CE 候选论文 / 双轴物理曲线论文 | 12 / 12 | **12 / 12** |
| READY 论文 / Panel / SI READY | 6 / 11 / 9 | **8 / 16 / 12** |
| 物理系列 / 点数 | 103 / 21669 | **79 / 10367** |
| VLM READ / SKIPPED / INVALID / FAILED / ABSENT | 26 / 44 / 0 / 0 / 1 | **28 / 34 / 0 / 0 / 4** |
| `elapsed_s` 均值 / 中位 / 最大 | 18.792 / 16.710 / 48.429 s | **20.968 / 19.449 / 33.65 s** |
| 总耗时 / 篇均 / 单篇最长 | 11,159.6 s | **14,315.5 s / 477.1 s / 1,977.0 s（B2-P17）** |
| 峰值 RSS / 健康 | 1,120.0 MiB | **7,215.6 MiB；0 失败/永久失败/重试/跳过/BrokenProcessPool/残留** |

## 2. 匿名率、READY y_unit 与标定折损（B29c → B30c）
| 指标 | B29c | **B30c** |
|---|---:|---:|
| READY 连续曲线 `y_unit` 非空 | 38/47（80.9%） | **51/59（86.4%）** |
| 活跃匿名率（无 `legend_label` / 总活跃） | 73.9%（218/295） | **65.0%（154/237）** |
| 标定折损率（未双轴标定 / 总活跃） | 66.8%（197/295） | **68.8%（163/237）** |
| VLM 绑定 / `distinct ≥ 2` READY Panel | 23 / 9 | **21 / 9** |

（注：派单所引 B29c「活跃匿名率 65.4%、标定折损 68.1%、4 工况 0/11」为另一统计口径；本表两轮统一采用同一口径以便严格对比。）

## 3. 错轴隔离与逐项状态
全批 `quarantined_out_of_bounds_series` 总数 **85**（B29c 45），按 reason：`CALIBRATION_AXIS_SIDE_MISMATCH` **25**、`NON_TARGET_Y_AXIS_SERIES` **31**、`UNSPECIFIED` **29**。

| 面板 | readiness | 活跃 / 双轴XY | 隔离数 | 隔离原因 | 图例名 |
|---|---|---:|---:|---|---|
| B2-P03/auto-frame-02 | NOT_READY_UNRESOLVED_CONDITIONS | 1 / 0 | 7 | {"CALIBRATION_AXIS_SIDE_MISMATCH": 6, "None": 1} | [] |
| B2-P03/auto-frame-03 | READY_FOR_CAUSAL_REVIEW | 6 / 6 | 0 | {} | ['BE/10Cor', 'BE/1Cor', 'BE/5Cor'] |
| B2-P12/auto-frame-03 | READY_FOR_CAUSAL_REVIEW | 11 / 9 | 0 | {} | ['BE', 'BE+BT'] |
| B2-P10/auto-02 | NOT_READY_PROFILE_PANEL_GATE | 0 / 0 | 4 | {"CALIBRATION_AXIS_SIDE_MISMATCH": 4} | [] |

## 4. 4 大工况槽位（活跃已标定 XY 曲线，B29c 98 条 → B30c 74 条）
| 槽位 | B29c REPORTED | **B30c REPORTED（占比）** | 来源拆分 |
|---|---:|---:|---|
| cycle_count | 9/98 | 45/74（60.8%） | RULE=1, AXIS_RANGE_DERIVED=44 |
| additive_concentration | 10/98 | 7/74（9.5%） | RULE=7, AXIS_RANGE_DERIVED=0 |
| temperature | 0/98 | 5/74（6.8%） | RULE=5, AXIS_RANGE_DERIVED=0 |
| voltage_window | 1/98 | 22/74（29.7%） | RULE=22, AXIS_RANGE_DERIVED=0 |

4 槽全部由 B29c 的 9/10/0/1 提升至 **45 / 7 / 5 / 22**，其中 `cycle_count` 以 `AXIS_RANGE_DERIVED`（44 条）为主。

## 5. 纯净度与零插值
`marker:*` / `track-*` / `unnamed*` / `series_01` / 裸颜色词 / `Average` 统计误绑 / Prompt 复读误绑全 **0**；悬空 `series_id` **0 / 2,049**；`interpolated_point_count = 0`（0 造点）；异常曲线 **0**、假 READY **0**；纯时长图例标签 **3 条**（`5 min` / `10 min` 等时间梯度真图例，门禁 (b) 要求恢复，非误绑）；密钥与本机绝对路径扫描 **0 命中**。

## 完好确认与交付
- 主工作区 `991601c9cdac82dc379fa574aa6158ce4f90b0b5`、`stash@{0}` `9b2bbb894c34c3727be98f39f91783b13b8959d0` 完好未改动。
- 完整输出目录永久保留于派单指定的 E 盘路径（`b30c_v80p3fix_ollama_qwen25vl3b_30papers`），供下游 `Consequence_data` 直接读取
- `test_outputs/b30c_main_v80p3fix_ollama_qwen25vl3b_batch2_30papers_20270102/`：`B30C_AUDIT_REPORT.md`、`B30C_SUMMARY.json`、`B30C_READY_SAMPLE_REDACTED.json`、`EVIDENCE_SHA256.txt`（30 Main + 10 SI + 3 报告文件）。
