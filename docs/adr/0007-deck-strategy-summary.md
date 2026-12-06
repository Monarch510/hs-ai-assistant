# 0007 卡组一句话打法概要

## 背景

用户要「针对我现有的卡组，补充一句话打法概要」。概要由 DSH 里的 AI 看过卡组后写，
存进卡组文件，界面读取展示。

## 现状

- 卡组来源两条：客户端 `Decks.log` 自动认（`decks.load_queued` / `best_match`），
  或 `data/our_deck.json` 手动登记。
- `data/our_deck.json` 当前不存在，实际走的是自动认牌。
- 牌库窗标题只写「牌库剩余 · N 张」，没有任何卡组层面的说明。

## 方案

1. **数据**：`data/our_deck.json` 允许一个手写字段 `summary`（一句话，建议 ≤40 字）。
   不新增文件，`data/` 整目录已忽略，`_write_deck` 写入时会与旧字段合并，不会冲掉。
2. **读**：`advisor._reload_deck()` 读 `summary` 存成 `self.deck_summary`；
   `_deck_context()` 在摘要非空时给结果加 `"summary"` 键，空则不加，保持老快照形状。
3. **展示**：`ui_render._render_deck()` 在标题下方、牌库明细上方加一行弱化小字
   「打法：<summary>」，`wraplength = deck_width - 20`，随内容高度撑开右窗。
4. **写入**：本任务不加 CLI。DSH 的 AI 直接把 `summary` 合并进 `data/our_deck.json`。
5. 自动认牌与手动登记都生效：摘要只认 `our_deck.json`，不区分 `source`；
   当前只有一套牌，按单卡组假设处理。

## 影响范围

- `hsai/advisor.py`：`_reload_deck`、`_deck_context`
- `hsai/ui_render.py`：`_render_deck`
- 测试：新增 `tests/test_deck_summary.py`；
  回归 `tests/test_overlay_revamp.py`、`tests/test_audit_round4_contracts.py`、
  `tests/test_deck_tooltip.py`
- 不动快照顶层键（contracts 测试的 `assertNotIn("source", snap)` 是顶层，与此无关）

## 验收

- 无 `summary`：快照 `deck` 里没有 `summary` 键，界面与现在完全一致。
- 有 `summary`：快照 `deck["summary"]` 等于文本；牌库窗标题下出现「打法：…」。
- `python tests/run_tests.py test_deck_summary test_overlay_revamp test_audit_round4_contracts test_deck_tooltip` 全绿。
- 不跑全量（按 AGENTS.md：全量前先问用户）。

## 已知局限

- 单卡组假设：换卡组要改写 `summary`，不做按卡组名匹配。
- 自动认牌失败时 `_deck_context` 返回 `{}`，摘要也就不显示。
