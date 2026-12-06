# ADR 0004：局末复盘走「运行时落盘 + 规则能判死的判断」

## 状态

已采纳（2026-12-06）

## 背景

原有的 `review.summarize` 只有两条事实规则（漏斩、手牌溢出），回答不了
「起手留牌对不对、为什么没按建议打、发现三选一选得对不对」。做完整局复盘时，
`Power.log` 当然能事后解析，但实时 watcher 正在读同一个文件，复盘再读会和它抢；
而且复盘要的是「当时引擎说了什么」，那只有运行时知道。

## 决定

1. **数据在运行时落盘**：`state` 记起手牌、最终保留、我方实际动作、发现选中；
   `advisor` 每回合把这些填进 `TurnRecord`，局末写进 `last_review.json` 的
   `turn_details` 与 `mulligan`。复盘不再读 `Power.log`。
2. **只做规则能判死的判断**：漏斩、手牌溢出、空过回合、英雄技能打「剩余血量 > 伤害」
   的随从、留牌偏差（用存下的起手牌与预测重跑 `mulligan.advise` 对比）。
   逐回合「建议 vs 实际」和发现三选一只摆事实、标「待判」——样本是 1，
   拿单局操作反推权重就是拟合噪声。
3. **引擎缺陷与打法教训分开写**：前者是可直接改的代码条目，后者是给人的。

## 影响

- `state.GameState` 新增 `mulligan` / `choice_picks` / `turn_hero_targets`；replay 输出不变。
- `last_review.json` 新增 `turn_details` / `mulligan`；`turns` 仍是 int（`ui_review` 依赖）。
- 顺手修一个引擎缺陷：`policy_plan` 给带 `discover` 的牌补「进手补偿」，
  避免资源牌因为「打出去手牌 -1」被英雄技能压过（`evaluate` 按打完后的手牌数计分）。
