---
id: module-hsai
title: "模块：hsai"
goal: "说明 hsai 模块的职责、关键文件、对外接口与依赖关系。"
status: fresh
parent: architecture
sources:
  - hsai/tag_rules.py
  - hsai/state.py
  - hsai/ui.py
  - hsai/cards.py
  - hsai/ui_render.py
  - hsai/advisor.py
  - hsai/ai.py
  - hsai/decks.py
  - hsai/model_units.py
  - hsai/infer.py
symbols:
  - plain_text
  - _attacks_limit
  - _acquire_single_instance
  - windfury_attacks
  - _num
  - board_from_state
  - load_config
  - find_decks_log
  - summon_random_minion
  - DeckPredictor
  - _clauses
  - replay_log_text
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:7c90769b29584defc73e2e05d8723fbe0a387f56148c2e611538801eb2dc588f
confidence: high
---

# 模块：hsai



## 这一页回答什么

本页回答：说明 hsai 模块的职责、关键文件、对外接口与依赖关系。

本页不覆盖：与「模块：hsai」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 「plain_text」函数定义于 hsai/tag_rules.py:42-51。（证据：`hsai/tag_rules.py:42-51`）
- 「_attacks_limit」函数定义于 hsai/state.py:34-43。（证据：`hsai/state.py:34-43`）
- 「Overlay」类定义于 hsai/ui.py:60-796。（证据：`hsai/ui.py:60-796`）
- 「Card」类定义于 hsai/cards.py:73-138。（证据：`hsai/cards.py:73-138`）
- 「_num」函数定义于 hsai/ui_render.py:34-37。（证据：`hsai/ui_render.py:34-37`）
- 「board_from_state」函数定义于 hsai/advisor.py:57-188。（证据：`hsai/advisor.py:57-188`）
- 配置项 HSAI_API_KEY 在 hsai/ai.py:45-45 中定义。（证据：`hsai/ai.py:45-45`）
- 「SavedDeck」类定义于 hsai/decks.py:37-71。（证据：`hsai/decks.py:37-71`）
- 「Unit」类定义于 hsai/model_units.py:21-92。（证据：`hsai/model_units.py:21-92`）
- 「DeckPredictor」类定义于 hsai/infer.py:47-47。（证据：`hsai/infer.py:47-47`）
- 「load_config」函数定义于 hsai/ai.py:37-48。（证据：`hsai/ai.py:37-48`）
- 「_clauses」函数定义于 hsai/tag_rules.py:52-54。（证据：`hsai/tag_rules.py:52-54`）
- 「GameState」类定义于 hsai/state.py:44-1417。（证据：`hsai/state.py:44-1417`）
- 「__init__」函数定义于 hsai/ui.py:61-173。（证据：`hsai/ui.py:61-173`）
- 「class_cn」函数定义于 hsai/cards.py:96-98。（证据：`hsai/cards.py:96-98`）
- 「_wheel_dir」函数定义于 hsai/ui_render.py:38-48。（证据：`hsai/ui_render.py:38-48`）

## 设计意图与实现要点

- 本页聚焦「模块 hsai」相关实现：覆盖 10 个源码文件，约 7389 行。`hsai/tag_rules.py:1-1013`
- `hsai/tag_rules.py` 属于「实现」相关实现：关键符号包括 plain_text、_clauses、_is_quest_clause、_is_upgrade_hint。`hsai/tag_rules.py:1-1013`
- `hsai/state.py` 属于「实现」相关实现：关键符号包括 _attacks_limit、GameState、__init__、reset。`hsai/state.py:1-1423`
- `hsai/ui.py` 属于「界面」相关实现：关键符号包括 Overlay、__init__、_build_shell、_build_panes。`hsai/ui.py:1-868`
- `hsai/cards.py` 属于「实现」相关实现：关键符号包括 Card、class_cn、type_cn、keyword_cn。`hsai/cards.py:1-399`
- `hsai/ui_render.py` 属于「界面」相关实现：关键符号包括 _num、_wheel_dir、_deck_tip_lines、Renderer。`hsai/ui_render.py:1-843`
- `hsai/advisor.py` 属于「实现」相关实现：关键符号包括 board_from_state、_by_hand_order、_backfill_mulligan、_class_from_seen。`hsai/advisor.py:1-933`

## 结构与流程

```mermaid
graph TD
  n0["「本页」"]
  n0 --> n1["「hsai/tag_rules.py」"]
  n1 --> n2["「hsai/state.py」"]
  n1 --> n3["「hsai/ui.py」"]
  n1 --> n4["「hsai/cards.py」"]
  n1 --> n5["「hsai/ui_render.py」"]
```

## 实现细节

- `hsai/tag_rules.py`（core）：关键符号 `plain_text`、`_clauses`、`_is_quest_clause`、`_is_upgrade_hint`、`_effect_clauses`、`_is_own_target`。 证据：`hsai/tag_rules.py:1-1013`
- `hsai/state.py`（core）：关键符号 `_attacks_limit`、`GameState`、`__init__`、`reset`、`apply_many`、`apply`。 证据：`hsai/state.py:1-1423`
- `hsai/ui.py`（core）：关键符号 `Overlay`、`__init__`、`_build_shell`、`_build_panes`、`_mull_default_pos`、`_make_pane`。 证据：`hsai/ui.py:1-868`
- `hsai/cards.py`（core）：关键符号 `Card`、`class_cn`、`type_cn`、`keyword_cn`、`is_minion`、`is_spell`。 证据：`hsai/cards.py:1-399`
- `hsai/ui_render.py`（core）：关键符号 `_num`、`_wheel_dir`、`_deck_tip_lines`、`Renderer`、`_bind_wheel_tree`、`_widget_alive`。 证据：`hsai/ui_render.py:1-843`
- `hsai/advisor.py`（core）：关键符号 `board_from_state`、`_by_hand_order`、`_backfill_mulligan`、`_class_from_seen`、`_turn_extras`、`Advisor`。 证据：`hsai/advisor.py:1-933`
- `hsai/ai.py`（core）：关键符号 `load_config`、`enabled`、`is_ready`、`json_array`、`build_prompt`、`v`；读取配置 `HSAI_API_KEY`。 证据：`hsai/ai.py:1-521`
- `hsai/decks.py`（core）：关键符号 `SavedDeck`、`class_cn`、`size`、`as_dict`、`to_json`、`find_decks_log`。 证据：`hsai/decks.py:1-455`
- `hsai/model_units.py`（core）：关键符号 `Unit`、`__post_init__`、`max_attacks`、`value`、`take_damage`、`heal`。 证据：`hsai/model_units.py:1-470`
- `hsai/infer.py`（core）：关键符号 `DeckPredictor`、`__init__`、`_pool`、`_rarity_weight`、`_dist`、`_weight`。 证据：`hsai/infer.py:1-464`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `hsai/tag_rules.py` | 核心实现文件，承载本页的主要逻辑。 | `plain_text`、`_clauses` |
| `hsai/state.py` | 核心实现文件，承载本页的主要逻辑。 | `_attacks_limit`、`GameState` |
| `hsai/ui.py` | 核心实现文件，承载本页的主要逻辑。 | `Overlay`、`__init__` |
| `hsai/cards.py` | 核心实现文件，承载本页的主要逻辑。 | `Card`、`class_cn` |
| `hsai/ui_render.py` | 核心实现文件，承载本页的主要逻辑。 | `_num`、`_wheel_dir` |
| `hsai/advisor.py` | 核心实现文件，承载本页的主要逻辑。 | `board_from_state` |
| `hsai/ai.py` | 核心实现文件，承载本页的主要逻辑。 | `load_config` |
| `hsai/decks.py` | 核心实现文件，承载本页的主要逻辑。 | `SavedDeck` |
| `hsai/model_units.py` | 核心实现文件，承载本页的主要逻辑。 | `Unit` |
| `hsai/infer.py` | 核心实现文件，承载本页的主要逻辑。 | `DeckPredictor` |

## 未决问题

- 「hsai/tag_rules.py」 的运行时行为需要结合日志或实际执行确认。
- 「hsai/tag_rules.py」 缺少对应测试，边界行为需要人工确认。
- 「hsai/advisor.py」 的调用方分布尚未完全确认。