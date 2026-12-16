# 项目级 AGENTS.md

给在这个仓库里干活的 AI 代理看的项目约定。**通用工作规则（三条死规则、通用约束）在根 [../AGENTS.md](../AGENTS.md)；这里只放本项目的信息，以及它依赖的文件。**

## 先读这些（按需，不必全读）

- 项目背景 / 数据流 / 完整跑法：[../README.md](../README.md)
- 项目硬规则（本仓库特有的约束）：[CONVENTIONS.md](CONVENTIONS.md)
- 踩过的坑：[PITFALLS.md](PITFALLS.md)。改代码前按关键字查（`grep` / `Select-String`），别整篇读。

## 这个项目是什么

炉石传说的本地副驾：读客户端写的 `Power.log`，用一个无边框置顶的 Tkinter 悬浮窗
告诉玩家「对面可能是什么卡组、这回合怎么打、上一局错在哪」。

**引擎做决策**。未建模的牌**只记录**（写 `data/hsai.log`），
不自动调 AI 补规则、不在运行时改 `data/effects.json` —— 解析规则一改就查不到是哪局
哪条改的，而且会静默影响斩杀估算。要补规则由人看过复盘后手动加。
局末复盘材料由「去 DSH 处理」按钮复制进剪贴板，交给 DSH 里的 AI 总结；本地不再调 AI 复盘。
逐回合的 AI 建议默认关闭。

## 跑起来

```powershell
python -m hsai ui              # 悬浮窗（双击 启动AI助手.bat 等价）
python -m hsai ui --demo       # 示例对局，不接游戏
python tests\run_tests.py
python -m hsai replay <日志>    # 离线解析，输出快照 JSON
```

默认只跑**改动相关**的测试模块；`python tests\run_tests.py` 全量很慢，
**跑全量前先问用户**。相关测试全绿仍是改完的验收条件（根 AGENTS.md 死规则 3，以本条为准）。

沙箱三件套：解释器用 DSH 自带那个（PATH 里的 `python` 是 3.8，跑不了 `dataclass(slots=True)`）、
`PYTHONIOENCODING=utf-8`、`TMP` 指到工作区内的 `data\.tmp-test`
（`tests\run_tests.py` 会照这个口径自己补上并建目录，手动设可省）。
改哪层跑哪组：`python tests\run_tests.py --group engine|state|data|learn|cli|ui`。

## 代码地图

项目硬知识（门面与拆模块约定、拆模块不变量、关键约束、数据文件表）在 [CODE_MAP.md](CODE_MAP.md)；
带行号引用的文件清单与分层导航由 CodeMap 插件生成（左侧栏「代码地图」面板，产物 `.dsh/codemap/` 本地生成，不入库）。
新增/删除/移动/改名源文件或改变职责、依赖方向时：跑一次 `codemap_generate` 刷新插件地图，
并同步核对 CODE_MAP.md 里的门面表与不变量。

`model` / `policy` / `state` / `advisor` / `ui` / `meta` / `learn` / `infer` / `cli` 是门面：改哪一块去对应子模块，别在门面加实现。

## 局末复盘（已移到 DSH 侧）

本地不再调 AI 做整局复盘（`ai.review()`、`memory.add_lessons`、`memory.query_lessons`
保留但没有生产调用方，见 [adr/0003-remove-local-ai-review.md](adr/0003-remove-local-ai-review.md)）。
局末点「去 DSH 处理」，剪贴板里是一份复盘工作单：任务与验收 + 本局事实（留牌 /
发现 / 逐回合指针）+ 待补牌（内联卡面），交给 DSH 里的 AI 按顺序处理。

- `data/lessons.jsonl` 不再写入。
- `data/advice_tuning.jsonl` 也不再由本地 AI 写入；`python -m hsai tunings` 仍可读历史数据。

为什么不自动学：AI 每局只看一局，样本是 1；拿它直接改全局权重等于用单局噪声
训练（`review.py` 开头就是这么写的）。真要大幅改权重，走 `hsai learn` 的自对弈，
不靠 AI 一句话。

## 硬规则

1. **只用标准库**。不引入第三方依赖，`urllib` 就是 HTTP 客户端。
2. **只读日志，不注入输入**。不改客户端、不发按键、不读内存。
3. **API Key 优先从环境变量 `HSAI_API_KEY` 读；也接受 `data/ai.json` 里的 `api_key`**（该文件整目录被 `.gitignore` 忽略，绝不入库）。程序不会把 key 写进文件。
4. **`data/` 整目录忽略，只放行 `effects.json`**（`.gitignore` 里 `data/*` + `!data/effects.json`）。
   其余全是运行产物（卡牌缓存、对局记录、教训、权重、建议日志、可能含密钥的 `ai.json`），
   新增文件不用改 `.gitignore` 就自动不入库；提交前看 `git status` 里没有 `data/` 下的产物。
5. 中文注释与界面文案，与现有风格一致（短句、说「为什么」不说「做了什么」）。
6. 不可控的东西降级处理：读不到就显示「未知」，不要猜一个数字。

本仓库额外的硬约束（尚未并入上面 6 条）见 [CONVENTIONS.md](CONVENTIONS.md)。

## 坑（都是真踩过的）

完整清单见 [PITFALLS.md](PITFALLS.md)。改代码前按关键字查（`grep` / `Select-String`），
别整篇读——坑都是真的，但只有相关的那几条才影响当前改动。

## 改卡牌效果时

`parse_effect()` 认不出来时返回 `known=False`，这类牌会被建议引擎降权。
优先在 `parse_effect` 里加**文本规则**（如「消灭所有…随从」「与…等同于本牌费用」），
而不是指望 AI 补正则——AI 写的正则经常太宽或命不中目标牌。

新增字段要同时改三处：`Effect` 数据类、`parse_effect` 的赋值、`apply_effect` 的结算，
以及 `known` 的判断条件（漏了就会一直显示「未建模」）。

## 提交

```powershell
git add -A
git commit -m "一句话说清改了什么、为什么"
git push
```

提交前确认 `git status` 里没有 `data/*.jsonl`、`*.bak`、`ai.json`。
