# B27D - V7.2-T4 本地 Ollama qwen2.5vl:3b 7 篇靶向复测

- **锁定代码**：`main @ 94340d535c9e6ec3b9c781a0901847524f620ac2`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **本地模型**：`qwen2.5vl:3b`（`http://127.0.0.1:11434/v1`，模型存储于 E 盘 OllamaModels 目录，GTX 1660 Ti 100% GPU）；**零外部 API、零 `opencode` CLI**
- **输入锁定**：`B2-P03 / P10 / P12 / P13 / P15 / P17 / P28`，Main **7/7** + SI **5/5** SHA256 与 B22/B26/B27c 一致
- **存储**：全程 E 盘，C 盘零写入；输出目录保留供 `Consequence_data` 复测

## 裁决：CONDITIONAL GO

V7.2-T4 四项定向修复**全部达标**，非 CE 硬门禁与真 CE/构型零回归全部通过，纯净度与运行健康全 PASS。残留 3 项需跟踪：VLM `INVALID_RESPONSE` 8/16（无 FAILED）、`B2-P03/auto-frame-02` 仍存在 2 条系列各 -1 点（共 -2，0 造点）、`B2-P15/af01` 未重回 READY（af02 已恢复）。

## 1. 本地 GPU VLM 稳定性与速度（B27c → B27d）

| 指标 | B27c | **B27d** |
|---|---:|---:|
| 7 篇总耗时 | 3,720.2 s | **3,700.7 s** |
| 峰值 RSS | 1,069.9 MiB | **1,016.7 MiB** |
| 尝试 Panel `elapsed_s` 均值 / 中位 / 最大 | 16.476 / 15.563 / 28.784 s | **16.986 / 16.399 / 29.502 s** |
| VLM FAILED | 0 | **0** |
| VLM INVALID_RESPONSE | 3 | **8** |

**46 个唯一 Panel 的 `panel_semantics` 状态分布**：READ **8**、SKIPPED **25**（`NO_CALIBRATED_PHYSICAL_SERIES` 20、`NO_ELIGIBLE_PANEL` 5）、INVALID_RESPONSE **8**（`PANEL_READER_INVALID_RESPONSE`，`ValueError`×8）、ABSENT **5**、FAILED **0**；实际尝试 16 个 Panel。
坐标对比 B26：**0 造点**、`interpolated_point_count = 0`；`B2-P03/auto-frame-02` 仍有 **2 条系列由 1 点变 0 点（点差 -2）**。

## 2. V7.2-T4 四项定向修复核验

| 定向项 | B26 / B27c | **B27d** | 结果 |
|---|---:|---:|---|
| Prompt 复读占位串（`verbatim legend text` / `exact printed text`） | 0 / 2 | **0** | PASS |
| VLM 统计摘要误绑（`Average 99%` / `Average 98.9%`） | 0 / 5（宽口径） | **0**（宽口径仅余 1 条合法工况串 `Zn(H₂PO₄)₂ additives`） | PASS |
| 伪单位 `1.0 mA cm⁻²` 落入 `y_unit` | 0 / 6 | **0**（仅余 B26 既有的 `°`×6） | PASS |
| 全批 `y_unit` 非空率 | 18.6% / 18.6% | **28.0%（54/193）** | PASS 跃升 |
| READY 连续曲线 `y_unit` 非空率 | 35.8% / 21.3% | **52.5%（31/59）** | PASS 跃升 |
| `B2-P03/SI_01_FIG_P0009_001/af03` READY | READY / READY | **READY**（2 条 VLM 绑定，`%`×8） | PASS |
| 真实 `Zn/Cu` 构型数 | 67 / 59 | **67** | PASS 恢复 |
| `Zn//Zn` 构型数 | 2 / 2 | **2** | PASS |

## 3. P0-1 图例绑定与工况恢复（B26 → B27c → B27d）

| 指标 | B26 | B27c | **B27d** |
|---|---:|---:|---:|
| `VLM_PANEL_SEMANTIC_READER` 绑定曲线 | 0 | 9 | **6** |
| `object_name == null` 匿名率 | 71.6% | 79.2% | **80.3%（155/193）** |
| 非占位命名曲线 | 36 | 38 | **38** |
| `distinct_names ≥ 2` / `CONFIRMED_DIFFERENCE` | 6 / 6 | 8 / 8 | **7 / 7** |
| READY 论文 / Panel | 7 / 15 | 5 / 11 | **6 / 13** |

- `B2-P15/af02`：**重回 READY**（VLM READ 读出图内工况，`reported` 0 → 8）；`af01` 仍 `NOT_READY_UNRESOLVED_CONDITIONS`（`NO_REPORTED_CONDITIONS`）。
- `B2-P03/af03`：READ，VLM 绑定 2 条（`BE`、`BE/10Cor` / `BE/1Cor`），保持 1-to-1 互斥。
- `B2-P12/af03`：READ，`%` 补回 9 条；`B2-P10/auto-02 & auto-05`：仍 READY，VLM `INVALID_RESPONSE`。
- `REPORTED` 覆盖（分母 193）：`current_density` 22→14→**34**，`areal_capacity` 22→14→**26**，`electrolyte_concentration` 37→37→**37**，`voltage_window` 0→0→**0**。

## 4. 非 CE 拦截与纯净度红线

- `B2-P28/MAIN_FIG_P0011_001/af04`：**显式触发 `NON_TARGET_PANEL_AXIS_MISMATCH` 并退出 READY**（`mAh g{1`×2）→ PASS。
- `series_01/02` 占位 **0**、`AS-IHF/Zn` **0**、`marker:*`/`track-*`/`unnamed*` **0**、悬空 `series_id` **0 / 1,771**、异常曲线 **0**、假 READY **0** → 全部 PASS。
- 0 失败 / 0 重试 / 0 `BrokenProcessPool` / 无 `sfd-panel-segmentation-*` 残留；密钥/路径正则扫描 **0 命中**。

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B27D_AUDIT_REPORT.md`
- `B27D_SUMMARY.json`
- `EVIDENCE_SHA256.txt`（7 篇 Main + 5 篇 SI + 2 个报告文件）
