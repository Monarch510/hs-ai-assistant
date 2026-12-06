---
id: architecture
title: "技术架构总览"
goal: "解释仓库的分层结构、模块依赖与关键技术选型。"
status: fresh
parent: overview
sources:
  - hsai/ai.py
  - hsai/card_score.py
  - hsai/cards.py
  - hsai/cli.py
  - hsai/cli_boot.py
  - hsai/cli_cards.py
  - tests/test_audit_fixes_engine.py
  - tests/test_audit_fixes_round3.py
  - tests/test_audit_fixes_round7.py
  - tests/test_audit_round10_state.py
  - tests/test_audit_round11_engine.py
  - tests/test_audit_round12_ui.py
  - tools/preview_layout.py
  - tools/tags_audit.py
  - tools/_audit_hits.py
  - tools/_check_regex.py
  - tools/_diff_effects.py
  - tools/_final_audit.py
symbols:
  - load_config
  - _time_of
  - windfury_attacks
  - main
  - _ensure_console
  - cmd_cards
  - _board
  - _snap_r3
  - StubToplevelTest
  - MaxResourcesTest
  - _snap
  - section
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:0f08e9a3264ff423ce1b48ef8f669202e7d855787a6c42d9a13d59a1036dbcfb
confidence: high
---

# 技术架构总览



## 这一页回答什么

本页回答：解释仓库的分层结构、模块依赖与关键技术选型。

本页不覆盖：与「技术架构总览」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 配置项 HSAI_API_KEY 在 hsai/ai.py:45-45 中定义。（证据：`hsai/ai.py:45-45`）
- 「Contribution」类定义于 hsai/card_score.py:41-49。（证据：`hsai/card_score.py:41-49`）
- 「Card」类定义于 hsai/cards.py:73-138。（证据：`hsai/cards.py:73-138`）
- 「main」函数定义于 hsai/cli.py:30-30。（证据：`hsai/cli.py:30-30`）
- 「_ensure_console」函数定义于 hsai/cli_boot.py:18-42。（证据：`hsai/cli_boot.py:18-42`）
- 「cmd_cards」函数定义于 hsai/cli_cards.py:11-25。（证据：`hsai/cli_cards.py:11-25`）
- 「_board」函数定义于 tests/test_audit_fixes_engine.py:42-45。（证据：`tests/test_audit_fixes_engine.py:42-45`）
- 「_snap_r3」函数定义于 tests/test_audit_fixes_round3.py:40-53。（证据：`tests/test_audit_fixes_round3.py:40-53`）
- 「StubToplevelTest」类定义于 tests/test_audit_fixes_round7.py:23-35。（证据：`tests/test_audit_fixes_round7.py:23-35`）
- 「MaxResourcesTest」类定义于 tests/test_audit_round10_state.py:18-42。（证据：`tests/test_audit_round10_state.py:18-42`）
- 「_board」函数定义于 tests/test_audit_round11_engine.py:13-16。（证据：`tests/test_audit_round11_engine.py:13-16`）
- 「_snap」函数定义于 tests/test_audit_round12_ui.py:27-53。（证据：`tests/test_audit_round12_ui.py:27-53`）
- 「load_config」函数定义于 hsai/ai.py:37-48。（证据：`hsai/ai.py:37-48`）
- 「_time_of」函数定义于 hsai/card_score.py:50-64。（证据：`hsai/card_score.py:50-64`）
- 「class_cn」函数定义于 hsai/cards.py:96-98。（证据：`hsai/cards.py:96-98`）
- 「_db」函数定义于 hsai/cli_boot.py:43-50。（证据：`hsai/cli_boot.py:43-50`）

## 设计意图与实现要点

- 本页聚焦「实现」相关实现：覆盖 12 个源码文件，约 2960 行。`hsai/ai.py:1-521`
- `hsai/ai.py` 属于「实现」相关实现：关键符号包括 load_config、enabled、is_ready、json_array；读取配置 HSAI_API_KEY。`hsai/ai.py:1-521`
- `hsai/card_score.py` 属于「实现」相关实现：关键符号包括 Contribution、_time_of、_scale、_effect_contributions。`hsai/card_score.py:1-191`
- `hsai/cards.py` 属于「实现」相关实现：关键符号包括 Card、class_cn、type_cn、keyword_cn。`hsai/cards.py:1-399`
- `hsai/cli.py` 属于「实现」相关实现：关键符号包括 main。`hsai/cli.py:1-129`
- `hsai/cli_boot.py` 属于「实现」相关实现：关键符号包括 _ensure_console、_db、_fix_streams。`hsai/cli_boot.py:1-69`
- `hsai/cli_cards.py` 属于「实现」相关实现：关键符号包括 cmd_cards、_show_pending。`hsai/cli_cards.py:1-40`

## 结构与流程

```mermaid
graph TD
  n0["「仓库」"]
  n0 --> n1["「hsai」"]
  n0 --> n2["「tests」"]
```

## 实现细节

- `hsai/ai.py`（core）：关键符号 `load_config`、`enabled`、`is_ready`、`json_array`、`build_prompt`、`v`；读取配置 `HSAI_API_KEY`。 证据：`hsai/ai.py:1-521`
- `hsai/card_score.py`（core）：关键符号 `Contribution`、`_time_of`、`_scale`、`_effect_contributions`、`score_card`、`effect_strength`。 证据：`hsai/card_score.py:1-191`
- `hsai/cards.py`（core）：关键符号 `Card`、`class_cn`、`type_cn`、`keyword_cn`、`is_minion`、`is_spell`。 证据：`hsai/cards.py:1-399`
- `hsai/cli.py`（core）：关键符号 `main`。 证据：`hsai/cli.py:1-129`
- `hsai/cli_boot.py`（core）：关键符号 `_ensure_console`、`_db`、`_fix_streams`。 证据：`hsai/cli_boot.py:1-69`
- `hsai/cli_cards.py`（core）：关键符号 `cmd_cards`、`_show_pending`。 证据：`hsai/cli_cards.py:1-40`
- `tests/test_audit_fixes_engine.py`（test）：关键符号 `_board`、`RandomEnemyLethalTest`、`_spell`、`_with_spell`、`test_foe_has_minion_no_false_lethal`、`test_empty_board_counts_as_face`。 证据：`tests/test_audit_fixes_engine.py:1-742`
- `tests/test_audit_fixes_round3.py`（test）：关键符号 `_snap_r3`、`_state_with_weapon`、`_OverlayCase`、`setUp`、`_close`、`AttackPoolConsistencyTest`。 证据：`tests/test_audit_fixes_round3.py:1-333`
- `tests/test_audit_fixes_round7.py`（test）：关键符号 `StubToplevelTest`、`test_body_of_satellite_resolves_to_its_own_toplevel`、`_Case`、`setUp`、`KeyModeTransparencyTest`、`test_key_mode_applies_to_both_windows`。 证据：`tests/test_audit_fixes_round7.py:1-84`
- `tests/test_audit_round10_state.py`（test）：关键符号 `MaxResourcesTest`、`test_tag_key_accepts_maxresources`、`test_maxresources_event_survives_parse`、`test_side_prefers_maxresources_over_remaining`、`PlayStateExitTest`、`_playstate`。 证据：`tests/test_audit_round10_state.py:1-161`
- `tests/test_audit_round11_engine.py`（test）：关键符号 `_board`、`WeaponAttackParityTest`、`test_windfury_weapon_durability_caps_swings_in_lethal`、`test_broken_weapon_has_no_hero_attack_action`、`test_legal_hero_attack_implies_face_damage`、`LifestealHealTest`。 证据：`tests/test_audit_round11_engine.py:1-78`
- `tests/test_audit_round12_ui.py`（test）：关键符号 `_snap`、`_OverlayCase`、`setUp`、`SignatureCompletenessTest`、`_changed`、`test_signature_tracks_rendered_hud_fields`。 证据：`tests/test_audit_round12_ui.py:1-213`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `hsai/ai.py` | 核心实现文件，承载本页的主要逻辑。 | `load_config` |
| `hsai/card_score.py` | 核心实现文件，承载本页的主要逻辑。 | `Contribution`、`_time_of` |
| `hsai/cards.py` | 核心实现文件，承载本页的主要逻辑。 | `Card`、`class_cn` |
| `hsai/cli.py` | 核心实现文件，承载本页的主要逻辑。 | `main` |
| `hsai/cli_boot.py` | 核心实现文件，承载本页的主要逻辑。 | `_ensure_console`、`_db` |
| `hsai/cli_cards.py` | 核心实现文件，承载本页的主要逻辑。 | `cmd_cards` |
| `tests/test_audit_fixes_engine.py` | 测试文件，用于验证行为与边界条件。 | `_board` |
| `tests/test_audit_fixes_round3.py` | 测试文件，用于验证行为与边界条件。 | `_snap_r3` |
| `tests/test_audit_fixes_round7.py` | 测试文件，用于验证行为与边界条件。 | `StubToplevelTest` |
| `tests/test_audit_round10_state.py` | 测试文件，用于验证行为与边界条件。 | `MaxResourcesTest` |
| `tests/test_audit_round11_engine.py` | 测试文件，用于验证行为与边界条件。 | `_board` |
| `tests/test_audit_round12_ui.py` | 测试文件，用于验证行为与边界条件。 | `_snap` |

## 未决问题

- 「hsai/ai.py」 的运行时行为需要结合日志或实际执行确认。
- 「hsai/ai.py」 缺少对应测试，边界行为需要人工确认。
- 「hsai/ai.py」 的调用方分布尚未完全确认。