# 把 card_score 接入留牌 / 发现 / 出牌建议

用户要求（m00349）：「接入留牌和发现 以及出牌建议」。
前置：阶段一 `hsai/card_score.py` 已实现并全量验收（四基准向量 + 贡献清单 + 费用效率 + 局势综合分 `context_score`）。
用户拍板（m00561）：「默认开启吧 可以调用」——新信号默认生效，且能被学习/AI 调节。

## 原则：并存叠加，不替换；默认开在装配层

三套现有评分各有精确数值测试钉死（GOLDEN gain=7.31、留牌 EXPECTED_A/B、发现 fast==slow），**不动它们的既有公式与默认签名**。新信号 `card_power_scale` 叠加在明确位置：

- **底层纯函数签名保持 `card_power_scale=0.0`**：保护精确测试锚值（传默认时行为逐字节不变）。
- **开启放在生产装配层**：`advisor.py`（留牌主链路 / 出牌 `_advice`）与 `ui_ai.py`（发现调用）默认传非 0，运行时真实生效。
- **可调**：独立旋钮 `card_power_scale` 进 `ai._TUNABLE`；`cmd_tunings` 加第三条归类写回 `data/card_power.json`，不与 `model.DEFAULT_WEIGHTS`（被 `test_effects_model.py:238-241` 钉死恰好 7 键）或 `tag_weights.json` 混在一起。
- 坏了一处不串到别处：三个消费点各自独立传参，互不影响。

`card_power.json` 格式：`{"weights": {"card_power_scale": 1.0}, "note": "..."}`，路径由 `hsai/paths.py` 的 `CARD_POWER_JSON` 统一给出（`data/` 整目录已 gitignore）。缺省/坏文件走 `advisor_config._load_json` 降级为空，再用默认值。

## 接入点一：留牌 `hsai/mulligan.py`

`advise()`(:130) 流程：费用曲线 → 对位/通用加成 → 重复惩罚 → 动态标签加成（:227-233，仅 `sit is not None`）→ clamp/阈值（:235-236，60 分留）→ 理由前 3 句。

- 加 kwarg `card_power_scale: float = 0.0`；在 :233 之后插一段，**门控 `sit is not None`**：无 situation 分支（cli / sim）逐字节不变，`test_tag_mulligan.py:60` 的 EXPECTED_A/B 才不破。
- 信号用 `context_score(card, sit)`（sit.phase 此时已是 `mulligan`，tag_weights 只保留对位取向），乘 `card_power_scale` 后并入 bonus，同样吃 ±MULLIGAN_BONUS_CAP 的钳制。
- `advisor.py:347` 主链路已在传 situation，装配层传 `self.card_power_scale`（默认非 0）自动生效；`cli_mulligan.py` / `sim/engine.py` 不受影响。

风险点：`test_tag_mulligan.py:100-180`（situation 分支精确分）、`test_tag_scales.py:81-104`（CAP 精确等式）、`test_mulligan_threshold.py`、`test_advice.py:77-82`。

## 接入点二：发现/抉择 `hsai/policy_choice.py`

`score_choice()`(:32-131) 六层：可打性 → tripled → 解场/硬解/过牌/回血/召唤/加费/buff → 身材 → 卡组主题 → 法伤/手牌组合 → opp_fast。

- **不在 `score_choice` 内调 `score_card(card)`**：一是会重复 `parse_effect`，二是上层会传 `Effect(known=False)` 的合成牌，卡牌真效果会被错误加分（破 `test_policy_rules.py:181` fast==slow）。
- 加 kwarg `card_power_scale: float = 0.0`；`score_choice` 内叠加 `card_value * card_power_scale`，理由 append 放最后（保 `reasons[:3]` 不挤掉既有首句）。
- 上层 `pick_choice()`(:179-218) 加 kwarg `card_power_scale: float = 0.0`，在 :210-213 调 `score_choice` 处把已解析的 `card` 算 `card_value = scalar(effect_strength(card))` 传入；克苏恩走 `_cthun_choice` 不打分(:197-202)、认不出牌 -9.0(:207-209) 保持。
- 装配层 `ui_ai.py:97-101` 传 `self.card_power_scale`（默认非 0）；它只消费 idx/why/gap，不显示分数，无需改 UI。

风险点：`test_policy_rules.py:166-181`、`test_audit_fixes_engine.py:112-124`、`test_cthun_skills.py:69-76`、`test_audit_round12_ui.py:189-225`（mock 检查 kwargs，未 assert_called_with 全量）。

## 接入点三：出牌建议 `hsai/policy_plan.py`

`plan_turn()`(:75-87) → raw=score-evaluate(:130) → gain=raw+PRIORITY_BONUS+`_tag_bonus`(:134)+抽牌加成(:135-140)。`_tag_bonus()`(:51-73) 在 `tag_weights is None or action.kind != "play"` 时返回 0(:64)，逐标签求和(:70)。

- 加 kwarg `card_power_scale: float = 0.0`；`_tag_bonus` 加同名 kwarg，在 `tag_weights is not None` 分支里叠加 `scalar(effect_strength(card)) * card_power_scale`。`scalar` 不依赖 Situation。
- `plan_turn` 主循环(:134)、备选起点(:217)、递归(:218-219) 三处透传；`advisor._advice`(:527-535) 装配层传 `self.card_power_scale`（默认非 0）。
- **双重计权警告**：`_tag_bonus` 已逐标签加权，`card_score` 内 `_AXIS_TAGS` 又聚合同一批标签。新信号只用 `scalar`（四基准等权合成），**不**用 `context_score`，避免第二次用 tag_weights 加权。
- 斩杀 gain=999(:99-114)、`advice_lines()`(:240-274)、`_score_from_gain()`(:276-279) 不改。

风险点：`test_tag_policy.py` GOLDEN(:18-52)、:79-81 tag 分差精确等式、:113-124 权重翻转、:126-132 斩杀 999；`test_advice.py:242-245` title 顺序；`test_tag_advisor.py:68-75` mock kwargs；`test_tag_scales.py:146-167` play_scale 透传。

## 可调：`ai` / `cmd_tunings` / 配置

- `ai._tunable_params()` 已含 `DEFAULT_AXIS_WEIGHTS` 的键（场面/资源/伤害/治疗）与 TAG_ORDER；再加 `"card_power_scale"` 一个旋钮名，AI 才能在 review 的 tunings 里提出它。
- `cmd_tunings` 归类新增第三支：`param == "card_power_scale" → card_power_updates`，`--apply` 时读 `CARD_POWER_JSON`、从当前值出发、±0.15 单步、备份 `.bak`，只改该键（不动 policy/tag 权重）。
- `Advisor.__init__` 读 `CARD_POWER_JSON` 的 `weights.card_power_scale`（`_positive_scale` 回退默认非 0）；`ui_ai` 通过 `self.card_power_scale` 取同一个值（AiWorkers 挂在 Advisor 上）。

## 验证

1. 基线：`python -m unittest discover -s tests` → 998 tests OK。
2. 先写三个新测试文件（红灯）：`test_mulligan_card_value.py` / `test_choice_card_value.py` / `test_plan_card_value.py`，各钉「旋钮=0 逐字节不变」「旋钮>0 方向正确」「装配层默认开」。
3. 改后：目标测试绿 → 全量绿（998 + 新增），用例数一致。
4. 运行时默认：`card_power_scale` 非 0 由装配层生效；纯函数默认 0 只服务测试与库调用。

## 影响范围

- 改：`hsai/mulligan.py`、`hsai/policy_choice.py`、`hsai/policy_plan.py`、`hsai/advisor.py`、`hsai/ui_ai.py`、`hsai/ai.py`、`hsai/cli_stats.py`、`hsai/paths.py`、三个新测试。
- 不改：`hsai/model_eval.py`、`hsai/model.py`、`hsai/card_score.py`（阶段一已定稿）、`data/effects.json`、三处现有公式本体。
