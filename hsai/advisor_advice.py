"""预判与建议：局面→权重层的 Situation、出牌建议、防针对、记回合、收局落盘。

单独成文件：这是每帧都要跑的消费侧行为，和牌库生命周期分开后改动面更清楚。
"""

from __future__ import annotations

import os
import re
from dataclasses import asdict
from datetime import datetime
from typing import Any

from . import effects_pending
from . import policy
from . import review as review_mod
from . import tag_rules
from .advisor_board_helpers import _log_err
from .infer import Prediction
from .model import Board
from .state import GameState
from .tag_weights import Situation


class AdvisorAdviceMixin:
    """预判、建议与回合记录行为。Advisor 继承它。"""

    def _situation(self, st: GameState, pred: Prediction, board: Board, *,
                   phase: str, lethal: bool = False) -> Situation:
        """当前局面 → 权重层的 Situation（DYNAMIC-WEIGHTS.md §2）。

        数字全部来自 board_from_state 的 SideState 和 st.sides() 的展示视图；
        读到什么就传什么，缺的字段留给 dataclass 默认值，不猜。
        """
        ours, opp = st.sides()
        me, them = board.sides[0], board.sides[1]
        style = frozenset(pred.candidates[0].tags) if pred.candidates else frozenset()
        return Situation(
            our_class=ours.class_en or "",
            opp_class=opp.class_en or "",
            our_archetype=self.our_deck_name or self.our_archetype,
            opp_archetype=pred.name,
            opp_style=style,
            our_tags=frozenset(self.our_tags),
            our_hp=me.hero_hp,
            our_armor=me.armor,
            opp_hp=them.hero_hp,
            opp_armor=them.armor,
            our_board_attack=me.board_attack,
            opp_board_attack=them.board_attack,
            our_board_count=len(me.board),
            opp_board_count=len(them.board),
            our_hand_count=len(me.hand),
            opp_hand_count=len(them.hand),
            our_mana=me.mana,
            turn=max(1, st.turn),
            aoe_risk=float(pred.aoe_risk or 0.0),
            removal_risk=float(pred.removal_risk or 0.0),
            lethal=lethal,
            phase=phase,
        )

    def _collect_issues(self, st: GameState, snap: dict[str, Any]) -> None:
        """记下本局「识别失败」的地方，结束时会告诉用户。"""
        if (not snap.get("turn_known")) and st.turn >= 1 and st.turn not in self._unknown_turn_seen:
            self._unknown_turn_seen.add(st.turn)
            self._issues.append(f"第 {st.turn} 回合：没能判定该谁行动")
        for name in getattr(st, "unmodelled", [])[:5]:
            item = f"卡牌效果未建模：{name}"
            if item not in self._issues:
                self._issues.append(item)


    def _predict(self, st: GameState, opp) -> Prediction:
        # 只看「卡组自带的牌」：衍生物（复活的食尸鬼、骷髅这类）不代表卡组形态
        observed = [(cid, st.revealed_turns.get(cid))
                    for cid in st.revealed_opp_order
                    if cid and not self.cards.is_token(cid)]
        cls = opp.class_en or "UNKNOWN"
        pred = self.predictor.predict(
            cls,
            observed,
            turn=st.turn,
            hand_count=opp.hand_count,
            deck_count=opp.deck_count if opp.deck_count is not None else max(1, st.deck_size - st.turn),
            opp_mana=opp.max_mana,
        )
        return pred

    def _prediction_dict(self, pred: Prediction) -> dict[str, Any]:
        d = pred.as_dict()
        return d

    def _advice(self, st: GameState, pred: Prediction, *, board: Board | None = None,
                tag_weights: dict[str, float] | None = None,
                tag_scale: float | None = None) -> dict[str, Any]:
        # 门面符号运行时回查：子模块顶层 import 门面会成环
        from . import advisor

        if not self.cards:
            return {"lethal": False, "lethal_damage": 0, "lines": []}
        board = board if board is not None else advisor.board_from_state(st)
        if tag_scale is None:
            tag_scale = self.tag_play_scale
        # 用推断出来的回合归属：turn_owner 在日志里常常是 None，
        # 直接比较会让引擎永远以为「对手回合」，从而不给任何出牌建议
        # 日志里的 TURN 标签最权威；拿不到时才用推断值。
        # 只要不是我们的回合，就一个字都不给。
        _owner = st.turn_owner if st.turn_owner in (1, 2) else st.effective_turn_owner()
        turn_owner_ours = _owner == st.our_id
        if not turn_owner_ours:
            # 对手回合不给出牌建议：他的场面马上会被改掉，这时候的建议没意义。
            # 对手刚打了什么，看「对战信息」里的对手预判一行。
            return {"lethal": False, "lethal_damage": 0, "lines": []}

        result = policy.plan_turn(
            board,
            self.cards,
            aoe_risk=pred.aoe_risk,
            weights=self.policy_weights,
            side=0,
            tag_weights=tag_weights,
            tag_scale=tag_scale,
            card_power_scale=self.card_power_scale,
            plan=self.deck_plan,
        )
        lethal = result["lethal"]
        lines = policy.advice_lines(result)

        # 复活类牌：手牌里有「复活」字样时，告诉最值得复活的是谁
        grave = [g for g in (st.sides()[0].graveyard or []) if (g.get("atk") or 0) + (g.get("hp") or 0) > 0]
        revive_cards = [c for c in board.sides[0].hand
                        if c is not None and "复活" in (c.text or "")]
        if grave and revive_cards:
            best = max(grave, key=lambda g: (g.get("cost") or 0) * 2
                       + (g.get("atk") or 0) + (g.get("hp") or 0))
            lines.insert(0, {
                "title": f"复活 {best.get('name')} 最划算",
                "detail": (f"墓地里 {len(grave)} 只可选，它 {best.get('atk')}/{best.get('hp')}，"
                           f"{best.get('cost')} 费"),
            })

        return {
            "lethal": bool(lethal["lethal"]),
            "lethal_damage": int(lethal["damage"]),
            "lines": lines,
            "board_snapshot": advisor._board_snapshot(board, self.cards),
        }

    def _choice_view(self, st: GameState) -> dict[str, Any] | None:
        ch = getattr(st, "choice", None)
        if not ch or not ch.get("options"):
            return None
        try:
            st.note_cthun_choice([o.get("name") for o in ch["options"]])
        except Exception as exc:
            _log_err(f"记录克苏恩抉择失败：{type(exc).__name__}: {exc}")
        opts = []
        for o in ch["options"][:6]:
            card = self.cards.get(o.get("id")) if o.get("id") else None
            raw = (card.text if card else "") or ""
            opts.append({"name": o.get("name") or (card.name if card else "?"),
                         "cost": card.cost if card else None,
                         "text": re.sub(r"<[^>]+>", "", raw).replace("$", "")})
        # 克苏恩技能的选择里会混进打出的那张源牌，只保留技能项
        skills = ("克苏恩的愤怒", "克苏恩的领域", "克苏恩的凝视", "克苏恩的仆从")
        only_skills = [o for o in opts if o.get("name") in skills]
        if len(only_skills) >= 2:
            opts = only_skills
        return {"type": ch.get("type"), "min": ch.get("min"), "max": ch.get("max"), "options": opts}

    def _threat_names(self, pred: Prediction, mana: int, test, limit: int = 2) -> str:
        """从对手还没揭示的牌里挑几张符合威胁、现在打得出的，按期望张数排。

        只报概率玩家没法防；报出「可能是哪几张」才知道该防什么。费用打不出来的
        不列——对手这回合用不了，列出来只会制造恐慌。
        """
        ranked = []
        for cid, copies in (getattr(pred, "remaining", None) or {}).items():
            card = self.cards.get(cid)
            if card is None or (card.cost or 0) > mana:
                continue
            if test(card):
                ranked.append((copies, card.name))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        names = [name for _, name in ranked[:limit]]
        return f"（可能：{'、'.join(names)}）" if names else ""

    def _defense(self, st: GameState, pred: Prediction, snap: dict[str, Any]) -> list[str]:
        """「怎么防对面的针对牌」：把威胁翻译成具体动作，而不是只报概率。"""
        out: list[str] = []
        if st is not None:
            opp_r = getattr(st, "opp_runes_played", {}) or {}
            opp_blood = int(opp_r.get("blood", 0) or 0)
            opp_class = (st.sides()[1].class_en or "").upper()
            ours, _ = st.sides()
            # 场面视图可能是 dict（真实快照）或 Unit（测试/模拟），血量按两种取法兼容
            board_hps = [(u.get("hp") if isinstance(u, dict) else getattr(u, "hp", 0)) or 0
                         for u in ours.board]
            low_hp = min([ours.health + ours.armor] + [h for h in board_hps if h > 0])
            steal = 6 + opp_blood
            ghuun_remaining = (pred.remaining if pred is not None else None) or {}
            could_ghuun = float(ghuun_remaining.get("BE_287", 0) or 0) > 0
            if opp_class == "DEATHKNIGHT" and could_ghuun and steal >= low_hp:
                out.append(f"防戈霍恩：最低血目标只剩 {low_hp}，对面戈霍恩能偷 {steal} 点（6+鲜血符文 {opp_blood}），可能直接斩杀")
        aoe = float(getattr(pred, "aoe_risk", 0) or 0)
        rem = float(getattr(pred, "removal_risk", 0) or 0)
        board = (snap.get("our") or {}).get("board") or []
        big = [m for m in board if (m.get("atk") or 0) >= 5]
        mana = int((snap.get("opp") or {}).get("max_mana") or 0)
        aoe_names = self._threat_names(pred, mana, tag_rules.RULES["群解"])
        rem_names = self._threat_names(
            pred, mana, lambda c: tag_rules.RULES["单解"](c) and not tag_rules.RULES["群解"](c)
        )
        if aoe >= 0.35 and len(board) >= 3:
            out.append(f"对面清场 {aoe:.0%}：别一次铺满，手里留 1-2 个随从{aoe_names}")
        elif aoe >= 0.2:
            out.append(f"对面可能清场（{aoe:.0%}）：重要的随从别全压上{aoe_names}")
        if rem >= 0.45 and big:
            out.append(f"对面单解 {rem:.0%}：{big[0].get('name')} 会被直接换掉，先上小的探路{rem_names}")
        elif rem >= 0.45:
            out.append(f"对面单解 {rem:.0%}：上大怪前先确认它换不换得掉{rem_names}")
        likely = getattr(pred, "likely_hand", None) or []
        if likely and float(likely[0].get("p") or 0) >= 0.4:
            out.append(f"提防 {likely[0].get('name')}（{float(likely[0]['p']):.0%}）")
        if not out:
            out.append("暂无明显针对牌风险，按正常节奏打")
        return out[:2]

    def _warning(self, st: GameState, pred: Prediction, advice: dict[str, Any]) -> str:
        bits: list[str] = []
        if advice.get("lethal"):
            bits.append("这回合可以斩杀，先走脸")
        ours, opp = st.sides()
        if pred.aoe_risk >= 0.45 and len(ours.board) >= 3:
            bits.append(f"对方约 {pred.aoe_risk:.0%} 概率持有清场，别把随从铺满")
        if ours.health + ours.armor <= 12 and len(opp.board) >= 2:
            bits.append("血量已进入斩杀线，优先换场面或上嘲讽")
        if st.phase == "mulligan" and pred.prior_only:
            bits.append("还没有对方的牌，留牌建议只按职业常见形态给")
        return "；".join(bits)

    def _track_turn(self, st: GameState, advice: dict[str, Any], pred: Prediction) -> None:
        # 门面符号运行时回查：子模块顶层 import 门面会成环
        from . import advisor

        if st.phase not in ("playing", "game_over"):
            return
        if st.effective_turn_owner() != st.our_id:
            return
        if st.phase == "game_over":
            # 击杀和 PLAYSTATE=WON 常在同一批日志里到达：这一帧已经是 game_over，
            # 只补 killed，不新建回合记录。不补的话「赢的那回合」会被复盘冤枉成漏斩。
            if self._turn_rec is not None:
                self._turn_rec.killed = self._turn_rec.killed or st.sides()[1].health <= 0
            return
        road = (advice.get("lines") or [{}])[0].get("title") or ""
        if self._turn_rec is None or self._turn_rec.turn != st.turn:
            if self._turn_rec is not None and not self._turn_rec.killed:
                self._game_turns.append(advisor._turn_as_dict(self._turn_rec))
            ours, opp = st.sides()
            extras = advisor._turn_extras(st, advice)
            snap = advice.get("board_snapshot")
            if snap is not None:
                extras["board"] = snap
            self._turn_rec = review_mod.TurnRecord(
                turn=st.turn,
                lethal_available=bool(advice.get("lethal")),
                lethal_damage=int(advice.get("lethal_damage") or 0),
                mana_left=ours.mana,
                playable=advisor._count_playable(ours.hand, ours.mana, self.cards),
                hand=ours.hand_count,
                our_hp=ours.health,
                our_armor=ours.armor,
                opp_hp=opp.health,
                opp_armor=opp.armor,
                advice=road,
                **extras,
            )
        else:
            ours, opp = st.sides()
            self._turn_rec.mana_left = ours.mana
            self._turn_rec.playable = advisor._count_playable(ours.hand, ours.mana, self.cards)
            self._turn_rec.hand = ours.hand_count
            self._turn_rec.our_armor = ours.armor
            self._turn_rec.opp_hp = opp.health
            self._turn_rec.opp_armor = opp.armor
            self._turn_rec.killed = self._turn_rec.killed or opp.health <= 0
            extras = advisor._turn_extras(st, advice)
            # 「这回合的建议」取回合开始那一帧；回合内每帧都重算，打完之后只剩
            # 「结束回合」，会把复盘里「建议 vs 实际」的那一栏冲掉
            extras.pop("advice_detail", None)
            for key, value in extras.items():
                setattr(self._turn_rec, key, value)

    def _finish_game(self, st: GameState, won: bool) -> None:
        # 门面符号运行时回查：子模块顶层 import 门面会成环
        from . import advisor

        if self._turn_rec is not None:
            self._game_turns.append(asdict(self._turn_rec))
            self._turn_rec = None
        if not self._game_turns:
            return
        ours, opp = st.sides()
        rec = review_mod.GameRecord(
            ts=datetime.now().isoformat(timespec="seconds"),
            result="win" if won else "loss",
            our_class=ours.class_en or advisor._class_from_seen(st, self.cards),
            opp_class=opp.class_en,
            turns=self._game_turns,
        )
        # 留牌建议是起手那一帧算的；这里只把它和实际保留拼在一起落盘
        mull = dict(getattr(st, "mulligan", {}) or {})
        # 起手被换掉的暗牌留牌时没有 cardId；到收局，打过的牌已经亮过，补回来
        for h in mull.get("hand") or []:
            if h.get("id"):
                continue
            e = st.entities.get(h.get("eid"))
            if e is not None and e.card_id:
                h["id"] = e.card_id
                card = self.cards.get(e.card_id) if self.cards else None
                h["name"] = card.name if card is not None else e.card_id
        saved = self._mulligan_saved or {}
        if mull and saved.get("advice"):
            mull["advice"] = list(saved["advice"])
        advisor._fill_mulligan_from_advice(mull, self.cards)
        # hand 补出的暗牌，kept 里同 eid 的条目也跟着补
        by_eid = {h.get("eid"): h for h in mull.get("hand") or [] if h.get("id")}
        for k in mull.get("kept") or []:
            h = by_eid.get(k.get("eid"))
            if h is not None:
                k["id"] = h["id"]
                k["name"] = h.get("name")
        # 一局一文件写进 data/games/：复盘工作单指向这一条，next 局覆盖 last_review.json 也不影响
        rec.mulligan = mull
        review_mod.append_game(rec)
        game = rec.as_dict()
        self.last_findings = review_mod.summarize(game)
        # 认不出的牌攒成交给人工的清单；这里只记录，绝不自动改 effects.json
        try:
            effects_pending.append_pending(
                list(getattr(st, "unmodelled", [])), self.cards,
                getattr(self, "pending_path", effects_pending.PENDING_PATH))
        except OSError:
            pass
        try:
            import json as _json

            # 测试把 LAST_REVIEW_JSON mock 在 hsai.advisor 模块属性上，必须运行时回查
            path = advisor.LAST_REVIEW_JSON
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(
                _json.dumps(
                    {
                        "ts": rec.ts,
                        "result": rec.result,
                        "our_class": rec.our_class,
                        "opp_class": rec.opp_class,
                        "turns": rec.turns[-1]["turn"] if rec.turns else 0,
                        "turn_details": rec.turns,
                        "mulligan": mull,
                        "findings": list(getattr(self, "last_findings", [])),
                        "issues": list(self._issues),
                        "unmodelled": list(getattr(st, "unmodelled", [])),
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            os.replace(tmp, path)
        except OSError:
            pass
        self._game_turns = []
        self._mulligan_saved = None

    def _record_result(self, st: GameState, pred: Prediction) -> None:
        opp = st.sides()[1]
        # 局末回看：用全部已见牌重新判一次「它到底是什么」。
        truth = self.predictor.retrospect(opp.class_en or "", st.revealed_opp_order)
        # 记对手形态也要用真值：拿预测值记，等于把偏差固化成先验。
        # 这里存显示名 —— posteriors() 是按名字（含「职业·形态」的短名）匹配的。
        if truth.trusted:
            try:
                from . import memory as _memory

                _memory.record_opponent(opp.class_en or "", truth.name)
            except Exception as exc:
                _log_err(f"记录对手形态失败：{type(exc).__name__}: {exc}")
