# B27B - main V7.2-T2 Panel VLM 诊断与图例绑定验收（7 篇）

- **锁定代码**：`main @ d17bb4935f596326bbe872ab5f101832880690e9`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **视觉模型**：`opencode/hy4-flash-free`（本地 opencode CLI，与执行 agent 相同，`cost=0`，零外部收费 API）
- **运行参数**：与 B27A 完全一致（`--ocr --layout-backend yolo --layout-dpi 200 --workers 1 --min-free-memory-mb 256 --semantic-provider opencode-cli --semantic-model opencode/hy4-flash-free --semantic-timeout-s 90 --semantic-max-panel-calls 15 --semantic-figure-fallback-policy zero-match-only`）
- **样本锁定**：`B2-P03 / P10 / P12 / P13 / P15 / P17 / P28`，Main **7/7** + SI **5/5** SHA256 与 B22/B26/B27A 一致
- **存储**：全程 E 盘，C 盘零写入；输出目录保留供 `Consequence_data` 复测

## 裁决：NO-GO

P0-1 实现破局：VLM 图例绑定 **0 → 4**，`distinct_names ≥ 2` 与 `CONFIRMED_DIFFERENCE` 均 **4 → 7**（优于 B26 的 6/6），非占位命名曲线 33 → 37。但 P0-2 强制硬门禁 **未通过**：`B2-P28/MAIN_FIG_P0011_001/af04`（`mAh g{1`）仍为 READY，未触发 `NON_TARGET_PANEL_AXIS_MISMATCH`；且 VLM 调用 18 个 Panel 中 13 个 FAILED（6 次 TimeoutError、7 次 ProviderAbstained），READY 连续曲线 `y_unit` 非空率 31.6% 低于 B26/B27A。零坐标红线、T2 规则与纯净度全部 PASS。

## 1. Panel VLM 诊断落盘与调用效率

| 指标 | B27A | **B27b** |
|---|---:|---:|
| `semantic_usage` 总调用次数 | 53 | **16**（P03 4、P12 6、P13 6） |
| 7 篇总耗时 | 4,193.9 s | **4,295.2 s**（未显著提速） |
| 峰值 RSS | 1,139.7 MiB | **1,168.3 MiB** |

**47 个唯一 Panel 的 `panel_semantics` 状态分布**：
| 状态 | 数量 | reason / error_type |
|---|---:|---|
| READ | **5** | - |
| FAILED | **13** | `PANEL_READER_ABSTAINED`×13；`TimeoutError`×6、`ProviderAbstained`×7 |
| SKIPPED | **25** | `NO_CALIBRATED_PHYSICAL_SERIES`×20、`NO_ELIGIBLE_PANEL`×5 |
| ABSENT | **4** | 无 `panel_semantics` 诊断 |
| INVALID_RESPONSE | **0** | - |

- 单次 `elapsed_s`（18 个实际尝试 Panel）：均值 **45.829 s**、中位数 **44.674 s**（min 1.486、max 90.272）；含跳过 Panel（43 个样本）：均值 19.184 s、中位数 0.0 s。
- 坐标点列逐条对比 B26（204 条系列）：**0 差异、0 造点**；`interpolated_point_count = 0`。

## 2. P0-1 图例绑定与匿名率（B26 → B27A → B27b）

| 指标 | B26 | B27A | **B27b** |
|---|---:|---:|---:|
| `VLM_PANEL_SEMANTIC_READER` 绑定曲线 | 0 | 0 | **4** |
| `object_name == null` 匿名率 | 71.6% | 83.8% | **81.9%（167/204）** |
| 非占位命名曲线 | 36 | 33 | **37** |
| `distinct_names ≥ 2` READY Panel | 6 | 4 | **7** |
| `CONFIRMED_DIFFERENCE` READY Panel | 6 | 4 | **7** |
| READY 论文 / Panel | 7 / 15 | 6 / 13 | **6 / 13** |

### 逐 Panel 绑定结果
- `B2-P03/af03`：READ，VLM 绑定 1 条 `BE/1Cor`（与已有 `BE/10Cor` 共存，1-to-1 互斥保持）。
- `B2-P13/auto-single-frame`：READ，VLM 绑定 2 条 `25 mM`、`50 mM`（`reported` 4→10）；另一 READY 单帧绑定 0 但 `y_unit` 补回 `%`×2；`af06` READ 绑定 1 条 `5 min`（`reported` 2→4）。
- `B2-P10/auto-02`、`B2-P10/auto-05`、`B2-P12/af03`、`B2-P15/af01 & af02`、`B2-P17/af03 & af04`、`B2-P28/af04`：**全部 VLM FAILED（TimeoutError / ProviderAbstained）**，绑定 0；`B2-P15` 两 Panel 未靠图内工况重回 READY（`NO_REPORTED_CONDITIONS`）。

## 3. P0-2 y_unit 补回与非 CE 硬门禁

| 指标 | B26 | B27A | **B27b** |
|---|---:|---:|---:|
| 7 篇全部曲线 `y_unit` 非空 | 18.6%（38/204） | 24.0%（49/204） | **21.1%（43/204）** |
| READY 连续曲线 `y_unit` 非空 | 35.8%（24/67） | 43.9%（25/57） | **31.6%（18/57）** |

- **硬门禁失败**：`B2-P28/MAIN_FIG_P0011_001/af04`（`mAh g{1`×2）仍为 `READY_FOR_CAUSAL_REVIEW`（VLM FAILED），**未触发 `NON_TARGET_PANEL_AXIS_MISMATCH`**。
- `B2-P10/auto-02` 与 `B2-P12/af03` 状态均为 READY 不变，`y_unit` 全部为 null（B27A 曾补回 `%`×9 于 P12/af03，本轮回退）。

## 4. T2 规则保持与图内工况（全部达标）

`series_01/02` 占位名 **0**；倍率/轴词误绑 **0**；`AS-IHF/Zn` 串槽 **0**；`Zn/Cu` **67**、`Zn//Zn` **2** 零回归。
`REPORTED` 覆盖（204 条系列）：`current_density` B26 22 / B27A 32 / **B27b 31**，`areal_capacity` 22 / 22 / **22**，`electrolyte_concentration` 37 / 37 / **37**，`voltage_window` 0 / 0 / **0**。

## 5. 纯净度与运行健康

| 项目 | 要求 | 实测 | 结果 |
|---|---|---:|---|
| `marker:*` / `track-*` / `unnamed*` | 0 | **0** | PASS |
| 悬空 `series_id` | 0 | **0 / 1,878** | PASS |
| 异常曲线 / 假 READY | 0 | **0 / 0** | PASS |
| 失败 / 重试 / 跳过 / `BrokenProcessPool` / 临时残留 | 0 | **0 / 0 / 0 / 0 / 无** | PASS |
| 密钥/路径正则扫描 | 0 | 0 | PASS |

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B27B_AUDIT_REPORT.md`
- `B27B_SUMMARY.json`
- `EVIDENCE_SHA256.txt`（7 篇 Main + 5 篇 SI + 2 个报告文件）
