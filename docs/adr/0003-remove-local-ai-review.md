# 0003 停掉本地 AI 局末复盘，复盘材料改由 DSH 总结

## 背景

局末 `ai.review()` 每局调一次 AI，产出 lessons（`data/lessons.jsonl`，只回流下一次
prompt）和 tunings（`data/advice_tuning.jsonl`，需人工 `--apply`）。用户认为本地模型
的教训质量不够，决定改用 DSH 里的模型来总结。

## 需求（用户已确认）

1. **停掉本地 AI 局末复盘**：不再调 `ai.review()`；`lessons.jsonl` /
   `advice_tuning.jsonl` 都不再由本地 AI 新增。
2. **复盘材料交给 DSH**：把「对局摘要 + 机器复盘 findings + 引擎 issues」加进
   复盘窗的「去 DSH 处理」剪贴板。
3. **去掉教训读侧并清空历史**：`build_decision_prompt()` 不再注入历史 lessons；
   `data/lessons.jsonl` 清空。

范围外（本次不动）：👎 回合的 `feedback.feedback()`（写 `advice_feedback.jsonl`）
不属于 `ai.review()`，保留；它的原始案例本来就会进 DSH 剪贴板。

## 方案

- `hsai/ui_ai.py::_ai_review_worker` 去掉 `ai.review()` 调用、`_ai_lessons` 写回、
  `add_lessons` / `add_tunings` 落盘；只保留「把 👎 回合快照交给 `_feedback_worker`」。
  方法名保留（测试与线程目标引用它），docstring 说明职责已变。
- `hsai/ui.py` 删 `_ai_lessons` 字段与按局清零（不再有教训可显示）。
- `hsai/ui_review.py` 删 `_ai_lessons` 展示块；新增 `_review_material()`，把
  `last_review` 拼成「本局复盘材料」段；`_copy_dsh_prompt` 与
  `_render_pending_line` 纳入该段（有复盘材料时按钮始终可用）。
- `hsai/ai.py::build_decision_prompt` 删 lessons 注入（保留案例检索）。
- 清空 `data/lessons.jsonl`。
- 保留但标记为「暂无生产调用方」：`ai.review` / `ai.parse_review` /
  `memory.add_lessons` / `memory.query_lessons`（有测试覆盖，按 AGENTS.md
  「没用的旧代码说出来但别顺手删」）。如需彻底删除再单独做。

## 影响范围

- 生产：`hsai/ui_ai.py`、`hsai/ui.py`、`hsai/ui_review.py`、`hsai/ai.py`；
  数据 `data/lessons.jsonl`（清空）。
- 测试：`test_ai_layer.py`（lessons 注入用例改为断言不注入）、
  `test_audit_fixes_round7.py`（summary 用例改为断言不调 review）、
  `test_audit_round4_ui.py`（重试用例改为断言不调 review / 不写 lessons）、
  `test_pending_review_ui.py`（无待补无 👎 时按钮仍显示，因有本局复盘材料）。
  `test_audit_round12_ui.py`、`test_audit_fixes_round3.py`、`test_review_display.py`、
  `test_render_smoke.py` 预期不变。

## 验收

- `python -m unittest discover -s tests` 全绿。
- 手工：局末点「去 DSH 处理」，剪贴板含「本局复盘材料」段；不再写新的 lessons/tunings。
