# B27C - V7.2-T3 本地 Ollama qwen2.5vl:3b 7 篇靶向复测

- **锁定代码**：`main @ 98fbe5d91103c515886364dad0d50f3ab98adbc7`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **本地模型**：`qwen2.5vl:3b`（`http://127.0.0.1:11434/v1`，模型存储于 E 盘 OllamaModels 目录，GTX 1660 Ti 100% GPU）；**零外部 API、零 `opencode` CLI**
- **输入锁定**：`B2-P03 / P10 / P12 / P13 / P15 / P17 / P28`，Main **7/7** + SI **5/5** SHA256 与 B22/B26/B27b 一致
- **存储**：全程 E 盘，C 盘零写入；输出目录保留供 `Consequence_data` 复测

## 裁决：NO-GO

本地 GPU VLM 稳定性与速度显著改善（FAILED 13 → **0**，尝试均值 45.829 s → **16.476 s**，总耗时 4,295.2 s → **3,720.2 s**），P0-1 绑定 4 → **9**、`distinct≥2`/`CONFIRMED_DIFFERENCE` 7/7 → **8/8**。但出现多项回归：坐标点列有 **2 条系列各少 1 点**（共 -2，零造点），`Zn/Cu` 真实构型 67 → **59**，VLM 引入 5 条注释/轴词误绑与 `1.0 mA cm⁻²` / `°` 非 CE `y_unit`，READY Panel 13 → **11**，`y_unit` 非空率下降。硬门禁 `B2-P28/af04` 已不再 READY（Panel 不再导出），但未以 `NON_TARGET_PANEL_AXIS_MISMATCH` 原因码显式拦截。

## 1. 本地 GPU VLM 稳定性与速度（B27b → B27c）

| 指标 | B27b | **B27c** |
|---|---:|---:|
| `semantic_usage` 调用 | 16 | **0（openai-compatible 未落盘该字段）** |
| 7 篇耗时 | 4,295.2 s | **3,720.2 s** |
| 峰值 RSS | 1,168.6 MiB | **1,070.0 MiB** |
| VLM FAILED | 13/18 | **0/14** |

**43 个唯一 Panel 的 `panel_semantics` 状态分布**：READ **11**、SKIPPED **25**（`NO_CALIBRATED_PHYSICAL_SERIES` 20、`NO_ELIGIBLE_PANEL` 5）、INVALID_RESPONSE **3**（`PANEL_READER_INVALID_RESPONSE`，`ValueError`×3）、ABSENT **4**、FAILED **0**。
实际尝试 Panel（14 个）`elapsed_s`：均值 **16.476 s**、中位数 **15.563 s**、最大 **28.784 s**（全 43 Panel 均值 5.914 s）。
坐标对比 B26：**0 造点**、`interpolated_point_count = 0`；但 `B2-P03/auto-frame-02` 有 **2 条系列由 1 点变为 0 点**（点差 **-2**），不满足「0 差异」。

## 2. P0-1 图例绑定与匿名率（B26 → B27b → B27c）

| 指标 | B26 | B27b | **B27c** |
|---|---:|---:|---:|
| `VLM_PANEL_SEMANTIC_READER` 绑定曲线 | 0 | 4 | **9** |
| `object_name == null` 匿名率 | 71.6% | 81.9% | **79.2%（145/183）** |
| 非占位命名曲线 | 36 | 37 | **38** |
| `distinct_names ≥ 2` / `CONFIRMED_DIFFERENCE` READY Panel | 6 / 6 | 7 / 7 | **8 / 8** |
| READY 论文 / Panel | 7 / 15 | 6 / 13 | **5 / 11** |

### 点名 Panel
- `B2-P03/af03`：仍 READY，但本轮 VLM SKIPPED、绑定 0（`BE/10Cor` 确定性命名保留）。
- `B2-P10/auto-02`：仍 READY，VLM `INVALID_RESPONSE`，绑定 0、`y_unit` 全空；`auto-05`：READ，绑定 **2 条**（`70SL+0.5m KI, 10C`、`AC (6.77 mg cm^-2)`），仍为工况注释型。
- `B2-P12/af03`：仍 READY，VLM READ 但绑定 0、`y_unit` 全空。
- `B2-P13` 5 个 READY：其中 3 个 READ 共绑定 **6 条**（含 `Average 99%`、`Average 98.9%`、`verbatim legend text` 等误绑）；`y_unit` 出现 `1.0 mA cm⁻²`×10 与 `°`×6 等非 CE 值。
- `B2-P15/af01 & af02`：VLM READ 但 **未靠图内工况重回 READY**，仍 `NO_REPORTED_CONDITIONS`。
- `B2-P17/af03 & af04`：均仍 READY，VLM READ 但绑定 0、`y_unit` 空。

## 3. P0-2 y_unit 与 B2-P28/af04 硬门禁

| 指标 | B26 | B27b | **B27c** |
|---|---:|---:|---:|
| 全批曲线 `y_unit` 非空 | 18.6%（38/204） | 21.1%（43/204） | **18.6%（34/183）** |
| READY 连续曲线 `y_unit` 非空 | 35.8%（24/67） | 31.6%（18/57） | **21.3%（10/47）** |

- `y_unit` 取值分布：`%` 21、`1.0 mA cm⁻²` 6、`°` 6、`mAh g^1` 1 → 明显存在非 CE 单位误填。
- **硬门禁**：`B2-P28/MAIN_FIG_P0011_001/af04` 已退出 READY（该 Panel 本轮不再导出），但**未见针对 af04 的 `NON_TARGET_PANEL_AXIS_MISMATCH` 原因码**。
- `B2-P10/auto-02` 与 `B2-P12/af03` 左右轴 `y_unit` 均未补回，状态仍 READY。

## 4. T2 规则与工况覆盖

`series_01/02` 占位 **0**；窄口径倍率/轴词误绑 **0**，但宽口径检查发现 **5 条注释/轴词误绑**（`Average 99%`、`Average 98.9%`、`verbatim legend text`×2、`Zn(H₂PO₄)₂ additives`）；`AS-IHF/Zn` **0**；**真实 Zn/Cu 构型 67 → 59（8 条 B2-P03 `Zn||Cu` 丢失，回归）**；`Zn//Zn` **2** 保持。
`REPORTED` 覆盖（分母因系列过滤由 204 降至 183）：`current_density` 22→31→**14**，`areal_capacity` 22→22→**14**，`electrolyte_concentration` 37→37→**37**，`voltage_window` 0→0→**0**。

## 5. 纯净度与运行健康

| 项目 | 要求 | 实测 | 结果 |
|---|---|---:|---|
| `marker:*` / `track-*` / `unnamed*` | 0 | **0** | PASS |
| 悬空 `series_id` | 0 | **0 / 1,706** | PASS |
| 异常曲线 / 假 READY | 0 | **0 / 0** | PASS |
| 失败 / 重试 / `BrokenProcessPool` / 临时残留 | 0 | **0 / 0 / 0 / 无** | PASS |
| 密钥/路径正则扫描 | 0 | 0 | PASS |

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B27C_AUDIT_REPORT.md`
- `B27C_SUMMARY.json`
- `EVIDENCE_SHA256.txt`（7 篇 Main + 5 篇 SI + 2 个报告文件）
