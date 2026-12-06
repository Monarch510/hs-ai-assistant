# DSH 剪贴板：一份复盘工作单

## 背景

复盘窗的「去 DSH 处理」以前把三段互相打架的指令拼进剪贴板：
`review.render_material`（「请总结这局的打法教训」）、`effects_pending.build_prompt`
（「请在 effects.json 补正则…跑全量测试…」）、`feedback.build_dsh_prompt`
（「请对照建议改 policy…跑全量测试…」）。三段各有各的任务和验收，DSH 里的 AI
拿到后要自己想「到底先做哪个」。

用户要求把它写成**一份工作单**：固定分区、任务在前、素材在后，读的人按顺序做。

## 方案

`review.render_work_order(rev, rows, cards_db)` 输出：

1. `【任务】`
   - 主任务：写一局复盘，必须回答输在哪、留牌对不对、分歧回合为什么没按建议、
     发现选得对不对、下次怎么改。
   - 条件动作：待补牌直接补解析规则（`parse_effect` 文本规则优先）+ 用例；
     其余问题先判断、规则明确才改，`model_effects.py` 的解析规则改动必须带测试。
   - 验收：改动相关的测试全绿；`discover -s tests` 全量跑前先问人
     （项目约定，别自作主张跑十分钟）。
2. `【素材一】本局事实`：对局头（ts / 职业 / 胜负 / 回合 / 先后手）、血量走势、
   留牌（起手 / 保留 / 换掉 / 引擎建议）、规则判出的事实（空过、技能浪费、留牌偏差）、
   发现三选一（选项 / 选中）。逐回合建议 vs 实际不内联，末尾给指针：
   `明细：data/games.jsonl 找 ts=… 那条；同条 turns 里有每回合 actions/discovers/hero_targets`。
3. `【素材二】待补牌`：每张一行 `- id ｜ 名字 ｜ 费用 ｜ 类型（职业）`，
   下一行内联 `卡面：…`（按名字回查卡库，查不到写「卡库无此条」）——
   待补牌本身就是机械活，卡面直接给，别让 DSH 再查一遍。
4. `【自检】`：待补牌是否都补了规则、是否加了用例、相关测试是否跑过。

空复盘 + 空待补牌时不输出任何内容（按钮也不显示）。`turns` 仍保持 int，
`ui_review._render_last_review` 依赖它显示「共 N 回合」；逐回合明细只在
`turn_details` 里，并随 `games.jsonl` 持久化（`GameRecord.mulligan` 也进了该文件，
指针不会指向被下一局覆盖的 `last_review.json`）。

同时删掉「👎 回合」功能：按钮、线程、`hsai/feedback.py`、`ADVICE_FEEDBACK_JSONL`
与相关测试全删；历史 `data/advice_feedback.jsonl` 留在盘上不动。

## 影响范围

- `hsai/review.py`：`render_material` → `render_work_order`；`GameRecord.mulligan`。
- `hsai/effects_pending.py`：`build_prompt(rows, cards_db)` 新格式，内联卡面。
- `hsai/ui_review.py`：复制入口改为调 `render_work_order`，删 👎 相关渲染。
- `hsai/ui_ai.py` / `hsai/ui.py` / `hsai/ui_render.py` / `hsai/paths.py`：删 👎 链路。
- `hsai/advisor.py`：`_finish_game` 把 `mulligan` 写进 `games.jsonl`。
- 测试：`test_review_pipeline`、`test_effects_pending`、`test_pending_review_ui`、
  `test_review_display`、`test_render_smoke`、`test_audit_*` 同步改；删
  `test_feedback_store.py`。

不碰解析规则、不自动开 DSH 会话。

## 验证

`python -m unittest discover -s tests` 全绿，用例数按删除的 👎 用例相应减少。
