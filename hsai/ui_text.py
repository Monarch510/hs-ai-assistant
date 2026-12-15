"""HUD / 标签权重的纯展示函数：无 self、无窗口状态，从 ui.py 拆出。

门面会 re-export 这些名字（hud_row / _weight_summary 被测试直接 import）。
依赖的主题常量与 TAG_ORDER 都在本模块顶层解析，不反向依赖 ui 模块。
"""

from __future__ import annotations

from typing import Any

from .tag_rules import TAG_ORDER
from .ui_theme import WEIGHT_REASON_WORDS, WEIGHT_TOP_N


HUD_ROWS = ("血量", "护甲", "法力", "手牌数", "牌库数", "场攻")


def _hud_values(side: dict[str, Any]) -> dict[str, Any]:
    """对战信息共用的取值：竖列表和旧的一行式都从这里读，口径不会分叉。

    血量 / 护甲 / 武器攻击力「读不到」就留 None，不能 `or 0`：展示方要把它显示成
    「未知」，而 0 是真读数，混成一个数会让人误判斩杀线（硬规则 6）。
    """
    board = [m for m in (side.get("board") or []) if m.get("atk")]
    weapon = side.get("weapon") or {}
    return {
        "hp": side.get("health"),
        "armor": side.get("armor"),
        "mana": side.get("mana"),
        "max_mana": side.get("max_mana"),
        "board_atk": sum(int(m.get("atk") or 0) for m in board),
        "weapon_atk": weapon.get("atk"),
        "weapon": weapon,
        "deck": side.get("deck_count"),
        "estimated": bool(side.get("deck_estimated")),
        "hand": side.get("hand_count"),
    }


def hud_table(side: dict[str, Any]) -> dict[str, str]:
    """竖列表的五行值。读不到就「未知」，真 0 照写 0，别让人误判斩杀线。"""
    v = _hud_values(side)
    deck = v["deck"]
    return {
        "血量": "未知" if v["hp"] is None else str(v["hp"]),
        "护甲": "未知" if v["armor"] is None else str(v["armor"]),
        # 当前/上限，上限读不到显示未知
        "法力": ("未知" if not v["max_mana"] else f"{v['mana'] or 0}/{v['max_mana']}"),
        "手牌数": "未知" if v["hand"] is None else str(v["hand"]),
        "牌库数": ("未知" if deck is None else
                 f"约{deck}" if v["estimated"] else str(deck)),
        "场攻": str(v["board_atk"] + (v["weapon_atk"] or 0)),
    }


def hud_extra(side: dict[str, Any], label: str) -> str:
    """竖列表下方的附加行：奥秘/武器/任务/持续法术，各自成行。"""
    v = _hud_values(side)
    lines: list[str] = []
    secrets = side.get("secrets") or []
    if secrets:
        # 隐藏奥秘没有 cardId：数量照算，但标出「认不出是哪张」
        hidden = sum(1 for s in secrets if not s)
        text = f"{label} 奥秘 {len(secrets)}"
        if hidden:
            text += f"（未知 {hidden}）"
        lines.append(text)
    weapon_atk = v["weapon_atk"]
    if weapon_atk:
        dur = v["weapon"].get("durability")
        lines.append(f"{label} 武器 {weapon_atk}/{dur if isinstance(dur, int) else 1}")
    for quest in side.get("quests") or []:
        name = quest.get("name") or "未知任务"
        progress = quest.get("progress")
        total = quest.get("total")
        lines.append(f"{label} 任务 {name} "
                     f"{'?' if progress is None else progress}/"
                     f"{'?' if total is None else total}")
    ongoing = side.get("ongoing") or []
    if ongoing:
        names = "、".join(str(o.get("name") or "未知") for o in ongoing)
        lines.append(f"{label} 持续法术 {len(ongoing)}（{names}）")
    return "\n".join(lines)


def hud_row(side: dict[str, Any], label: str) -> str:
    """面板「对战信息」旧的一行式输出：第一行是双方数值，任务 / 持续法术各自成行。

    SECRET 区混着奥秘、任务、咒符三类，别把任务数量算进「奥秘」。
    抽成模块级函数是为了能直接测：以前它是 _render 里的闭包，只能靠截图看。
    """
    v = _hud_values(side)
    hp, armor, weapon_atk = v["hp"], v["armor"], v["weapon_atk"]
    board_atk = v["board_atk"]
    deck, hand = v["deck"], v["hand"]
    # 对手没有抽牌标签时牌库是粗估，界面上要看得出来，别当成实测值
    if deck is None:
        deck_text = "未知"          # 读不到就显示未知，别把 None 摆上面板
    else:
        deck_text = f"约{deck}" if v["estimated"] else str(deck)
    # 血量和护甲分开两个数，别把甲加进血里让人误判斩杀线；墓地数不再摆上来
    parts = [f"{label} {'未知' if hp is None else hp} 血"]
    if armor:
        parts.append(f"{armor} 甲")
    # 当前/上限，上限读不到显示未知
    mana_text = "未知" if not v["max_mana"] else f"{v['mana'] or 0}/{v['max_mana']}"
    parts.append(f"法力 {mana_text}")
    parts += [f"手牌 {'未知' if hand is None else hand}",
              f"牌库 {deck_text}", f"场攻 {board_atk + (weapon_atk or 0)}"]
    secrets = side.get("secrets") or []
    if secrets:
        # 隐藏奥秘没有 cardId：数量照算，但标出「认不出是哪张」
        hidden = sum(1 for s in secrets if not s)
        text = f"奥秘 {len(secrets)}"
        if hidden:
            text += f"（未知 {hidden}）"
        parts.append(text)
    if weapon_atk:
        dur = v["weapon"].get("durability")
        parts.append(f"武器 {weapon_atk}/{dur if isinstance(dur, int) else 1}")
    lines = [" · ".join(parts)]
    # 任务 / 持续法术各自成行：混进「奥秘 N」会把任务的进度也当成奥秘数
    for quest in side.get("quests") or []:
        name = quest.get("name") or "未知任务"
        progress = quest.get("progress")
        total = quest.get("total")
        lines.append(f"任务 {name} "
                     f"{'?' if progress is None else progress}/"
                     f"{'?' if total is None else total}")
    ongoing = side.get("ongoing") or []
    if ongoing:
        names = "、".join(str(o.get("name") or "未知") for o in ongoing)
        lines.append(f"持续法术 {len(ongoing)}（{names}）")
    return "\n".join(lines)


def _fmt_weight(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def _weight_summary(tag_weights: Any) -> tuple[list[str], list[str]]:
    """快照里的 tag_weights → (偏重前 3 类, 最多 2 行解释)。

    只做展示选择，不改权重本身：「未知」恒 0 且没有实际含义，负数是降权不是偏重，
    两类都过滤。缺字段/坏形状返回空，_render 据此不画卡片。
    """
    if not isinstance(tag_weights, dict):
        return [], []
    weights = tag_weights.get("weights")
    if not isinstance(weights, dict):
        return [], []
    order = {tag: i for i, tag in enumerate(TAG_ORDER)}
    picked: list[tuple[float, int, str]] = []
    for tag, value in weights.items():
        if tag == "未知":
            continue
        try:
            weight = float(value)
        except (TypeError, ValueError):
            continue
        if weight <= 0:
            continue
        picked.append((weight, order.get(tag, len(order)), tag))
    # 同分按 TAG_ORDER 兜底：输出顺序不能随 dict 遍历/哈希变
    picked.sort(key=lambda item: (-item[0], item[1]))
    tops = [f"{tag} {_fmt_weight(weight)}" for weight, _, tag in picked[:WEIGHT_TOP_N]]

    reasons = tag_weights.get("reasons")
    lines: list[str] = []
    if isinstance(reasons, list):
        for reason in reasons:
            text = str(reason or "").strip()
            if text and any(word in text for word in WEIGHT_REASON_WORDS):
                lines.append(text)
            if len(lines) >= 2:
                break
    return tops, lines
