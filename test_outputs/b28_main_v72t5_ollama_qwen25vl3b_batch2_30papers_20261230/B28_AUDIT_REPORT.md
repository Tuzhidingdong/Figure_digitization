# B28 - V7.2-T5 本地 Ollama qwen2.5vl:3b Batch 2 全量 30 篇盲测

- **锁定代码**：`main @ 7feed0cb59e13d294728c05c178d8aadee008d3f`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **本地模型**：`qwen2.5vl:3b`（`http://127.0.0.1:11434/v1`，模型存储于 E 盘 OllamaModels 目录，GTX 1660 Ti）；**零外部 API、零 `opencode` CLI**
- **输入锁定**：Batch 2 全量 30 篇（Main **30/30** + SI **10/10**）SHA256 与 B22/B26 一致
- **存储**：全程 E 盘，C 盘零写入；输出目录保留供 `Consequence_data` 复测

## 裁决：CONDITIONAL GO

V7.2-T5 宽容解析达成关键目标：7 篇子集 `INVALID_RESPONSE` **8 → 0**（全 30 篇 0 个 INVALID_RESPONSE / 0 个 FAILED），`y_unit` 非空率跃升至全批 **25.6%**、READY 连续曲线 **76.3%**，纯时长误绑 / Prompt 复读 / Average 统计误绑 / series_01 占位全 0，纯净度与运行健康全 PASS。但相对 B26 仍有量级回落（READY Panel 15→13、点数 25,436→19,321）且匿名率 71.3%→78.7%，`B2-P03/auto-frame-02` 仍有 -2 点差。

## 1. 全局漏斗（30 篇：B22 → B25 → B26 → B28）

| 指标 | B22 | B25 | B26 | **B28** |
|---|---:|---:|---:|---:|
| CE 候选论文 | 12 | 12 | 12 | **12** |
| 双轴物理曲线论文 | 11 | 11 | 11 | **12** |
| READY 论文 / Panel | 8 / 16 | 7 / 15 | 7 / 15 | **6 / 13** |
| SI READY | 10 | 11 | 11 | **10** |
| 物理系列 / 点数 | 134 / 25,465 | 134 / 25,436 | 124 / 25,436 | **108 / 19,321** |
| 总耗时 | 7,146.9 s | 7,490.2 s | 7,908.9 s | **10,858.3 s** |
| 篇均 / 单篇最长 | 238.2 / 549.0 s | 249.7 / 592.0 s | 263.5 / 635.0 s | **361.9 / 858.0 s（B2-P27）** |
| 峰值 RSS | 1,119.9 MiB | 1,198.0 MiB | 1,168.6 MiB | **1,162.2 MiB** |
| 失败 / 重试 / 跳过 / `BrokenProcessPool` / 残留 | 0 | 0 | 0 | **0 / 0 / 0 / 0 / 无** |

12 COMPLETED + 18 NEEDS_REVIEW，30 篇 attempt 均 1。

## 2. 本地 GPU VLM 稳定性与宽容解析

| 指标 | 全 30 篇 | 7 篇子集（对比 B27d） |
|---|---:|---:|
| 唯一 Panel | 72 | 44 |
| READ / SKIPPED / INVALID_RESPONSE / FAILED / ABSENT | **19 / 49 / 0 / 0 / 4** | **15 / 25 / 0 / 0 / 4**（B27d INVALID_RESPONSE=8） |
| reason | `NO_CALIBRATED_PHYSICAL_SERIES` 36、`NO_ELIGIBLE_PANEL` 13 | 20 / 5 |
| error_type / error_detail | **无（0 条）** | **无（0 条）** |
| 实际尝试 Panel `elapsed_s` 均值 / 中位 / 最大 | **17.085 / 16.167 / 29.785 s** | 17.082 / 16.424 / 29.785 s |

零坐标红线：`interpolated_point_count = 0`，**0 造点**；`B2-P03/auto-frame-02` 仍有 2 条系列各 -1 点（点差 **-2**，对比 B26）。

## 3. P0-1 匿名率、UNIQUE_RESIDUAL 与纯时长过滤（30 篇）

| 指标 | B26 | **B28** |
|---|---:|---:|
| `object_name == null` 匿名率 | 71.3% | **78.7%（237/301）** |
| 非占位命名系列（并集 / 真实） | 91 / 65 | **64 / 64** |
| `VLM_PANEL_SEMANTIC_READER` 绑定曲线 | 0 | **11** |
| `UNIQUE_RESIDUAL` 绑定曲线 | 0 | **1** |
| `distinct_names ≥ 2` / `CONFIRMED_DIFFERENCE` READY Panel | 6 / 6 | **7 / 7** |
| 纯时长误绑 / Prompt 复读 / Average 误绑 / `series_01` | - | **0 / 0 / 0 / 0** |

## 4. P0-2 y_unit、非 CE 拦截与工况恢复（30 篇）

| 指标 | B26 | **B28** |
|---|---:|---:|
| 全 30 篇系列 `y_unit` 非空率 | 15.5%（49/317） | **25.6%（77/301）** |
| READY 连续曲线 `y_unit` 非空率 | 35.8%（24/67） | **76.3%（45/59）** |
| 伪单位（`1.0 mA cm⁻²` 等）入 `y_unit` | 0 | **0** |
| `REPORTED`：`current_density` / `areal_capacity` / `electrolyte_concentration` / `voltage_window` | 22 / 22 / 46 / 4 | **36 / 26 / 46 / 4** |
| `AS-IHF/Zn` 串槽 / `Zn/Cu` / `Zn//Zn` | 8 / 67 / 2 | **0 / 67 / 2** |

- `B2-P28/MAIN_FIG_P0011_001/af04`：**继续退出 READY**（本轮该 Panel 不再导出）；`B2-P03/SI_01_FIG_P0009_001/af03`：**保持 READY**（2 条 VLM 绑定，`%`×8）；`B2-P15/af01` 仍 `NO_REPORTED_CONDITIONS`，`af02` **READY**（1 条 VLM 绑定）；`B2-P10/auto-02` 补回 `%`×10 并保持 READY。

## 5. 7 篇子集对照（B26 → B27d → B28）

| 指标 | B26 (7篇) | B27d (7篇) | **B28 (7篇)** |
|---|---:|---:|---:|
| READY 论文 / Panel | 7 / 15 | 6 / 13 | **6 / 13** |
| 匿名率 | 71.6% | 80.3% | **81.2%** |
| 非占位命名曲线 | 36 | 38 | **36** |
| VLM 绑定曲线 / distinct≥2 / CONFIRMED | 0 / 6 / 6 | 6 / 7 / 7 | **7 / 7 / 7** |
| 全曲线 / READY 连续 `y_unit` | 38/204 / 24/67 | 54/193 / 31/59 | **66/191 / 45/59** |
| INVALID_RESPONSE | - | 8 | **0** |

## 6. 纯净度硬红线

`marker:*` / `track-*` / `unnamed*` **0**；悬空 `series_id` **0 / 2,805**；异常曲线 **0**；假 READY **0**；密钥/路径正则扫描 **0 命中** → 全部 PASS。

## 完好确认

- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物

- `B28_AUDIT_REPORT.md`
- `B28_SUMMARY.json`
- `EVIDENCE_SHA256.txt`（30 篇 Main + 10 篇 SI + 2 个报告文件）
