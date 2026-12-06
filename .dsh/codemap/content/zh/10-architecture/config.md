---
id: config
title: "配置与环境变量"
goal: "列出配置项、环境变量及其默认值与影响范围。"
status: fresh
parent: architecture
sources:
  - hsai/ai.py
  - hsai/dsh_bridge.py
  - hsai/logwatch.py
  - hsai/cli_mulligan.py
  - hsai/cli_review.py
  - hsai/cli_setup_log.py
  - tests/test_audit_round4_engine.py
  - tests/test_audit_round4_state.py
  - tests/test_audit_round4_ui.py
symbols:
  - load_config
  - cli_path
  - _powershell
  - cmd_mulligan
  - cmd_review
  - cmd_setup_log
  - _board
  - _log
  - _snap
  - enabled
  - queue_request
  - running_hearthstone_dir
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:1d88240dd8b9bdf1e2824586263dea96b18ac389247b6aff99191060a344f93f
confidence: high
---

# 配置与环境变量



## 这一页回答什么

本页回答：列出配置项、环境变量及其默认值与影响范围。

本页不覆盖：与「配置与环境变量」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 配置项 HSAI_API_KEY 在 hsai/ai.py:45-45 中定义。（证据：`hsai/ai.py:45-45`）
- 配置项 LOCALAPPDATA 在 hsai/dsh_bridge.py:32-32 中定义。（证据：`hsai/dsh_bridge.py:32-32`）
- 配置项 LOCALAPPDATA 在 hsai/logwatch.py:116-116 中定义。（证据：`hsai/logwatch.py:116-116`）
- 「cmd_mulligan」函数定义于 hsai/cli_mulligan.py:13-13。（证据：`hsai/cli_mulligan.py:13-13`）
- 「cmd_review」函数定义于 hsai/cli_review.py:8-8。（证据：`hsai/cli_review.py:8-8`）
- 「cmd_setup_log」函数定义于 hsai/cli_setup_log.py:9-9。（证据：`hsai/cli_setup_log.py:9-9`）
- 「_board」函数定义于 tests/test_audit_round4_engine.py:22-25。（证据：`tests/test_audit_round4_engine.py:22-25`）
- 「_log」函数定义于 tests/test_audit_round4_state.py:21-24。（证据：`tests/test_audit_round4_state.py:21-24`）
- 「_snap」函数定义于 tests/test_audit_round4_ui.py:39-44。（证据：`tests/test_audit_round4_ui.py:39-44`）
- 配置项 HSAI_DSH_CLI 在 hsai/dsh_bridge.py:39-39 中定义。（证据：`hsai/dsh_bridge.py:39-39`）
- 配置项 APPDATA 在 hsai/logwatch.py:117-117 中定义。（证据：`hsai/logwatch.py:117-117`）
- 「load_config」函数定义于 hsai/ai.py:37-48。（证据：`hsai/ai.py:37-48`）
- 「_spell」函数定义于 tests/test_audit_round4_engine.py:26-29。（证据：`tests/test_audit_round4_engine.py:26-29`）
- 「_resolved」函数定义于 tests/test_audit_round4_state.py:25-29。（证据：`tests/test_audit_round4_state.py:25-29`）
- 「_OverlayCase」类定义于 tests/test_audit_round4_ui.py:45-73。（证据：`tests/test_audit_round4_ui.py:45-73`）

## 设计意图与实现要点

- 本页聚焦「实现」相关实现：覆盖 9 个源码文件，约 1966 行。`hsai/ai.py:1-521`
- `hsai/ai.py` 属于「实现」相关实现：关键符号包括 load_config、enabled、is_ready、json_array；读取配置 HSAI_API_KEY。`hsai/ai.py:1-521`
- `hsai/dsh_bridge.py` 属于「实现」相关实现：关键符号包括 cli_path、queue_request、launch、_open_when_ready；读取配置 LOCALAPPDATA、HSAI_DSH_CLI。`hsai/dsh_bridge.py:1-131`
- `hsai/logwatch.py` 属于「实现」相关实现：关键符号包括 _powershell、running_hearthstone_dir、cached_install_dir、remember_install_dir；读取配置 LOCALAPPDATA、APPDATA。`hsai/logwatch.py:1-321`
- `hsai/cli_mulligan.py` 属于「实现」相关实现：关键符号包括 cmd_mulligan。`hsai/cli_mulligan.py:1-26`
- `hsai/cli_review.py` 属于「实现」相关实现：关键符号包括 cmd_review。`hsai/cli_review.py:1-24`
- `hsai/cli_setup_log.py` 属于「实现」相关实现：关键符号包括 cmd_setup_log。`hsai/cli_setup_log.py:1-41`

## 结构与流程

```mermaid
graph TD
  n0["「配置」"]
  n0 --> n1["「HSAI_API_KEY」"]
  n0 --> n2["「LOCALAPPDATA」"]
  n0 --> n3["「LOCALAPPDATA」"]
  n0 --> n4["「HSAI_DSH_CLI」"]
  n0 --> n5["「APPDATA」"]
```

## 实现细节

- `hsai/ai.py`（core）：关键符号 `load_config`、`enabled`、`is_ready`、`json_array`、`build_prompt`、`v`；读取配置 `HSAI_API_KEY`。 证据：`hsai/ai.py:1-521`
- `hsai/dsh_bridge.py`（core）：关键符号 `cli_path`、`queue_request`、`launch`、`_open_when_ready`、`_port_free`；读取配置 `LOCALAPPDATA`、`HSAI_DSH_CLI`。 证据：`hsai/dsh_bridge.py:1-131`
- `hsai/logwatch.py`（core）：关键符号 `_powershell`、`running_hearthstone_dir`、`cached_install_dir`、`remember_install_dir`、`candidate_roots`、`_logs_in`；读取配置 `LOCALAPPDATA`、`APPDATA`。 证据：`hsai/logwatch.py:1-321`
- `hsai/cli_mulligan.py`（core）：关键符号 `cmd_mulligan`。 证据：`hsai/cli_mulligan.py:1-26`
- `hsai/cli_review.py`（core）：关键符号 `cmd_review`。 证据：`hsai/cli_review.py:1-24`
- `hsai/cli_setup_log.py`（core）：关键符号 `cmd_setup_log`。 证据：`hsai/cli_setup_log.py:1-41`
- `tests/test_audit_round4_engine.py`（test）：关键符号 `_board`、`_spell`、`FaceDamageParityTest`、`test_three_small_swings_break_a_big_taunt_and_still_hit_face`、`test_divine_taunt_costs_a_break_swing_then_its_full_hp`、`test_deathrattle_spawns_a_new_taunt_so_no_false_lethal`。 证据：`tests/test_audit_round4_engine.py:1-200`
- `tests/test_audit_round4_state.py`（test）：关键符号 `_log`、`_resolved`、`N1SetupLogConfigTest`、`setUp`、`_setup`、`test_other_section_level1_power_level0_is_overwritten`。 证据：`tests/test_audit_round4_state.py:1-259`
- `tests/test_audit_round4_ui.py`（test）：关键符号 `_snap`、`_OverlayCase`、`setUp`、`SectionToggleUsesSnapTest`、`test_toggle_section_after_a_frame_does_not_crash`、`render_requires_dict`。 证据：`tests/test_audit_round4_ui.py:1-443`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `hsai/ai.py` | 核心实现文件，承载本页的主要逻辑。 | `load_config` |
| `hsai/dsh_bridge.py` | 核心实现文件，承载本页的主要逻辑。 | - |
| `hsai/logwatch.py` | 核心实现文件，承载本页的主要逻辑。 | - |
| `hsai/cli_mulligan.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_mulligan` |
| `hsai/cli_review.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_review` |
| `hsai/cli_setup_log.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_setup_log` |
| `tests/test_audit_round4_engine.py` | 测试文件，用于验证行为与边界条件。 | `_board`、`_spell` |
| `tests/test_audit_round4_state.py` | 测试文件，用于验证行为与边界条件。 | `_log`、`_resolved` |
| `tests/test_audit_round4_ui.py` | 测试文件，用于验证行为与边界条件。 | `_snap`、`_OverlayCase` |

## 未决问题

- 「hsai/ai.py」 的运行时行为需要结合日志或实际执行确认。
- 「hsai/ai.py」 缺少对应测试，边界行为需要人工确认。
- 「hsai/ai.py」 的调用方分布尚未完全确认。