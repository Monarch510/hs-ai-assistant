# 对战信息改成竖列表 + 左窗调窄

用户要求：左侧列表宽度弄窄；双方信息改成竖列表——表头「空 / 我方 / 对方」，下面依次「血量 / 护甲 / 手牌数 / 牌库数 / 场攻」。
用户确认：宽 220px；奥秘/武器/任务/持续法术/对手预判保留为表格下方附加行；表头第一格留空。

## 方案

1. `hsai/ui_theme.py`：`DEFAULT_WIDTH` 260 → 220；`LAYOUT_VERSION` 12 → 13。
   升版本是必须的：老 `window.json` 存了 `w=260` 且 `layout=12`，不升就会被旧宽度覆盖，调窄对用户不生效。位置 `x/y` 照旧保留（ui.py:74 同 layout 才读 w）。
2. `hsai/ui_text.py`：
   - 新增 `HUD_ROWS = ("血量", "护甲", "手牌数", "牌库数", "场攻")`。
   - 新增 `hud_table(side) -> dict[str, str]`：五行的值。读不到就「未知」（手牌数/牌库数沿用 hud_row 的口径；牌库估算继续标「约」）。护甲即使 0 也显式写 0，表格里留空反而看不出是没读到还是真 0。
   - 新增 `hud_extra(side, label) -> str`：奥秘（含隐藏数）/武器/任务/持续法术，每行带「我方/对方」前缀，放表格下方。
   - `hud_row()` **不动**：它是纯函数，被多个测试钉死（test_rush_face / test_secret_zone / test_audit_fixes_round3）；门面 `ui_mod.hud_row is ui_text.hud_row` 的断言也要保持。把取值的重复部分抽成私有 helper，保证 hud_row 输出逐字节不变。
3. `hsai/ui_render.py`：
   - `_build_battle_box()` 里加一个 grid 容器（父容器仍用 pack——同一父容器混用 pack/grid 会出错，所以 grid 只用在容器内部）。
   - 建一次：表头行（第 1 格空、第 2 格「我方」、第 3 格「对方」）+ 5 个数据行（行名 + 两个值格）。值格存进 `self._hud_cells[(行名, "our"|"opp")]`。
   - `_hud_opp` / `_hud_our` 改作表格下方的「附加信息」两行（用 `hud_extra`），`_pred_label` 仍是对手预判。三者仍是常驻控件、原地 `config`，不 destroy——`test_audit_round12_ui.py:149` 与 `test_overlay_revamp.py:527` 要的是这个。
   - `_render_battle_info()` 原地更新格子文字与字号；折叠时把 grid 容器一并 `pack_forget`。
4. 测试：改 `test_overlay_revamp.py` 的三条断言（复用性 / 文字跟随 / 字号跟随）指向新格子；新增 `tests/test_hud_table.py` 钉住五行取值与「读不到显示未知」。

## 影响范围

- 改：`hsai/ui_theme.py`、`hsai/ui_text.py`、`hsai/ui_render.py`、上述测试。
- 不改：`ui.py`（常量已 re-export）、`hsai/mulligan.py` / `policy*` / `evaluate()`、`data/`、留牌小窗尺寸。
- `tests/_ui_support.py` 里硬编码的 260 只是替身默认请求尺寸，与真实默认宽度无关，不动。

## 验证

1. 改前基线：`python -m unittest discover -s tests` → 990 tests OK（已跑过）。
2. 先写新测试（红），再改实现（绿）。
3. 改后：目标测试 + 全量 `python -m unittest discover -s tests` 必须全绿，用例数 990 + 新增。
4. 实际 GUI：`python -m hsai ui --demo` 刷新页面确认左窗变窄、表格按「血量/护甲/手牌数/牌库数/场攻」竖排、附加行与预判仍在。
