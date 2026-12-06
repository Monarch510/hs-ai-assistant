# 0005 剪贴板改成「复盘工作单」，删掉 👎 回合

## 背景

「去 DSH 处理」原先把三段互相打架的指令拼在一起：`review.render_material()`
（请总结打法教训）、`effects_pending.build_prompt()`（请补正则、跑全量测试）、
`feedback.build_dsh_prompt()`（请对照建议改 policy）。三段各自都是「请…」，
粘给 DSH 里的 AI 后，它要自己判断先做哪件；而且「跑全量测试」与
`docs/AGENTS.md`「全量很慢、跑前先问用户」冲突。

用户同时认为 👎 回合是多余的一层：复盘只要「建议 vs 实际」的对照，
不需要人工标「我不赞同哪个回合」。

## 需求（用户已确认）

1. 剪贴板是**给 DSH 里 AI 的工作单**，一份、固定分区，不是三段并列。
2. 默认交付物：先写复盘，再看要不要改代码。待补牌是机械活，直接补；
   复盘里判死的引擎缺陷，能落成明确规则的才改，判断不了的只记录。
3. **删掉 👎 全链路**：前端按钮、`_disagree_turns`、`_ai_review_worker`、
   `_feedback_worker`、`hsai/feedback.py`、`ADVICE_FEEDBACK_JSONL`、相关测试。
   历史 `data/advice_feedback.jsonl` 留在盘上，不删。
4. 剪贴板保留「建议 vs 实际」的对照，但**逐回合只给指针**，明细读
   `data/games.jsonl`。
5. 指针必须永远有效：`mulligan` 也写进 `games.jsonl`（不只 `last_review.json`）。
6. 待补牌内联卡面（按名字回查卡库），AI 不用先查库。

## 方案

- `hsai/review.py`：新增 `render_work_order(rev, rows, games_path)`，输出
  `【任务】/【素材一】本局事实/【素材二】待补牌/【自检】` 四段；一屏索引
  （对局头、血量走势、留牌、规则判出的事实、发现、待判回合、明细指针）。
- `hsai/effects_pending.py`：`build_prompt` 不再自带任务说明，只保留素材；
  卡面由调用方按名字回查卡库补全。保留函数给 CLI 用。
- `hsai/ui_review.py`：`_copy_dsh_prompt(rows)` 改调 `render_work_order`；
  `_render_pending_line` 去掉 cases 计数与 👎 展示。
- `hsai/advisor.py`：`_finish_game` 把 `mulligan` 写进 `games.jsonl` 那一条。
- 删 `hsai/feedback.py`、`hsai/paths.py::ADVICE_FEEDBACK_JSONL`、
  `hsai/ui.py` 的三个 👎 字段、`hsai/ui_ai.py` 两个 worker 与 `_build_cases`、
  `hsai/ui_render.py` 的 `_disagree_button/_toggle_disagree`。
- `docs/dsh-clipboard-prompt.md` 重写为新契约；`docs/AGENTS.md` 的 👎 字样同步删。

## 影响范围

- 生产：`review.py`、`effects_pending.py`、`ui_review.py`、`ui.py`、`ui_ai.py`、
  `ui_render.py`、`advisor.py`、`paths.py`。
- 测试：删 `test_feedback_store.py`；改 `test_pending_review_ui.py`、
  `test_audit_round12_ui.py`、`test_audit_round4_ui.py`、`test_audit_round5_data.py`、
  `test_render_smoke.py`、`test_review_display.py`、`tests/_ui_support.py`、
  `tests/run_tests.py`；新增 `test_review_work_order.py`。
- 数据：`data/games.jsonl` 每条多一个 `mulligan` 键；旧条目没有，读侧按缺省处理。

## 验收

- 相关模块测试全绿；全量测试按约定先问用户。
- 手工：局末点「去 DSH 处理」，剪贴板只有一个【任务】，且含本局事实、待补牌卡面、
  指向 `data/games.jsonl` 的 ts；页面不再有 👎。
