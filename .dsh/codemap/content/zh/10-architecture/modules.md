---
id: modules
title: "目录结构与模块地图"
goal: "逐个说明顶层目录与核心模块的职责边界。"
status: fresh
parent: architecture
sources:
  - hsai/cli.py
  - hsai/cli_boot.py
  - hsai/cli_cards.py
  - hsai/cli_deck.py
  - hsai/cli_learn.py
  - hsai/cli_live.py
  - hsai/cli_meta.py
  - hsai/cli_mulligan.py
  - tests/test_audit_round10_state.py
  - tests/test_audit_round11_engine.py
  - tests/test_audit_round12_ui.py
  - tests/test_audit_round13_hygiene.py
  - tests/test_audit_round14.py
  - tests/test_audit_round4_contracts.py
  - tests/test_audit_round4_data.py
  - tests/test_audit_round4_engine.py
  - tools/_check_regex.py
  - tools/_diff_effects.py
  - tools/_final_audit.py
  - tools/_probe_effects.py
  - tools/preview_layout.py
  - tools/tags_audit.py
  - tools/_audit_hits.py
symbols:
  - main
  - _ensure_console
  - cmd_cards
  - _deck_from_code
  - cmd_learn
  - cmd_replay
  - cmd_meta
  - cmd_mulligan
  - MaxResourcesTest
  - _board
  - _snap
  - WeightsAtomicWriteTest
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:dbb76fb72afcb61e5e3a48e0f6e3df36454e65ec117c4ef27ce549e173a61496
confidence: high
---

# 目录结构与模块地图



## 这一页回答什么

本页回答：逐个说明顶层目录与核心模块的职责边界。

本页不覆盖：与「目录结构与模块地图」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 「main」函数定义于 hsai/cli.py:30-30。（证据：`hsai/cli.py:30-30`）
- 「_ensure_console」函数定义于 hsai/cli_boot.py:18-42。（证据：`hsai/cli_boot.py:18-42`）
- 「cmd_cards」函数定义于 hsai/cli_cards.py:11-25。（证据：`hsai/cli_cards.py:11-25`）
- 「_deck_from_code」函数定义于 hsai/cli_deck.py:17-32。（证据：`hsai/cli_deck.py:17-32`）
- 「cmd_learn」函数定义于 hsai/cli_learn.py:13-13。（证据：`hsai/cli_learn.py:13-13`）
- 「cmd_replay」函数定义于 hsai/cli_live.py:15-27。（证据：`hsai/cli_live.py:15-27`）
- 「cmd_meta」函数定义于 hsai/cli_meta.py:17-64。（证据：`hsai/cli_meta.py:17-64`）
- 「cmd_mulligan」函数定义于 hsai/cli_mulligan.py:13-13。（证据：`hsai/cli_mulligan.py:13-13`）
- 「MaxResourcesTest」类定义于 tests/test_audit_round10_state.py:18-42。（证据：`tests/test_audit_round10_state.py:18-42`）
- 「_board」函数定义于 tests/test_audit_round11_engine.py:13-16。（证据：`tests/test_audit_round11_engine.py:13-16`）
- 「_snap」函数定义于 tests/test_audit_round12_ui.py:27-53。（证据：`tests/test_audit_round12_ui.py:27-53`）
- 「WeightsAtomicWriteTest」类定义于 tests/test_audit_round13_hygiene.py:18-44。（证据：`tests/test_audit_round13_hygiene.py:18-44`）
- 「_db」函数定义于 hsai/cli_boot.py:43-50。（证据：`hsai/cli_boot.py:43-50`）
- 「_show_pending」函数定义于 hsai/cli_cards.py:26-26。（证据：`hsai/cli_cards.py:26-26`）
- 「cmd_deck」函数定义于 hsai/cli_deck.py:33-33。（证据：`hsai/cli_deck.py:33-33`）
- 「cmd_log」函数定义于 hsai/cli_live.py:28-53。（证据：`hsai/cli_live.py:28-53`）

## 设计意图与实现要点

- 本页聚焦「实现」相关实现：覆盖 12 个源码文件，约 1219 行。`hsai/cli.py:1-129`
- `hsai/cli.py` 属于「实现」相关实现：关键符号包括 main。`hsai/cli.py:1-129`
- `hsai/cli_boot.py` 属于「实现」相关实现：关键符号包括 _ensure_console、_db、_fix_streams。`hsai/cli_boot.py:1-69`
- `hsai/cli_cards.py` 属于「实现」相关实现：关键符号包括 cmd_cards、_show_pending。`hsai/cli_cards.py:1-40`
- `hsai/cli_deck.py` 属于「实现」相关实现：关键符号包括 _deck_from_code、cmd_deck。`hsai/cli_deck.py:1-158`
- `hsai/cli_learn.py` 属于「实现」相关实现：关键符号包括 cmd_learn。`hsai/cli_learn.py:1-57`
- `hsai/cli_live.py` 属于「实现」相关实现：关键符号包括 cmd_replay、cmd_log、_print_live。`hsai/cli_live.py:1-67`

## 结构与流程

```mermaid
graph TD
  n0["「仓库」"]
  n0 --> n1["「hsai」"]
  n1 --> n2["「hsai/cli.py」"]
  n1 --> n3["「hsai/cli_boot.py」"]
  n1 --> n4["「hsai/cli_cards.py」"]
  n1 --> n5["「hsai/cli_deck.py」"]
  n0 --> n6["「tests」"]
  n6 --> n7["「tests/test_audit_round10_state.py」"]
  n6 --> n8["「tests/test_audit_round11_engine.py」"]
  n6 --> n9["「tests/test_audit_round12_ui.py」"]
  n6 --> n10["「tests/test_audit_round13_hygiene.py」"]
```

## 实现细节

- `hsai/cli.py`（core）：关键符号 `main`。 证据：`hsai/cli.py:1-129`
- `hsai/cli_boot.py`（core）：关键符号 `_ensure_console`、`_db`、`_fix_streams`。 证据：`hsai/cli_boot.py:1-69`
- `hsai/cli_cards.py`（core）：关键符号 `cmd_cards`、`_show_pending`。 证据：`hsai/cli_cards.py:1-40`
- `hsai/cli_deck.py`（core）：关键符号 `_deck_from_code`、`cmd_deck`。 证据：`hsai/cli_deck.py:1-158`
- `hsai/cli_learn.py`（core）：关键符号 `cmd_learn`。 证据：`hsai/cli_learn.py:1-57`
- `hsai/cli_live.py`（core）：关键符号 `cmd_replay`、`cmd_log`、`_print_live`。 证据：`hsai/cli_live.py:1-67`
- `hsai/cli_meta.py`（core）：关键符号 `cmd_meta`、`_print_box_report`、`_sync_box`。 证据：`hsai/cli_meta.py:1-103`
- `hsai/cli_mulligan.py`（core）：关键符号 `cmd_mulligan`。 证据：`hsai/cli_mulligan.py:1-26`
- `tests/test_audit_round10_state.py`（test）：关键符号 `MaxResourcesTest`、`test_tag_key_accepts_maxresources`、`test_maxresources_event_survives_parse`、`test_side_prefers_maxresources_over_remaining`、`PlayStateExitTest`、`_playstate`。 证据：`tests/test_audit_round10_state.py:1-161`
- `tests/test_audit_round11_engine.py`（test）：关键符号 `_board`、`WeaponAttackParityTest`、`test_windfury_weapon_durability_caps_swings_in_lethal`、`test_broken_weapon_has_no_hero_attack_action`、`test_legal_hero_attack_implies_face_damage`、`LifestealHealTest`。 证据：`tests/test_audit_round11_engine.py:1-78`
- `tests/test_audit_round12_ui.py`（test）：关键符号 `_snap`、`_OverlayCase`、`setUp`、`SignatureCompletenessTest`、`_changed`、`test_signature_tracks_rendered_hud_fields`。 证据：`tests/test_audit_round12_ui.py:1-213`
- `tests/test_audit_round13_hygiene.py`（test）：关键符号 `WeightsAtomicWriteTest`、`test_save_weights_preserves_user_note_and_other_keys`、`test_failed_replace_keeps_old_file_intact`、`NestedEntityRefTest`、`test_block_start_nested_target_ref`、`test_choices_nested_source_ref`。 证据：`tests/test_audit_round13_hygiene.py:1-118`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `hsai/cli.py` | 核心实现文件，承载本页的主要逻辑。 | `main` |
| `hsai/cli_boot.py` | 核心实现文件，承载本页的主要逻辑。 | `_ensure_console`、`_db` |
| `hsai/cli_cards.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_cards`、`_show_pending` |
| `hsai/cli_deck.py` | 核心实现文件，承载本页的主要逻辑。 | `_deck_from_code`、`cmd_deck` |
| `hsai/cli_learn.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_learn` |
| `hsai/cli_live.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_replay`、`cmd_log` |
| `hsai/cli_meta.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_meta` |
| `hsai/cli_mulligan.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_mulligan` |
| `tests/test_audit_round10_state.py` | 测试文件，用于验证行为与边界条件。 | `MaxResourcesTest` |
| `tests/test_audit_round11_engine.py` | 测试文件，用于验证行为与边界条件。 | `_board` |
| `tests/test_audit_round12_ui.py` | 测试文件，用于验证行为与边界条件。 | `_snap` |
| `tests/test_audit_round13_hygiene.py` | 测试文件，用于验证行为与边界条件。 | `WeightsAtomicWriteTest` |

## 未决问题

- 「hsai/cli.py」 的运行时行为需要结合日志或实际执行确认。
- 「hsai/cli.py」 缺少对应测试，边界行为需要人工确认。
- 「hsai/cli.py」 的调用方分布尚未完全确认。