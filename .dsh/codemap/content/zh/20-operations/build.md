---
id: build
title: "构建、运行与测试"
goal: "说明依赖安装、构建命令、运行方式与测试入口。"
status: fresh
parent: overview
sources:
  - pyproject.toml
  - tools/dsh-hsai-bridge/package.json
  - hsai/cli_deck.py
  - hsai/cli_learn.py
  - hsai/cli_live.py
  - hsai/cli_meta.py
  - tests/test_audit_round13_hygiene.py
  - tests/test_audit_round14.py
  - tests/test_audit_round4_contracts.py
  - tests/test_audit_round4_data.py
  - tools/_probe_effects.py
  - tools/preview_layout.py
  - tools/tags_audit.py
  - tools/_audit_hits.py
symbols:
  - _deck_from_code
  - cmd_learn
  - cmd_replay
  - cmd_meta
  - WeightsAtomicWriteTest
  - _card
  - AuditRound4Contracts
  - TuningsGameIdTest
  - section
  - tags_path
  - clean
  - cmd_deck
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:2808f60a8fc200442b85d577213e91621b0bb4204c8fb2bb22d70053e0beaf55
confidence: high
---

# 构建、运行与测试



## 这一页回答什么

本页回答：说明依赖安装、构建命令、运行方式与测试入口。

本页不覆盖：与「构建、运行与测试」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 「pyproject.toml」 是本页涉及的关键文件（角色：config）。（证据：`pyproject.toml:1-46`）
- 「tools/dsh-hsai-bridge/package.json」 是本页涉及的关键文件（角色：config）。（证据：`tools/dsh-hsai-bridge/package.json:1-31`）
- 「_deck_from_code」函数定义于 hsai/cli_deck.py:17-32。（证据：`hsai/cli_deck.py:17-32`）
- 「cmd_learn」函数定义于 hsai/cli_learn.py:13-13。（证据：`hsai/cli_learn.py:13-13`）
- 「cmd_replay」函数定义于 hsai/cli_live.py:15-27。（证据：`hsai/cli_live.py:15-27`）
- 「cmd_meta」函数定义于 hsai/cli_meta.py:17-64。（证据：`hsai/cli_meta.py:17-64`）
- 「WeightsAtomicWriteTest」类定义于 tests/test_audit_round13_hygiene.py:18-44。（证据：`tests/test_audit_round13_hygiene.py:18-44`）
- 「_card」函数定义于 tests/test_audit_round14.py:17-23。（证据：`tests/test_audit_round14.py:17-23`）
- 「AuditRound4Contracts」类定义于 tests/test_audit_round4_contracts.py:28-50。（证据：`tests/test_audit_round4_contracts.py:28-50`）
- 「TuningsGameIdTest」类定义于 tests/test_audit_round4_data.py:29-78。（证据：`tests/test_audit_round4_data.py:29-78`）
- 「tools/_probe_effects.py」 是本页涉及的关键文件（角色：core）。（证据：`tools/_probe_effects.py:1-37`）
- 「section」函数定义于 tools/preview_layout.py:22-35。（证据：`tools/preview_layout.py:22-35`）
- 「cmd_deck」函数定义于 hsai/cli_deck.py:33-33。（证据：`hsai/cli_deck.py:33-33`）
- 「cmd_log」函数定义于 hsai/cli_live.py:28-53。（证据：`hsai/cli_live.py:28-53`）
- 「_print_box_report」函数定义于 hsai/cli_meta.py:65-88。（证据：`hsai/cli_meta.py:65-88`）
- 「test_save_weights_preserves_user_note_and_other_keys」函数定义于 tests/test_audit_round13_hygiene.py:19-32。（证据：`tests/test_audit_round13_hygiene.py:19-32`）

## 设计意图与实现要点

- 本页聚焦「实现」相关实现：覆盖 12 个源码文件，约 1189 行。`pyproject.toml:1-46`
- `hsai/cli_deck.py` 属于「实现」相关实现：关键符号包括 _deck_from_code、cmd_deck。`hsai/cli_deck.py:1-158`
- `hsai/cli_learn.py` 属于「实现」相关实现：关键符号包括 cmd_learn。`hsai/cli_learn.py:1-57`
- `hsai/cli_live.py` 属于「实现」相关实现：关键符号包括 cmd_replay、cmd_log、_print_live。`hsai/cli_live.py:1-67`
- `hsai/cli_meta.py` 属于「实现」相关实现：关键符号包括 cmd_meta、_print_box_report、_sync_box。`hsai/cli_meta.py:1-103`

## 结构与流程

```mermaid
graph TD
  n0["「构建与运行」"]
  n0 --> n1["「pyproject.toml」"]
  n0 --> n2["「tools/dsh-hsai-bridge/package.json」"]
```

## 实现细节

- `pyproject.toml`（config）：构建、依赖或配置相关文件，决定运行与打包方式。。 证据：`pyproject.toml:1-46`
- `tools/dsh-hsai-bridge/package.json`（config）：构建、依赖或配置相关文件，决定运行与打包方式。。 证据：`tools/dsh-hsai-bridge/package.json:1-31`
- `hsai/cli_deck.py`（core）：关键符号 `_deck_from_code`、`cmd_deck`。 证据：`hsai/cli_deck.py:1-158`
- `hsai/cli_learn.py`（core）：关键符号 `cmd_learn`。 证据：`hsai/cli_learn.py:1-57`
- `hsai/cli_live.py`（core）：关键符号 `cmd_replay`、`cmd_log`、`_print_live`。 证据：`hsai/cli_live.py:1-67`
- `hsai/cli_meta.py`（core）：关键符号 `cmd_meta`、`_print_box_report`、`_sync_box`。 证据：`hsai/cli_meta.py:1-103`
- `tests/test_audit_round13_hygiene.py`（test）：关键符号 `WeightsAtomicWriteTest`、`test_save_weights_preserves_user_note_and_other_keys`、`test_failed_replace_keeps_old_file_intact`、`NestedEntityRefTest`、`test_block_start_nested_target_ref`、`test_choices_nested_source_ref`。 证据：`tests/test_audit_round13_hygiene.py:1-118`
- `tests/test_audit_round14.py`（test）：关键符号 `_card`、`_unit`、`_board`、`BrokenWeaponTest`、`test_broken_weapon_rolls_back_hero_atk`、`HeroPowerAoeTest`。 证据：`tests/test_audit_round14.py:1-147`
- `tests/test_audit_round4_contracts.py`（test）：关键符号 `AuditRound4Contracts`、`test_snapshot_has_no_source_key`、`test_no_stale_times_three_wording`、`test_source_no_longer_has_identity_expression`。 证据：`tests/test_audit_round4_contracts.py:1-52`
- `tests/test_audit_round4_data.py`（test）：关键符号 `TuningsGameIdTest`、`setUp`、`tearDown`、`_row`、`test_same_game_id_three_rows_is_one_game`、`test_add_tunings_one_call_is_one_game`。 证据：`tests/test_audit_round4_data.py:1-295`
- `tools/_probe_effects.py`（core）：核心实现文件，承载本页的主要逻辑。。 证据：`tools/_probe_effects.py:1-37`
- `tools/preview_layout.py`（core）：关键符号 `section`、`line`、`main`。 证据：`tools/preview_layout.py:1-78`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `pyproject.toml` | 构建、依赖或配置相关文件，决定运行与打包方式。 | - |
| `tools/dsh-hsai-bridge/package.json` | 构建、依赖或配置相关文件，决定运行与打包方式。 | - |
| `hsai/cli_deck.py` | 核心实现文件，承载本页的主要逻辑。 | `_deck_from_code`、`cmd_deck` |
| `hsai/cli_learn.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_learn` |
| `hsai/cli_live.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_replay`、`cmd_log` |
| `hsai/cli_meta.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_meta`、`_print_box_report` |
| `tests/test_audit_round13_hygiene.py` | 测试文件，用于验证行为与边界条件。 | `WeightsAtomicWriteTest`、`test_save_weights_preserves_user_note_and_other_keys` |
| `tests/test_audit_round14.py` | 测试文件，用于验证行为与边界条件。 | `_card` |
| `tests/test_audit_round4_contracts.py` | 测试文件，用于验证行为与边界条件。 | `AuditRound4Contracts` |
| `tests/test_audit_round4_data.py` | 测试文件，用于验证行为与边界条件。 | `TuningsGameIdTest` |
| `tools/_probe_effects.py` | 核心实现文件，承载本页的主要逻辑。 | - |
| `tools/preview_layout.py` | 核心实现文件，承载本页的主要逻辑。 | `section` |

## 未决问题

- 「pyproject.toml」 的运行时行为需要结合日志或实际执行确认。
- 「pyproject.toml」 缺少对应测试，边界行为需要人工确认。
- 「hsai/cli_deck.py」 的调用方分布尚未完全确认。