# B30 - V8.0（P1+P2）Stage 1 硬止损验收（3 篇）

- **锁定代码**：`main @ 94c4e39af97d1b198c92476f58e9caad6213d1fd`（PR #156 + #157 + #158，独立 detached worktree，40 位 `git rev-parse HEAD` 一致）
- **本地模型**：`qwen2.5vl:3b` @ `http://127.0.0.1:11434/v1`（E 盘 OllamaModels，GTX 1660 Ti）；零外部 API / `opencode` CLI
- **输入锁定**：Batch 2 全量 30 篇 Main **30/30** + SI **10/10** SHA256 与 B22/B28/B29c 一致；Stage 1 仅跑 `B2-P03 / B2-P12 / B2-P13`
- **Stage 2 未启动**

## 裁决：NO-GO（Stage 1 门禁 (b)(c) FAIL，立即止损）

| 门禁 | 要求 | 实测 | 结果 |
|---|---|---|---|
| (a) 错轴点列隔离 | `B2-P03/MAIN_FIG_P0010_001/auto-frame-02` 的 16–47 容量曲线进入 `quarantined_out_of_bounds_series` | **6 条** `CALIBRATION_AXIS_SIDE_MISMATCH` 已隔离（含 [21.91,46.69]、[16.68,96.56]）；活跃 2 条均未双轴标定 | **PASS** |
| (b) 时间梯度图例恢复 | `B2-P13/SI_01_FIG_P0015_001/auto-frame-06` 绑定数 ≥ 2（0/5/10 min） | `READY`，仅 1 条确定性 `10 min`（bindings=0），另 1 条无标签 → **绑定 0 < 2** | **FAIL** |
| (c) 工况槽位破局 | 3 篇活跃已标定 XY 曲线中 4 槽至少 2 个 `REPORTED > 0` | `additive_concentration` **2/51**；`cycle_count` 0/51、`temperature` 0/51、`voltage_window` 0/51 → 仅 **1/4** | **FAIL** |
| (d) 运行健康 | 0 失败 / 0 重试 / 0 `BrokenProcessPool` | 0 / 0 / 0（3 篇 NEEDS_REVIEW） | **PASS** |

### `auto-frame-02` 隔离明细
| series_id 尾段 | quarantine_reason |
|---|---|
| _auto_chromatic_01_branch_01 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_01 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_02 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_03 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_06 | CALIBRATION_AXIS_SIDE_MISMATCH |
| _auto_chromatic_02_branch_09 | CALIBRATION_AXIS_SIDE_MISMATCH |

### 止损说明
按派单「若 Stage 1 任一条件失败，立即止损回报 NO-GO，不启动 Stage 2」执行：**未启动全 30 篇 Stage 2**，未生成 `b30_v80_ollama_qwen25vl3b_30papers` 输出目录。

## 完好确认
- 主工作区未被写入：`991601c9cdac82dc379fa574aa6158ce4f90b0b5`
- `stash@{0}` 完好：`9b2bbb894c34c3727be98f39f91783b13b8959d0`

## 交付物
- `B30_AUDIT_REPORT.md`
- `B30_SUMMARY.json`
- `B30_READY_SAMPLE_REDACTED.json`
- `EVIDENCE_SHA256.txt`
