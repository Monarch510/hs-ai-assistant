---
id: overview
title: "项目概览"
goal: "说明这个仓库解决什么问题、主要由哪些技术组成。"
status: fresh
parent: null
sources:
  - pyproject.toml
  - tools/dsh-hsai-bridge/package.json
  - AGENTS.md
  - AUDIT_REPORT.md
  - CONTEXT.md
  - hsai/__init__.py
  - hsai/__main__.py
  - hsai/advisor.py
  - hsai/advisor_board_helpers.py
  - hsai/advisor_config.py
  - tests/_ui_support.py
  - tests/run_tests.py
  - tests/test_advice.py
  - tests/test_advisor_board.py
  - tests/test_ai_layer.py
  - tools/_audit_hits.py
  - tools/_check_regex.py
  - tools/_diff_effects.py
  - tools/_final_audit.py
  - tools/_probe_effects.py
symbols:
  - board_from_state
  - _view_max_attacks
  - _load_json
  - _tmp_dir
  - _mkdir_open
  - _state
  - _state_with_weapon
  - DecisionParseTest
  - clean
  - parse_with
  - _by_hand_order
  - _attacks_left
generated_at: "2026-12-06T16:57:18.636Z"
source_hash: sha256:83b0ea3ecfa1f527bac5b9053de5393aa0f3c2b9895cc365fd8fc9ba5911e78d
confidence: high
---

# 项目概览



## 这一页回答什么

本页回答：说明这个仓库解决什么问题、主要由哪些技术组成。

本页不覆盖：与「项目概览」无关的实现细节、其他模块的内部逻辑，以及必须运行仓库才能确认的运行时行为。

## 关键结论

- 「pyproject.toml」 是本页涉及的关键文件（角色：config）。（证据：`pyproject.toml:1-46`）
- 「tools/dsh-hsai-bridge/package.json」 是本页涉及的关键文件（角色：config）。（证据：`tools/dsh-hsai-bridge/package.json:1-31`）
- 「AGENTS.md」 中记录了与本页相关的说明。（证据：`AGENTS.md:1-102`）
- 「AUDIT_REPORT.md」 中记录了与本页相关的说明。（证据：`AUDIT_REPORT.md:1-128`）
- 「CONTEXT.md」 中记录了与本页相关的说明。（证据：`CONTEXT.md:1-41`）
- 「hsai/__init__.py」 是本页涉及的关键文件（角色：core）。（证据：`hsai/__init__.py:1-9`）
- 「hsai/__main__.py」 是本页涉及的关键文件（角色：core）。（证据：`hsai/__main__.py:1-3`）
- 「board_from_state」函数定义于 hsai/advisor.py:57-188。（证据：`hsai/advisor.py:57-188`）
- 「_view_max_attacks」函数定义于 hsai/advisor_board_helpers.py:23-28。（证据：`hsai/advisor_board_helpers.py:23-28`）
- 「_load_json」函数定义于 hsai/advisor_config.py:14-19。（证据：`hsai/advisor_config.py:14-19`）
- 「_tmp_dir」函数定义于 tests/_ui_support.py:23-28。（证据：`tests/_ui_support.py:23-28`）
- 「_mkdir_open」函数定义于 tests/run_tests.py:43-46。（证据：`tests/run_tests.py:43-46`）
- 「_by_hand_order」函数定义于 hsai/advisor.py:189-206。（证据：`hsai/advisor.py:189-206`）
- 「_attacks_left」函数定义于 hsai/advisor_board_helpers.py:29-41。（证据：`hsai/advisor_board_helpers.py:29-41`）
- 「_positive_scale」函数定义于 hsai/advisor_config.py:20-20。（证据：`hsai/advisor_config.py:20-20`）
- 「TclError」类定义于 tests/_ui_support.py:29-31。（证据：`tests/_ui_support.py:29-31`）

## 设计意图与实现要点

- 本页聚焦「实现」相关实现：覆盖 12 个源码文件，约 1970 行。`pyproject.toml:1-46`

## 结构与流程

```mermaid
graph TD
  n0["「仓库」"]
  n0 --> n1["「tools」"]
  n0 --> n2["「hsai」"]
  n0 --> n3["「tests」"]
```

## 实现细节

- `pyproject.toml`（config）：构建、依赖或配置相关文件，决定运行与打包方式。。 证据：`pyproject.toml:1-46`
- `tools/dsh-hsai-bridge/package.json`（config）：构建、依赖或配置相关文件，决定运行与打包方式。。 证据：`tools/dsh-hsai-bridge/package.json:1-31`
- `AGENTS.md`（doc）：说明性文档，用于补充背景信息。。 证据：`AGENTS.md:1-102`
- `AUDIT_REPORT.md`（doc）：说明性文档，用于补充背景信息。。 证据：`AUDIT_REPORT.md:1-128`
- `CONTEXT.md`（doc）：说明性文档，用于补充背景信息。。 证据：`CONTEXT.md:1-41`
- `hsai/__init__.py`（core）：核心实现文件，承载本页的主要逻辑。。 证据：`hsai/__init__.py:1-9`
- `hsai/__main__.py`（core）：核心实现文件，承载本页的主要逻辑。。 证据：`hsai/__main__.py:1-3`
- `hsai/advisor.py`（core）：关键符号 `board_from_state`、`_by_hand_order`、`_backfill_mulligan`、`_class_from_seen`、`_turn_extras`、`Advisor`。 证据：`hsai/advisor.py:1-933`
- `hsai/advisor_board_helpers.py`（core）：关键符号 `_view_max_attacks`、`_attacks_left`、`_woke_this_turn`、`_still_dormant`、`_unit_from_view`、`_unknown_cards`。 证据：`hsai/advisor_board_helpers.py:1-98`
- `hsai/advisor_config.py`（core）：关键符号 `_load_json`、`_positive_scale`。 证据：`hsai/advisor_config.py:1-29`
- `tests/_ui_support.py`（test）：关键符号 `_tmp_dir`、`TclError`、`_Base`、`__init__`、`clipboard_clear`、`clipboard_append`。 证据：`tests/_ui_support.py:1-381`
- `tests/run_tests.py`（test）：关键符号 `_mkdir_open`、`_imports`、`test_modules`、`classify`、`main`。 证据：`tests/run_tests.py:1-169`

## 源码索引

| 文件 | 作用 | 关键符号 |
| --- | --- | --- |
| `pyproject.toml` | 构建、依赖或配置相关文件，决定运行与打包方式。 | - |
| `tools/dsh-hsai-bridge/package.json` | 构建、依赖或配置相关文件，决定运行与打包方式。 | - |
| `AGENTS.md` | 说明性文档，用于补充背景信息。 | - |
| `AUDIT_REPORT.md` | 说明性文档，用于补充背景信息。 | - |
| `CONTEXT.md` | 说明性文档，用于补充背景信息。 | - |
| `hsai/__init__.py` | 核心实现文件，承载本页的主要逻辑。 | - |
| `hsai/__main__.py` | 核心实现文件，承载本页的主要逻辑。 | - |
| `hsai/advisor.py` | 核心实现文件，承载本页的主要逻辑。 | `board_from_state`、`_by_hand_order` |
| `hsai/advisor_board_helpers.py` | 核心实现文件，承载本页的主要逻辑。 | `_view_max_attacks`、`_attacks_left` |
| `hsai/advisor_config.py` | 核心实现文件，承载本页的主要逻辑。 | `_load_json`、`_positive_scale` |
| `tests/_ui_support.py` | 测试文件，用于验证行为与边界条件。 | `_tmp_dir`、`TclError` |
| `tests/run_tests.py` | 测试文件，用于验证行为与边界条件。 | `_mkdir_open` |

## 未决问题

- 「pyproject.toml」 的运行时行为需要结合日志或实际执行确认。
- 「pyproject.toml」 缺少对应测试，边界行为需要人工确认。
- 「AGENTS.md」 只提供概述，具体细节需要回到源码确认。