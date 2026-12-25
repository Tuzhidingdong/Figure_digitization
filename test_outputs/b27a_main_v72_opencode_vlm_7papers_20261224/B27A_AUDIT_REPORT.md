# B27A - main V7.2 Panel 级 opencode-cli 视觉读取验收（7 篇 READY 论文）

- **锁定代码**：`main @ 7b7d8f277c106f008a97e5623c0ae96a2c7c6d5c`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **视觉模型**：`opencode/hy4-flash-free`（本地已安装的 `opencode` CLI v2.2.5，与执行 agent 相同模型 ID；免费档，成本记录 0，无外部收费 API）
- **参数**：`--ocr --layout-backend yolo --layout-dpi 200 --workers 1 --min-free-memory-mb 256 --semantic-provider opencode-cli --semantic-model opencode/hy4-flash-free --semantic-timeout-s 90 --semantic-max-panel-calls 15 --semantic-figure-fallback-policy zero-match-only`
- **样本**：`B2-P03 / P10 / P12 / P13 / P15 / P17 / P28`，Main **7/7** + SI **5/5** SHA256 与 B22/B26 `EVIDENCE_SHA256.txt` 一致
- **存储**：全程 E 盘，C 盘零写入；输出目录保留供下游 `Consequence_data` 复测

## 裁决：NO-GO

核心 P0-1 目标未达成且出现回归：7 篇匿名率由 71.6% **升至 83.8%**，VLM 图例绑定 **0 条**，READY Panel 由 15 降至 **13**（B2-P15/af01、af02 因条件清零退出 READY），`distinct_names ≥ 2` 与 `CONFIRMED_DIFFERENCE` 均由 6 降至 **4**。T2 规则收口全部达标，P0-2 仅局部补回 `y_unit`，非 CE 逃逸未拦截。零坐标红线与纯净度全部 PASS。

## 1. Panel 级 VLM 调用统计与零坐标红线

| 项目 | 实测 |
|---|---|
| 语义 CLI 总调用（`semantic_usage.totals.calls` 按篇最大值之和） | **53**（P03 8、P10 5、P12 8、P13 12、P15 4、P17 12、P28 4；cost=0） |
| `panel_semantics.status=READ` 成功 Panel / 系列 | **2 个 Panel / 11 条系列**（B2-P10/auto-05、B2-P12/af03） |
| VLM 图例绑定成功曲线 | **0** |
| 超时/失败回退次数、单次平均耗时 | 产物未落盘 `panel_semantic_read` 诊断与调用耗时，**无法精确核算**（透明回报） |
| 坐标点数与点列一致性（7 篇 204 条系列逐条对比 B26） | **0 差异、0 造点**；`interpolated_point_count = 0` |

## 2. P0-1 图例匿名率与 CONFIRMED_DIFFERENCE（对比 B26 同 7 篇）

| 指标 | B26 | **B27A** |
|---|---:|---:|
| 全批 `object_name == null` 曲线 | 146/204 = 71.6% | **171/204 = 83.8%** |
| 非占位命名曲线 | 36 | **33** |
| `VLM_PANEL_SEMANTIC_READER` 绑定曲线 | 0 | **0** |
| `distinct_names ≥ 2` READY Panel | 6 | **4** |
| `CONFIRMED_DIFFERENCE` READY Panel | 6 | **4** |
| READY 论文 / Panel | 7 / 15 | **6 / 13** |

### 点名 Panel
| Panel | B26 → B27A |
|---|---|
| B2-P03/af03 | 均 READY，标签 `BE/10Cor`（1-to-1 互斥保持） |
| B2-P10/auto-05 | 均 READY，仍 0 命名；VLM 仅补回 `y_unit=%`×2 |
| B2-P12/af03 | 均 READY，标签 `BE`、`BE+BT`；VLM 补回 `%`×9 |
| B2-P13 5 个 READY Panel | 均仍 READY，命名无改善（3 个 0 命名） |
| B2-P15/af01 & af02 | **退出 READY**（`NO_REPORTED_CONDITIONS`，`reported` 7→0、4→0） |
| B2-P17/af03 & af04 | 均仍 READY；af03 仍 0 命名，af04 仍 `Mn4N-CNT-3 M Charge/Discharge` |

- 同色 `_branch_XX` 继承：5 条拼接系列中 **2 条**继承父名（`TEP-H2O`、`IHF/Zn`），3 条仍无名。

## 3. P0-2 y_unit 补回与非 CE 拦截

| 指标 | B26 | **B27A** |
|---|---:|---:|
| 7 篇全部曲线 `y_unit` 非空 | 38/204 = 18.6% | **49/204 = 24.0%** |
| READY Panel 双轴校准连续曲线 `y_unit` | 24/67 = 35.8% | **25/57 = 43.9%** |

- `B2-P13` 5 个 READY Panel：`y_unit` 补回 **0**；`B2-P10/auto-05` 补回 `%`×2；`B2-P17/af03 & af04` 补回 **0**。
- `B2-P28/MAIN_FIG_P0011_001/af04`（`mAh g{1`）：**未拦截**，仍 READY；`°` 子图未见新增 READY。
- `B2-P10/auto-02`（Y [52.754, 99.253]）：**仍 READY**，左/右轴 `y_unit` 均为 null；`B2-P12/af03`（Y [0.901, 92.856]）：**仍 READY**，VLM 给出 `left_y_unit = %`，9/11 条曲线带 `%`，2 条未校准曲线为 null。

## 4. T2 规则收口与图内工况补回（全部达标）

| 项目 | B26 | **B27A** | 目标 |
|---|---:|---:|---|
| `data_object.object_name` 中 `series_01` / `series_02` | 22 | **0** | 0 PASS |
| `0.5 A g{1` / `0.5Ag` / `1Ag1` / `Capacitance (mAh g-1)` 误绑 | 3 | **0** | 0 PASS |
| `B2-P15/af02` `AS-IHF/Zn` 串入 `cell_configuration` | 8（全批） | **0** | 0 PASS |
| 真实 `Zn/Cu` / `Zn//Zn` 构型 | 67 / 2 | **67 / 2** | 零回归 PASS |

- `REPORTED` 覆盖率（204 条系列）：`current_density` 22 → **32**，`areal_capacity` 22 → 22，`electrolyte_concentration` 37 → 37，`voltage_window` 0 → 0。

## 5. 纯净度与运行健康

| 项目 | 要求 | 实测 | 结果 |
|---|---|---:|---|
| `marker:*` / `track-*` / `unnamed*` | 0 | **0** | PASS |
| 悬空 `series_id`（contrast + unresolved） | 0 | **0 / 1,871** | PASS |
| 异常曲线 / 假 READY / 可疑 READY | 0 | **0 / 0 / 0** | PASS |
| 失败 / 永久失败 / 重试 / 跳过 / `BrokenProcessPool` / 临时残留 | 0 | **0 / 0 / 0 / 0 / 0 / 无** | PASS |
| 耗时 / 峰值 RSS | - | **4,193.9 s / 1,139.0 MiB** | - |
| 密钥/路径正则扫描 | 0 | 0 | PASS |

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B27A_AUDIT_REPORT.md`
- `B27A_SUMMARY.json`
- `EVIDENCE_SHA256.txt`（7 篇 Main + 5 篇 SI + 2 个报告文件）
