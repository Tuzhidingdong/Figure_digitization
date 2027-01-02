# B30B - V8.0-P3 Stage 1 硬止损验收（3 篇）

- **锁定代码**：`main @ 3ac11b17e519a572120139f875e052cae2ffe706`（PR #159，独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **本地模型**：`qwen2.5vl:3b` @ `http://127.0.0.1:11434/v1`（E 盘 OllamaModels，GTX 1660 Ti）；零外部付费 API / `opencode` CLI
- **输入锁定**：Batch 2 全量 30 篇 Main **30/30** + SI **10/10** SHA256 与 B22/B28/B29c/B30 一致；Stage 1 独立 3 篇只读输入 + 单次 `run --all`
- **Stage 2 未启动**

## 裁决：NO-GO（Stage 1 门禁 (b) FAIL，立即止损）

| 门禁 | 要求 | 实测 | 结果 |
|---|---|---|---|
| (a) 错轴点列隔离 | `B2-P03/MAIN_FIG_P0010_001/auto-frame-02` 错轴曲线进入隔离，活跃双轴标定曲线无 16–47 容量点列 | **8 条隔离**（其中 6 条 `CALIBRATION_AXIS_SIDE_MISMATCH`，含 [21.91,46.69]、[16.68,96.56]）；活跃双轴标定 **0 条** | **PASS** |
| (b) 时间梯度图例恢复（修正口径） | `B2-P13/SI_01_FIG_P0015_001/auto-frame-06` 活跃已标定 XY 非空图例数 ≥ 2（重点 10 min / 5 min） | 活跃已标定 XY 2 条，非空图例 **1 条**（`5 min`，`INPLOT_SWATCH`），`10 min` 未恢复 → **1 < 2** | **FAIL** |
| (c) 4 大工况槽位破零 | 至少 2 槽 `REPORTED > 0`，并记录 `AXIS_RANGE_DERIVED` 与 context index | `cycle_count` **29/39**（全为 `AXIS_RANGE_DERIVED`）、`voltage_window` **21/39**（`RULE_EXTRACTED`）、`additive_concentration` 2/39、`temperature` 0/39 → **3/4 槽 > 0**；context index entries：`B2-P03` 1341、`B2-P12` 1004、`B2-P13` 1323（均非空） | **PASS** |
| (d) 运行健康 | 0 失败 / 0 重试 / 0 `BrokenProcessPool` | 0 / 0 / 0 | **PASS** |

### `auto-frame-02` 隔离明细
| series_id 尾段 | quarantine_reason |
|---|---|
| _auto_chromatic_01_branch_01 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_01 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_02 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_03 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_06 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_09 | CALIBRATION_AXIS_SIDE_MISMATCH |
| :marker-542ebacc6b686eeab707 | None |
| :marker-fd845215fd8a1d45fedc | None |

### 止损说明
按派单一「任一 FAIL 立即止损汇报 NO-GO」执行：**未启动全 30 篇 Stage 2**，未生成 `b30b_v80p3_ollama_qwen25vl3b_30papers` 输出目录。V8.0-P3 已显著修复 (a)(c)（错轴隔离 + `cycle_count` 29 条 `AXIS_RANGE_DERIVED` + `voltage_window` 21 条），但 (b) 时间梯度图例仅恢复 `5 min` 1 条。

## 完好确认
- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物
- `B30B_AUDIT_REPORT.md`
- `B30B_SUMMARY.json`
- `B30B_READY_SAMPLE_REDACTED.json`
- `EVIDENCE_SHA256.txt`
