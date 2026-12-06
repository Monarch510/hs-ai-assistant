# ADR 0006：卡组特征权重 + 手写卡组计划

## 状态

已采纳（2026-12-06）

## 背景

一次真实误判：魔网法 3 费，手里有 诺甘农的圆盘（BE_250，2 费）和 秘魔刃豹（MEND_506，2 费），
引擎选秘魔刃豹（gain 7.31）。正确打法是先下圆盘——它把牌库法术移顶，之后每次选
「翻转圆盘」从牌底抽随从，从而摸到制胜牌 米尔牢斯·法力风暴（JAIL_122，5 费）。
圆盘原文完全没提米尔牢斯，读文本连不起这条线，所以计划只能手写。

单卡评分只看本回合的边际收益：圆盘当回合站一个 2/3，秘魔刃豹也能站场并多一条资源线，
于是后者略高。缺的不是某张牌的分，而是「这套牌在跨回合上要干什么」。

## 决定

1. **卡组特征 → 全局权重乘数**：`model_eval.deck_multipliers` 从 30 张牌统计
   低费比例、法术比例、平均费用、随从比例，给出保守乘数（每项 clamp 到 [0.5, 2.5]），
   `deck_weights` 叠到 `DEFAULT_WEIGHTS`/已存权重上。只作用于我方，开局
   `_reload_deck` 时算一次并冻结，局内不随抽牌变。
2. **手写卡组计划**：卡组 JSON 里的 `plan`（`key` 关键牌 / `enablers` 铺垫牌 / `bonus`）
   在关键牌不在手也不在场时，给铺垫牌加固定分（默认 9.0，约等于一个 2/3 的场面分
   7.31 加上打空手牌的损失）。`policy_plan._plan_bonus` 在主路线和备选路线共用，
   且加在「没收益就跳过」的门之前，否则 0 分的铺垫牌根本进不了候选。
3. **写卡组不覆盖手写字段**：`cli_deck._write_deck` 先读旧文件再 `update`，
   `deck mine` 只改命令行管得到的字段，`plan` 保留。

## 影响

- `hsai/model_eval.py` 新增 `deck_multipliers` / `deck_weights`，门面 `hsai/model.py` 导出；
  `evaluate` 不动，不传乘数时行为不变（回归测试的 GOLDEN gain 仍为 7.31）。
- `policy_plan.plan_turn` 新增关键字参数 `plan`（默认 None），既有调用不改；
  `advisor` 在 `_reload_deck` 里读卡组计划并套乘数。
- 卡组文件格式多一个可选 `plan` 字段；旧文件没有时按空计划处理。
- `data/effects.json` 不动：这是排序偏好，不是卡牌结算规则。

## 验收

- `tests/test_deck_profile.py`：乘数规则、clamp、关键牌在手/铺垫牌不在列表时退化，
  以及 `_write_deck` 保留 `plan`。
- `tests/test_plan_card_value.py`（GOLDEN 7.31）、`tests/test_policy_discover_bonus.py`、
  `tests/test_policy_rules.py`、`tests/test_review_pipeline.py`、
  `tests/test_advisor_board.py`、`tests/test_tag_advisor.py` 仍绿。
