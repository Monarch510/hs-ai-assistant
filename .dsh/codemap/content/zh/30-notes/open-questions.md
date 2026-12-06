---
id: open-questions
title: "当前边界与待补充事项"
goal: "记录实现边界、已知缺口与需要人工确认的问题。"
status: fresh
parent: overview
sources:
  - AGENTS.md
  - AUDIT_REPORT.md
  - pyproject.toml
  - tools/dsh-hsai-bridge/package.json
  - hsai/cli_live.py
  - hsai/cli_meta.py
  - hsai/cli_mulligan.py
  - hsai/cli_review.py
  - hsai/cli_setup_log.py
  - tests/test_audit_round4_contracts.py
  - tests/test_audit_round4_data.py
  - tests/test_audit_round4_engine.py
  - tests/test_audit_round4_state.py
  - tests/test_audit_round4_ui.py
  - tools/tags_audit.py
  - tools/_audit_hits.py
  - tools/_check_regex.py
  - tools/_diff_effects.py
  - tools/_final_audit.py
symbols:
  - cmd_replay
  - cmd_meta
  - cmd_mulligan
  - cmd_review
  - cmd_setup_log
  - AuditRound4Contracts
  - TuningsGameIdTest
  - _board
  - _log
  - _snap
  - tags_path
  - clean
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:dac21bb3bee063c2c6f75573e50ea98ba798b237bd781fa93b3ceb72565d17b0
confidence: high
---

# 当前边界与待补充事项



## 这一页回答什么

本页回答：记录实现边界、已知缺口与需要人工确认的问题。

本页不覆盖：与「当前边界与待补充事项」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 「pyproject.toml」 是本页涉及的关键文件（角色：config）。（证据：`pyproject.toml:1-46`）
- 「tools/dsh-hsai-bridge/package.json」 是本页涉及的关键文件（角色：config）。（证据：`tools/dsh-hsai-bridge/package.json:1-31`）
- 「AGENTS.md」 中记录了与本页相关的说明。（证据：`AGENTS.md:1-102`）
- 「AUDIT_REPORT.md」 中记录了与本页相关的说明。（证据：`AUDIT_REPORT.md:1-128`）
- 「cmd_replay」函数定义于 hsai/cli_live.py:15-27。（证据：`hsai/cli_live.py:15-27`）
- 「cmd_meta」函数定义于 hsai/cli_meta.py:17-64。（证据：`hsai/cli_meta.py:17-64`）
- 「cmd_mulligan」函数定义于 hsai/cli_mulligan.py:13-13。（证据：`hsai/cli_mulligan.py:13-13`）
- 「cmd_review」函数定义于 hsai/cli_review.py:8-8。（证据：`hsai/cli_review.py:8-8`）
- 「cmd_setup_log」函数定义于 hsai/cli_setup_log.py:9-9。（证据：`hsai/cli_setup_log.py:9-9`）
- 「AuditRound4Contracts」类定义于 tests/test_audit_round4_contracts.py:28-50。（证据：`tests/test_audit_round4_contracts.py:28-50`）
- 「TuningsGameIdTest」类定义于 tests/test_audit_round4_data.py:29-78。（证据：`tests/test_audit_round4_data.py:29-78`）
- 「_board」函数定义于 tests/test_audit_round4_engine.py:22-25。（证据：`tests/test_audit_round4_engine.py:22-25`）
- 「cmd_log」函数定义于 hsai/cli_live.py:28-53。（证据：`hsai/cli_live.py:28-53`）
- 「_print_box_report」函数定义于 hsai/cli_meta.py:65-88。（证据：`hsai/cli_meta.py:65-88`）
- 「test_snapshot_has_no_source_key」函数定义于 tests/test_audit_round4_contracts.py:29-36。（证据：`tests/test_audit_round4_contracts.py:29-36`）
- 「setUp」函数定义于 tests/test_audit_round4_data.py:30-36。（证据：`tests/test_audit_round4_data.py:30-36`）

## 设计意图与实现要点

- 本页聚焦「实现」相关实现：覆盖 12 个源码文件，约 1115 行。`pyproject.toml:1-46`
- `hsai/cli_live.py` 属于「实现」相关实现：关键符号包括 cmd_replay、cmd_log、_print_live。`hsai/cli_live.py:1-67`
- `hsai/cli_meta.py` 属于「实现」相关实现：关键符号包括 cmd_meta、_print_box_report、_sync_box。`hsai/cli_meta.py:1-103`

## 结构与流程

```mermaid
graph TD
  n0["「本页」"]
  n0 --> n1["「pyproject.toml」"]
  n1 --> n2["「tools/dsh-hsai-bridge/package.json」"]
  n1 --> n3["「AGENTS.md」"]
  n1 --> n4["「AUDIT_REPORT.md」"]
  n1 --> n5["「hsai/cli_live.py」"]
```

## 实现细节

- `pyproject.toml`（config）：构建、依赖或配置相关文件，决定运行与打包方式。。 证据：`pyproject.toml:1-46`
- `tools/dsh-hsai-bridge/package.json`（config）：构建、依赖或配置相关文件，决定运行与打包方式。。 证据：`tools/dsh-hsai-bridge/package.json:1-31`
- `AGENTS.md`（doc）：说明性文档，用于补充背景信息。。 证据：`AGENTS.md:1-102`
- `AUDIT_REPORT.md`（doc）：说明性文档，用于补充背景信息。。 证据：`AUDIT_REPORT.md:1-128`
- `hsai/cli_live.py`（core）：关键符号 `cmd_replay`、`cmd_log`、`_print_live`。 证据：`hsai/cli_live.py:1-67`
- `hsai/cli_meta.py`（core）：关键符号 `cmd_meta`、`_print_box_report`、`_sync_box`。 证据：`hsai/cli_meta.py:1-103`
- `hsai/cli_mulligan.py`（core）：关键符号 `cmd_mulligan`。 证据：`hsai/cli_mulligan.py:1-26`
- `hsai/cli_review.py`（core）：关键符号 `cmd_review`。 证据：`hsai/cli_review.py:1-24`
- `hsai/cli_setup_log.py`（core）：关键符号 `cmd_setup_log`。 证据：`hsai/cli_setup_log.py:1-41`
- `tests/test_audit_round4_contracts.py`（test）：关键符号 `AuditRound4Contracts`、`test_snapshot_has_no_source_key`、`test_no_stale_times_three_wording`、`test_source_no_longer_has_identity_expression`。 证据：`tests/test_audit_round4_contracts.py:1-52`
- `tests/test_audit_round4_data.py`（test）：关键符号 `TuningsGameIdTest`、`setUp`、`tearDown`、`_row`、`test_same_game_id_three_rows_is_one_game`、`test_add_tunings_one_call_is_one_game`。 证据：`tests/test_audit_round4_data.py:1-295`
- `tests/test_audit_round4_engine.py`（test）：关键符号 `_board`、`_spell`、`FaceDamageParityTest`、`test_three_small_swings_break_a_big_taunt_and_still_hit_face`、`test_divine_taunt_costs_a_break_swing_then_its_full_hp`、`test_deathrattle_spawns_a_new_taunt_so_no_false_lethal`。 证据：`tests/test_audit_round4_engine.py:1-200`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `pyproject.toml` | 构建、依赖或配置相关文件，决定运行与打包方式。 | - |
| `tools/dsh-hsai-bridge/package.json` | 构建、依赖或配置相关文件，决定运行与打包方式。 | - |
| `AGENTS.md` | 说明性文档，用于补充背景信息。 | - |
| `AUDIT_REPORT.md` | 说明性文档，用于补充背景信息。 | - |
| `hsai/cli_live.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_replay`、`cmd_log` |
| `hsai/cli_meta.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_meta`、`_print_box_report` |
| `hsai/cli_mulligan.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_mulligan` |
| `hsai/cli_review.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_review` |
| `hsai/cli_setup_log.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_setup_log` |
| `tests/test_audit_round4_contracts.py` | 测试文件，用于验证行为与边界条件。 | `AuditRound4Contracts`、`test_snapshot_has_no_source_key` |
| `tests/test_audit_round4_data.py` | 测试文件，用于验证行为与边界条件。 | `TuningsGameIdTest`、`setUp` |
| `tests/test_audit_round4_engine.py` | 测试文件，用于验证行为与边界条件。 | `_board` |

## 未决问题

- 「pyproject.toml」 的运行时行为需要结合日志或实际执行确认。
- 「pyproject.toml」 缺少对应测试，边界行为需要人工确认。
- 「AGENTS.md」 只提供概述，具体细节需要回到源码确认。