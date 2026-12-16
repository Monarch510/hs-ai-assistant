# 代码地图（CODE_MAP）

> **本文件记什么**
>
> - 这里只记 CodeMap 插件**生成不出来**的项目硬知识：门面与拆模块约定、拆模块不变量、改代码时容易踩的坑、数据文件表。
> - 机械事实（源文件清单、分层导航、符号定义在哪一行、带行号引用）交给 CodeMap 插件：左侧栏「代码地图」面板，或 `codemap_search` / `codemap_read`；产物在 `.dsh/codemap/`（本地生成，不入库）。
> - 新增 / 删除 / 移动 / 改名源文件或改变职责、依赖方向时：跑一次 `codemap_generate` 刷新插件地图，并同步核对本文件的门面表与不变量。
> - 来源日期：2026-12-07。

---

## 1. 门面 + 子模块

以下 9 个是**门面**：函数按职责拆进同名前缀子模块，门面把符号原样 re-export，import 面不变、测试不改。

| 门面 | 职责 | 实现在子模块 |
|---|---|---|
| `model.py` | 局面模型 + 卡牌效果解释 | `model_effects` / `model_units` / `model_eval` / `card_score` |
| `policy.py` | 动作枚举、评分、斩杀、抢血、发现/抉择 | `policy_consts` / `policy_threat` / `policy_actions` / `policy_lethal` / `policy_race` / `policy_choice` / `policy_plan` |
| `state.py` | 事件 → 对局状态 | `state_types` / `state_parse` / `state_bind` / `state_view` |
| `advisor.py` | 组装快照 | `advisor_config` / `advisor_board_helpers` / `advisor_deck` / `advisor_advice`（`board_from_state` 本体仍留在门面） |
| `ui.py` | 悬浮窗 | `ui_theme` / `ui_text` / `ui_state` / `ui_ai` / `ui_review` / `ui_widgets` / `ui_render` |
| `meta.py` | 卡组原型库（一个原型一个文件） | `meta_types` / `meta_naming` / `meta_import`（现在只做外部卡组表导入，聚类链路已删；**例外**：`meta_box` 不由门面 re-export，`cli_meta.py` 直接 import 它） |
| `learn.py` | 权重自对弈优化 | `learn_weights` / `learn_optimize` |
| `infer.py` | 对手卡组预判 | `infer_types`（`DeckPredictor` 本体留在门面） |
| `cli.py` | 命令行入口 | `cli_boot` + `cli_*` 各命令（`main` 的 argparse 装配留在门面） |

`tags.py` 与 `tags_ai.py` **不算**门面：`tags_ai` 是同前缀的兄弟模块，`tags.py` 里没有一句 `from .tags_ai import`，两边各是各的入口。

**规则：改哪一块去对应子模块，别在门面加实现。**

---

## 2. 三条拆模块不变量（破了不报错，只是行为悄悄不对）

1. **可写模块全局必须留在门面**：`model._EFFECT_TABLE` / `effect_table()` / `_DB` / `set_card_db()`、`state._EFFECT_CACHE`、`advisor._PASSIVE_RULE`，以及 `ui` 上的 `STATE_PATH` / `LAST_REVIEW_JSON`（`tests/_ui_support.py` 赋值）与 `ADVICE_LOG_JSONL`（测试 `mock.patch` 改道）。子模块读它们要在函数内部 `from . import <门面>` 回查，**不能 import 时拷值**。
2. **门面要 re-export，不能在门面里再定义一份**：`tests/test_audit_fixes_engine.py` 的 `UiFacadeSingleSourceTest` 用 `is` 断言 `ui._load_state is ui_state._load_state`（`ui.hud_row` 同理），门面里重复实现同名函数就红。原先两条源码切片 / 计数断言（`test_advisor_board.py` 的 `src.index("def board_from_state")`、`test_state_reset.py` 数 `elif kind == "block_start"`）已在第 5b 批换成行为断言，`board_from_state` 的位置不再由测试钉住，但源码里仍物理留在 `advisor.py`。
3. **依赖方向单向**：`model → {state, policy} → advisor`；policy 内部 `consts/threat → actions → lethal/race → choice → plan`。**别反向 import 门面**。

---

## 3. 关键约束 / 坑指引

- **只用标准库**，不引入第三方依赖，`urllib` 就是 HTTP 客户端。
- **只读日志，不注入输入**：不改客户端、不发按键、不读内存。
- **API Key** 优先读环境变量 `HSAI_API_KEY`，也接受 `data/ai.json` 的 `api_key`（该文件不入库）；程序不把 key 写进文件。
- **`data/` 整目录忽略，只放行 `effects.json`**（`.gitignore`: `data/*` + `!data/effects.json`）；提交前 `git status` 里不应有 `data/` 产物。
- **中文注释与界面文案**，与现有风格一致（短句、说「为什么」不说「做了什么」）。
- **不可控的东西降级处理**：读不到就显示「未知」，不要猜一个数字。
- **改卡牌效果要同时改四处**：`Effect` 数据类、`parse_effect` 的赋值、`apply_effect` 的结算、`known` 的判断条件（漏了就一直显示「未建模」）；`evaluate()` 读的每个权重键都必须在 `DEFAULT_WEIGHTS` 里。
- **斩杀估算必须和 `apply_action` 同一口径**：场上法伤、英雄自身攻击、武器风怒/耐久、英雄技能、无法攻击英雄约束；改一处先 grep 另一处（`max_face_damage` / `apply_action` / `model.apply_effect`）。
- **`board_from_state` 里区分「读到 0」和「读不到」用 `is None`**：`x or 默认值` 会把合法的 0（疲劳、风怒耐久）当未知。
- 详细坑见 [docs/PITFALLS.md](PITFALLS.md)：**按关键字查（`grep` / `Select-String`），别整篇读**。

---

## 4. 测试与命令速查

```powershell
python -m hsai ui                  # 悬浮窗（demo 用 ui --demo；环境检查用 ui --check）
python -m hsai replay <日志>        # 离线解析，输出快照 JSON
python tests\run_tests.py  # 全量测试（--fast 跳过界面层；分组见 --list）
```

- **全量测试很慢，跑之前先问用户**；默认只跑改动相关的测试模块，相关测试全绿是硬条件。
- `tests/fixtures/` 三份日志：`sample_game.log`（构造）、`real_client_excerpt.log`（真实片段）、`secret_zone_excerpt.log`。
- 无 tkinter 时 `tests/_ui_support.py` 装控件替身，验的是渲染路径不抛异常，不是像素。
- CI（GitHub Actions）在 **Python 3.10 + 3.12** 跑全量，lint（ruff）只报不拦。
- 更多命令见 [README.md](../README.md)。

---

## 5. 数据文件表

除 `data/effects.json` 外，`data/` 全是运行产物，整目录不入库；路径统一在 `hsai/paths.py`。

| 文件 | 谁写 / 谁读 | 内容 |
|---|---|---|
| `cards_zhCN.json` | `cards.py` | 卡牌库缓存（首次下载） |
| `effects.json` | 人维护，`model.py` 读 | 效果正则规则表，**唯一入库**的 data 文件 |
| `meta/<id>.json` | `meta.py` | 卡组原型，一原型一文件，`cards` 带名称/费用/张数按费用升序 |
| `decks/<id>.json` | `decks.py` | 自己的卡组，一套一文件（`mine_`/`log_` 前缀）；`cards` 是重复若干次的牌 id |
| `games.jsonl` | `review.py` | 对局记录 |
| `lessons.jsonl` | `ai.py` / `memory.py` | 教训（局末复盘已移到 DSH 侧，本地不再写入） |
| `cases.jsonl` | `memory.py` | 可检索历史案例 |
| `advice_tuning.jsonl` | `memory.py` / `cli_stats.py` | AI 参数建议 + 已应用水位 |
| `window.json` | `ui.py` | 两窗摆位、透明度、字号、折叠状态 |
| `ai.json` | `ai.py` | AI 配置，可能含 key，**绝不入库** |
| `hsai.log` | `logutil.py` | 诊断日志，出问题先看这里；超 1 MB 自动截断 |

---

## 6. 相关文档

- CodeMap 插件生成的带行号代码地图：左侧栏「代码地图」面板；`codemap_search` / `codemap_read`；产物 `.dsh/codemap/`（本地生成，不入库）
- [docs/AGENTS.md](AGENTS.md) — 项目约定、AI 复盘的两条产出路径
- [README.md](../README.md) — 项目背景、数据流、命令、数据文件表
- [docs/CONVENTIONS.md](CONVENTIONS.md) — 项目额外硬约束
- [docs/PITFALLS.md](PITFALLS.md) — 踩过的坑，按关键字查
- ADR：
  - [0001 单卡价值用四基准向量表示，不压成单一点数](adr/0001-four-axis-card-value.md)
  - [0002 时间是贡献的属性，不是第五个分值分量](adr/0002-time-as-contribution-attribute.md)
  - [0003 停掉本地 AI 局末复盘，复盘材料改由 DSH 总结](adr/0003-remove-local-ai-review.md)
  - [0004 局末复盘走「运行时落盘 + 规则能判死的判断」](adr/0004-review-pipeline.md)
  - [0005 剪贴板改成「复盘工作单」，删掉 👎 回合](adr/0005-clipboard-work-order.md)
  - [0006 卡组特征权重 + 手写卡组计划](adr/0006-deck-specific-weights.md)
  - [0007 卡组一句话打法概要](adr/0007-deck-strategy-summary.md)
