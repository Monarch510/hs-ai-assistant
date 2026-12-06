---
id: concepts
title: "核心概念与领域模型"
goal: "梳理仓库中的核心概念、实体与它们的关系。"
status: fresh
parent: overview
sources:
  - AGENTS.md
  - AUDIT_REPORT.md
  - hsai/advisor.py
  - hsai/advisor_board_helpers.py
  - hsai/advisor_config.py
  - hsai/ai.py
  - hsai/card_score.py
  - tests/test_advice.py
  - tests/test_advisor_board.py
  - tests/test_ai_layer.py
  - tests/test_audit_fixes_engine.py
  - tests/test_audit_fixes_round3.py
  - tools/_diff_effects.py
  - tools/_final_audit.py
  - tools/_probe_effects.py
  - tools/preview_layout.py
  - tools/tags_audit.py
symbols:
  - board_from_state
  - _view_max_attacks
  - _load_json
  - load_config
  - _time_of
  - _state
  - _state_with_weapon
  - DecisionParseTest
  - _board
  - _snap_r3
  - parse_with
  - clean
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:7ce75051b57f09f265ac288b89d0e11be995296c42e1a7449cb18cc717ad3eee
confidence: high
---

# 核心概念与领域模型



## 这一页回答什么

本页回答：梳理仓库中的核心概念、实体与它们的关系。

本页不覆盖：与「核心概念与领域模型」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 「AGENTS.md」 中记录了与本页相关的说明。（证据：`AGENTS.md:1-102`）
- 「AUDIT_REPORT.md」 中记录了与本页相关的说明。（证据：`AUDIT_REPORT.md:1-128`）
- 「board_from_state」函数定义于 hsai/advisor.py:57-188。（证据：`hsai/advisor.py:57-188`）
- 「_view_max_attacks」函数定义于 hsai/advisor_board_helpers.py:23-28。（证据：`hsai/advisor_board_helpers.py:23-28`）
- 「_load_json」函数定义于 hsai/advisor_config.py:14-19。（证据：`hsai/advisor_config.py:14-19`）
- 配置项 HSAI_API_KEY 在 hsai/ai.py:45-45 中定义。（证据：`hsai/ai.py:45-45`）
- 「Contribution」类定义于 hsai/card_score.py:41-49。（证据：`hsai/card_score.py:41-49`）
- 「InferTest」类定义于 tests/test_advice.py:26-68。（证据：`tests/test_advice.py:26-68`）
- 「_state_with_weapon」函数定义于 tests/test_advisor_board.py:19-32。（证据：`tests/test_advisor_board.py:19-32`）
- 「DecisionParseTest」类定义于 tests/test_ai_layer.py:12-28。（证据：`tests/test_ai_layer.py:12-28`）
- 「_board」函数定义于 tests/test_audit_fixes_engine.py:42-45。（证据：`tests/test_audit_fixes_engine.py:42-45`）
- 「_snap_r3」函数定义于 tests/test_audit_fixes_round3.py:40-53。（证据：`tests/test_audit_fixes_round3.py:40-53`）
- 「load_config」函数定义于 hsai/ai.py:37-48。（证据：`hsai/ai.py:37-48`）
- 「_by_hand_order」函数定义于 hsai/advisor.py:189-206。（证据：`hsai/advisor.py:189-206`）
- 「_attacks_left」函数定义于 hsai/advisor_board_helpers.py:29-41。（证据：`hsai/advisor_board_helpers.py:29-41`）
- 「_positive_scale」函数定义于 hsai/advisor_config.py:20-20。（证据：`hsai/advisor_config.py:20-20`）

## 设计意图与实现要点

- 本页聚焦「实现」相关实现：覆盖 12 个源码文件，约 3622 行。`AGENTS.md:1-102`
- `hsai/advisor.py` 属于「实现」相关实现：关键符号包括 board_from_state、_by_hand_order、_backfill_mulligan、_class_from_seen。`hsai/advisor.py:1-933`
- `hsai/advisor_board_helpers.py` 属于「实现」相关实现：关键符号包括 _view_max_attacks、_attacks_left、_woke_this_turn、_still_dormant。`hsai/advisor_board_helpers.py:1-98`
- `hsai/advisor_config.py` 属于「配置」相关实现：关键符号包括 _load_json、_positive_scale。`hsai/advisor_config.py:1-29`
- `hsai/ai.py` 属于「实现」相关实现：关键符号包括 load_config、enabled、is_ready、json_array；读取配置 HSAI_API_KEY。`hsai/ai.py:1-521`

## 结构与流程

```mermaid
graph TD
  n0["「本页」"]
  n0 --> n1["「AGENTS.md」"]
  n1 --> n2["「AUDIT_REPORT.md」"]
  n1 --> n3["「hsai/advisor.py」"]
  n1 --> n4["「hsai/advisor_board_helpers.py」"]
  n1 --> n5["「hsai/advisor_config.py」"]
```

## 实现细节

- `AGENTS.md`（doc）：说明性文档，用于补充背景信息。。 证据：`AGENTS.md:1-102`
- `AUDIT_REPORT.md`（doc）：说明性文档，用于补充背景信息。。 证据：`AUDIT_REPORT.md:1-128`
- `hsai/advisor.py`（core）：关键符号 `board_from_state`、`_by_hand_order`、`_backfill_mulligan`、`_class_from_seen`、`_turn_extras`、`Advisor`。 证据：`hsai/advisor.py:1-933`
- `hsai/advisor_board_helpers.py`（core）：关键符号 `_view_max_attacks`、`_attacks_left`、`_woke_this_turn`、`_still_dormant`、`_unit_from_view`、`_unknown_cards`。 证据：`hsai/advisor_board_helpers.py:1-98`
- `hsai/advisor_config.py`（core）：关键符号 `_load_json`、`_positive_scale`。 证据：`hsai/advisor_config.py:1-29`
- `hsai/ai.py`（core）：关键符号 `load_config`、`enabled`、`is_ready`、`json_array`、`build_prompt`、`v`；读取配置 `HSAI_API_KEY`。 证据：`hsai/ai.py:1-521`
- `hsai/card_score.py`（core）：关键符号 `Contribution`、`_time_of`、`_scale`、`_effect_contributions`、`score_card`、`effect_strength`。 证据：`hsai/card_score.py:1-191`
- `tests/test_advice.py`（test）：关键符号 `InferTest`、`setUpClass`、`test_posteriors_sum_to_one`、`test_signature_card_shifts_prediction`、`test_evidence_is_explained`、`test_no_archetype_for_class`。 证据：`tests/test_advice.py:1-250`
- `tests/test_advisor_board.py`（test）：关键符号 `_state_with_weapon`、`WeaponTest`、`test_weapon_keeps_durability`、`test_weapon_is_built_once`。 证据：`tests/test_advisor_board.py:1-53`
- `tests/test_ai_layer.py`（test）：关键符号 `DecisionParseTest`、`test_valid`、`test_out_of_range_falls_back`、`test_garbage_falls_back`、`test_empty`、`JsonArrayTest`。 证据：`tests/test_ai_layer.py:1-242`
- `tests/test_audit_fixes_engine.py`（test）：关键符号 `_board`、`RandomEnemyLethalTest`、`_spell`、`_with_spell`、`test_foe_has_minion_no_false_lethal`、`test_empty_board_counts_as_face`。 证据：`tests/test_audit_fixes_engine.py:1-742`
- `tests/test_audit_fixes_round3.py`（test）：关键符号 `_snap_r3`、`_state_with_weapon`、`_OverlayCase`、`setUp`、`_close`、`AttackPoolConsistencyTest`。 证据：`tests/test_audit_fixes_round3.py:1-333`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `AGENTS.md` | 说明性文档，用于补充背景信息。 | - |
| `AUDIT_REPORT.md` | 说明性文档，用于补充背景信息。 | - |
| `hsai/advisor.py` | 核心实现文件，承载本页的主要逻辑。 | `board_from_state`、`_by_hand_order` |
| `hsai/advisor_board_helpers.py` | 核心实现文件，承载本页的主要逻辑。 | `_view_max_attacks`、`_attacks_left` |
| `hsai/advisor_config.py` | 核心实现文件，承载本页的主要逻辑。 | `_load_json`、`_positive_scale` |
| `hsai/ai.py` | 核心实现文件，承载本页的主要逻辑。 | `load_config` |
| `hsai/card_score.py` | 核心实现文件，承载本页的主要逻辑。 | `Contribution` |
| `tests/test_advice.py` | 测试文件，用于验证行为与边界条件。 | `InferTest` |
| `tests/test_advisor_board.py` | 测试文件，用于验证行为与边界条件。 | `_state_with_weapon` |
| `tests/test_ai_layer.py` | 测试文件，用于验证行为与边界条件。 | `DecisionParseTest` |
| `tests/test_audit_fixes_engine.py` | 测试文件，用于验证行为与边界条件。 | `_board` |
| `tests/test_audit_fixes_round3.py` | 测试文件，用于验证行为与边界条件。 | `_snap_r3` |

## 未决问题

- 「AGENTS.md」 的运行时行为需要结合日志或实际执行确认。
- 「AGENTS.md」 缺少对应测试，边界行为需要人工确认。
- 「hsai/advisor.py」 的调用方分布尚未完全确认。