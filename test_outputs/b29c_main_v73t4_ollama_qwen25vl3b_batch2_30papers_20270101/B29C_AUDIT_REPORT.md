# B29C - V7.3-T4 Batch 2 全量 30 篇盲测（本地 Ollama qwen2.5vl:3b）

- **锁定代码**：`main @ 8e73edb3f4abacbc728988eff03767b0983c73d1`（独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **本地模型**：`qwen2.5vl:3b` @ `http://127.0.0.1:11434/v1`（E 盘 OllamaModels，GTX 1660 Ti）；**零外部 API、零 `opencode` CLI**
- **输入锁定**：Main **30/30** + SI **10/10** SHA256 与 B22/B28 一致；全程 E 盘，C 盘零写入
- **Stage 1（B2-P10）**：(a)(b)(c) 全 PASS → 自动启动 Stage 2 全 30 篇；输出目录永久保留

## 裁决：CONDITIONAL GO

Stage 1 硬门禁全 PASS；T1-B 裸颜色词清零、T1-C P19/af06 进入 VLM、T2-A 双 Y 串台整 Panel 拦截与 T2-B 同名断枝去重均达标；VLM 召回与匿名率较 B28 全面跃升，纯净度与运行健康全 PASS。保留两项观察：`Zn/Cu` 构型 67 → **66**（少 1 条 `Zn//Cu` 系列），以及 `B2-P12/MAIN_FIG_P0011_001/af04`（非 READY）出现 `y_unit="A"`×10。

## Stage 1 快检（B2-P10 / MAIN_FIG_P0010_001 / auto-02）
| 门禁 | 实测 | 结果 |
|---|---|---|
| (a) VLM 双 Y 读出 | `READ`，`left=Capacity(mAh/g)`、`right=CE(%)` | PASS |
| (b) 单侧阻断 | `UNRESOLVED_NO_CURVE_SIDE_EVIDENCE`×4、`distinct_dual_y_units_single_side_blocked=True` | PASS |
| (c) 容量解绑 + 退出 READY | H2O/TEP-H2O `side=UNASSIGNED`、`y_unit=None`；auto-02 `NOT_READY_PROFILE_PANEL_GATE`，`blocking=[DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED]` | PASS |

## 1. 全局漏斗与运行健康（B26 → B28 → B29c）
| 指标 | B26 | B28 | **B29c** |
|---|---:|---:|---:|
| CE 候选论文 / 双轴物理曲线论文 | 12 / 11 | 12 / 12 | **12 / 12** |
| READY 论文 / Panel | 7 / 15 | 6 / 13 | **6 / 11** |
| SI READY | 11 | 10 | **9** |
| 物理系列 / 点数 | 124 / 25,436 | 108 / 19,321 | **103 / 21,669** |
| 总耗时 / 篇均 / 单篇最长 | 7,908.9 s | 11,159.6 s | **11,159.6 s / 371.9 s / 800.0 s（B2-P27）** |
| 峰值 RSS / 健康 | 1,168.6 MiB | 1,162.3 MiB | **1,120.1 MiB；0 失败/重试/跳过/BrokenProcessPool/残留** |

12 COMPLETED + 18 NEEDS_REVIEW，30 篇 attempt 均 1。

## 2. VLM 稳定性与 V7.3 召回跃升（B28 → B29c）
| 指标 | B28 | **B29c** |
|---|---:|---:|
| 唯一 Panel / READ / SKIPPED / INVALID_RESPONSE / FAILED / ABSENT | 72 / 19 / 49 / 0 / 0 / 4 | **72 / 26 / 44 / 0 / 0 / 2** |
| `elapsed_s` 均值 / 中位 / 最大 | 17.085 / 16.167 / 29.785 s | **18.792 / 16.71 / 48.429 s** |
| READ Panel `bindings>0` / inline 非空 | 5/19 / 1/19 | **13/26 / 23/26** |
| `object_name == null` 匿名率 | 78.7% | **73.9%（218/295）** |
| 真实非占位命名曲线 | 64 | **77** |
| VLM 绑定 / `UNIQUE_RESIDUAL` | 11 / 1 | **23 / 2** |
| `distinct ≥ 2` / `CONFIRMED_DIFFERENCE` READY Panel | 7 / 7 | **9 / 9** |

**7 个工况槽位 REPORTED（B28 → B29c）**：`current_density` 72→**104**，`areal_capacity` 52→**70**，`additive_concentration` 32→**40**，`electrolyte_concentration` 92→**84**，`temperature` 0→**0**，`voltage_window` 8→**8**，`cycle_count` 92→**92**。

## 3. 五项定向核验
| 项目 | 结果 |
|---|---|
| T1-B 裸颜色词 | B28 4 → **0**（含 B2-P16/af02）PASS |
| T1-C P19/MAIN_FIG_P0008_001/af06 | **VLM READ**（`Coulombic efficiency / %`、`Capacitance`），PASS 进入 VLM |
| T2-A 双 Y 防串台 | `B2-P10/auto-02` **退出 READY**（`DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED`）、H2O/TEP-H2O 无 `%`；全批 `UNRESOLVED_NO_CURVE_SIDE_EVIDENCE` 9 Panel、`DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED` 7 Panel；B2-P13 单 Y 轴真 CE 图 4 个 READY 均保留、**零误伤** |
| T2-B 同名断枝去重 | `B2-P13/SI_01_FIG_P0020_001/af02` 活跃系列 4→**3**（`(NH4)2SO4 additives`、`BE`），`interpolated_point_count = 0` PASS |
| `y_unit` 非空率 | 全批 77/301 → **73/295**；READY 连续曲线 45/59 → **38/47**；分布 `{"%": 57, "A": 10, "°": 6}` |

### `UNRESOLVED_NO_CURVE_SIDE_EVIDENCE` Panel 清单
| paper | figure | panel |
|---|---|---|
| B2-P03 | MAIN_FIG_P0010_001 | auto-frame-02 |
| B2-P09 | MAIN_FIG_P0004_001 | auto-03 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-02 |
| B2-P13 | SI_01_FIG_P0032_001 | auto-single-frame |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-04 |
| B2-P17 | SI_01_FIG_P0016_001 | auto-frame-09 |
| B2-P19 | MAIN_FIG_P0008_001 | auto-frame-02 |
| B2-P19 | MAIN_FIG_P0008_001 | auto-frame-06 |
| B2-P19 | MAIN_FIG_P0008_001 | auto-frame-07 |

### `DUAL_Y_AXIS_CURVE_SIDE_UNRESOLVED` Panel 清单
| paper | figure | panel |
|---|---|---|
| B2-P03 | MAIN_FIG_P0010_001 | auto-frame-02 |
| B2-P10 | MAIN_FIG_P0010_001 | auto-02 |
| B2-P13 | SI_01_FIG_P0032_001 | auto-single-frame |
| B2-P17 | SI_01_FIG_P0015_001 | auto-frame-04 |
| B2-P19 | MAIN_FIG_P0008_001 | auto-frame-02 |
| B2-P19 | MAIN_FIG_P0008_001 | auto-frame-06 |
| B2-P19 | MAIN_FIG_P0008_001 | auto-frame-07 |

## 4. 纯净度与零回归
`marker:*`/`track-*`/`unnamed*`/`series_01`/纯时长/`Average`/Prompt 复读误绑全 **0**；悬空 `series_id` **0 / 2,726**；0 造点（`interpolated_point_count=0`，4 条坐标差异均为确定性分支拼接且 `point_count_before==after`）；0 异常曲线 / 0 假 READY；`B2-P03/SI_01_FIG_P0009_001/af03` 保持 READY、`B2-P28/MAIN_FIG_P0011_001/af04` 保持退出 READY；`Zn/Cu` 67→**66**（1 条丢失）、`Zn//Zn` 2 保持、`AS-IHF/Zn` 0；密钥/路径正则扫描 **0 命中**。

## 完好确认与交付
- 主工作区 `991601c9cdac82dc379fa574aa6158ce4f90b0b5`、`stash@{0}` `9b2bbb894c34c3727be98f39f91783b13b8959d0` 未改动。
- `test_outputs/b29c_main_v73t4_ollama_qwen25vl3b_batch2_30papers_20270101/`：`B29C_AUDIT_REPORT.md`、`B29C_SUMMARY.json`、`B29C_READY_SAMPLE_REDACTED.json`、`EVIDENCE_SHA256.txt`（30 Main + 10 SI + 3 报告文件）。
