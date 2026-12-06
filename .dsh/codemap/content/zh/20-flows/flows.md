---
id: flows
title: "端到端核心链路"
goal: "串起从入口到主要输出的端到端流程。"
status: fresh
parent: architecture
sources:
  - hsai/advisor_board_helpers.py
  - hsai/advisor_config.py
  - hsai/ai.py
  - hsai/card_score.py
  - hsai/cards.py
  - hsai/cli.py
  - tests/test_advisor_board.py
  - tests/test_ai_layer.py
  - tests/test_audit_fixes_engine.py
  - tests/test_audit_fixes_round3.py
  - tests/test_audit_fixes_round7.py
  - tests/test_audit_round10_state.py
  - tools/_final_audit.py
  - tools/_probe_effects.py
  - tools/preview_layout.py
  - tools/tags_audit.py
  - tools/_audit_hits.py
  - tools/_check_regex.py
symbols:
  - _view_max_attacks
  - _load_json
  - load_config
  - _time_of
  - windfury_attacks
  - main
  - _state_with_weapon
  - DecisionParseTest
  - _board
  - _snap_r3
  - StubToplevelTest
  - MaxResourcesTest
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:15539f802ff97cc21084eb6f5ee7b480e1c3f519873bf85239c7ff1360b9dbfb
confidence: high
---

# 端到端核心链路



## 这一页回答什么

本页回答：串起从入口到主要输出的端到端流程。

本页不覆盖：与「端到端核心链路」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 「_view_max_attacks」函数定义于 hsai/advisor_board_helpers.py:23-28。（证据：`hsai/advisor_board_helpers.py:23-28`）
- 「_load_json」函数定义于 hsai/advisor_config.py:14-19。（证据：`hsai/advisor_config.py:14-19`）
- 配置项 HSAI_API_KEY 在 hsai/ai.py:45-45 中定义。（证据：`hsai/ai.py:45-45`）
- 「Contribution」类定义于 hsai/card_score.py:41-49。（证据：`hsai/card_score.py:41-49`）
- 「Card」类定义于 hsai/cards.py:73-138。（证据：`hsai/cards.py:73-138`）
- 「main」函数定义于 hsai/cli.py:30-30。（证据：`hsai/cli.py:30-30`）
- 「_state_with_weapon」函数定义于 tests/test_advisor_board.py:19-32。（证据：`tests/test_advisor_board.py:19-32`）
- 「DecisionParseTest」类定义于 tests/test_ai_layer.py:12-28。（证据：`tests/test_ai_layer.py:12-28`）
- 「_board」函数定义于 tests/test_audit_fixes_engine.py:42-45。（证据：`tests/test_audit_fixes_engine.py:42-45`）
- 「_snap_r3」函数定义于 tests/test_audit_fixes_round3.py:40-53。（证据：`tests/test_audit_fixes_round3.py:40-53`）
- 「StubToplevelTest」类定义于 tests/test_audit_fixes_round7.py:23-35。（证据：`tests/test_audit_fixes_round7.py:23-35`）
- 「MaxResourcesTest」类定义于 tests/test_audit_round10_state.py:18-42。（证据：`tests/test_audit_round10_state.py:18-42`）
- 「load_config」函数定义于 hsai/ai.py:37-48。（证据：`hsai/ai.py:37-48`）
- 「_attacks_left」函数定义于 hsai/advisor_board_helpers.py:29-41。（证据：`hsai/advisor_board_helpers.py:29-41`）
- 「_positive_scale」函数定义于 hsai/advisor_config.py:20-20。（证据：`hsai/advisor_config.py:20-20`）
- 「_time_of」函数定义于 hsai/card_score.py:50-64。（证据：`hsai/card_score.py:50-64`）

## 设计意图与实现要点

- 本页聚焦「实现」相关实现：覆盖 12 个源码文件，约 2982 行。`hsai/advisor_board_helpers.py:1-98`
- `hsai/advisor_board_helpers.py` 属于「实现」相关实现：关键符号包括 _view_max_attacks、_attacks_left、_woke_this_turn、_still_dormant。`hsai/advisor_board_helpers.py:1-98`
- `hsai/advisor_config.py` 属于「配置」相关实现：关键符号包括 _load_json、_positive_scale。`hsai/advisor_config.py:1-29`
- `hsai/ai.py` 属于「实现」相关实现：关键符号包括 load_config、enabled、is_ready、json_array；读取配置 HSAI_API_KEY。`hsai/ai.py:1-521`
- `hsai/card_score.py` 属于「实现」相关实现：关键符号包括 Contribution、_time_of、_scale、_effect_contributions。`hsai/card_score.py:1-191`
- `hsai/cards.py` 属于「实现」相关实现：关键符号包括 Card、class_cn、type_cn、keyword_cn。`hsai/cards.py:1-399`
- `hsai/cli.py` 属于「实现」相关实现：关键符号包括 main。`hsai/cli.py:1-129`

## 结构与流程

```mermaid
graph TD
  n0["「入口」"]
  n0 --> n1["「hsai」"]
  n1 --> n2["「hsai/advisor_board_helpers.py」"]
  n1 --> n3["「hsai/advisor_config.py」"]
  n1 --> n4["「hsai/ai.py」"]
  n1 --> n5["「hsai/card_score.py」"]
  n1 --> n6["「hsai/cards.py」"]
  n1 --> n7["「hsai/cli.py」"]
  n0 --> n8["「tests」"]
  n8 --> n9["「tests/test_advisor_board.py」"]
  n8 --> n10["「tests/test_ai_layer.py」"]
  n8 --> n11["「tests/test_audit_fixes_engine.py」"]
  n8 --> n12["「tests/test_audit_fixes_round3.py」"]
  n8 --> n13["「tests/test_audit_fixes_round7.py」"]
  n8 --> n14["「tests/test_audit_round10_state.py」"]
```

## 实现细节

- `hsai/advisor_board_helpers.py`（core）：关键符号 `_view_max_attacks`、`_attacks_left`、`_woke_this_turn`、`_still_dormant`、`_unit_from_view`、`_unknown_cards`。 证据：`hsai/advisor_board_helpers.py:1-98`
- `hsai/advisor_config.py`（core）：关键符号 `_load_json`、`_positive_scale`。 证据：`hsai/advisor_config.py:1-29`
- `hsai/ai.py`（core）：关键符号 `load_config`、`enabled`、`is_ready`、`json_array`、`build_prompt`、`v`；读取配置 `HSAI_API_KEY`。 证据：`hsai/ai.py:1-521`
- `hsai/card_score.py`（core）：关键符号 `Contribution`、`_time_of`、`_scale`、`_effect_contributions`、`score_card`、`effect_strength`。 证据：`hsai/card_score.py:1-191`
- `hsai/cards.py`（core）：关键符号 `Card`、`class_cn`、`type_cn`、`keyword_cn`、`is_minion`、`is_spell`。 证据：`hsai/cards.py:1-399`
- `hsai/cli.py`（core）：关键符号 `main`。 证据：`hsai/cli.py:1-129`
- `tests/test_advisor_board.py`（test）：关键符号 `_state_with_weapon`、`WeaponTest`、`test_weapon_keeps_durability`、`test_weapon_is_built_once`。 证据：`tests/test_advisor_board.py:1-53`
- `tests/test_ai_layer.py`（test）：关键符号 `DecisionParseTest`、`test_valid`、`test_out_of_range_falls_back`、`test_garbage_falls_back`、`test_empty`、`JsonArrayTest`。 证据：`tests/test_ai_layer.py:1-242`
- `tests/test_audit_fixes_engine.py`（test）：关键符号 `_board`、`RandomEnemyLethalTest`、`_spell`、`_with_spell`、`test_foe_has_minion_no_false_lethal`、`test_empty_board_counts_as_face`。 证据：`tests/test_audit_fixes_engine.py:1-742`
- `tests/test_audit_fixes_round3.py`（test）：关键符号 `_snap_r3`、`_state_with_weapon`、`_OverlayCase`、`setUp`、`_close`、`AttackPoolConsistencyTest`。 证据：`tests/test_audit_fixes_round3.py:1-333`
- `tests/test_audit_fixes_round7.py`（test）：关键符号 `StubToplevelTest`、`test_body_of_satellite_resolves_to_its_own_toplevel`、`_Case`、`setUp`、`KeyModeTransparencyTest`、`test_key_mode_applies_to_both_windows`。 证据：`tests/test_audit_fixes_round7.py:1-84`
- `tests/test_audit_round10_state.py`（test）：关键符号 `MaxResourcesTest`、`test_tag_key_accepts_maxresources`、`test_maxresources_event_survives_parse`、`test_side_prefers_maxresources_over_remaining`、`PlayStateExitTest`、`_playstate`。 证据：`tests/test_audit_round10_state.py:1-161`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `hsai/advisor_board_helpers.py` | 核心实现文件，承载本页的主要逻辑。 | `_view_max_attacks`、`_attacks_left` |
| `hsai/advisor_config.py` | 核心实现文件，承载本页的主要逻辑。 | `_load_json`、`_positive_scale` |
| `hsai/ai.py` | 核心实现文件，承载本页的主要逻辑。 | `load_config` |
| `hsai/card_score.py` | 核心实现文件，承载本页的主要逻辑。 | `Contribution`、`_time_of` |
| `hsai/cards.py` | 核心实现文件，承载本页的主要逻辑。 | `Card` |
| `hsai/cli.py` | 核心实现文件，承载本页的主要逻辑。 | `main` |
| `tests/test_advisor_board.py` | 测试文件，用于验证行为与边界条件。 | `_state_with_weapon` |
| `tests/test_ai_layer.py` | 测试文件，用于验证行为与边界条件。 | `DecisionParseTest` |
| `tests/test_audit_fixes_engine.py` | 测试文件，用于验证行为与边界条件。 | `_board` |
| `tests/test_audit_fixes_round3.py` | 测试文件，用于验证行为与边界条件。 | `_snap_r3` |
| `tests/test_audit_fixes_round7.py` | 测试文件，用于验证行为与边界条件。 | `StubToplevelTest` |
| `tests/test_audit_round10_state.py` | 测试文件，用于验证行为与边界条件。 | `MaxResourcesTest` |

## 未决问题

- 「hsai/advisor_board_helpers.py」 的运行时行为需要结合日志或实际执行确认。
- 「hsai/advisor_board_helpers.py」 缺少对应测试，边界行为需要人工确认。
- 「hsai/advisor_board_helpers.py」 的调用方分布尚未完全确认。