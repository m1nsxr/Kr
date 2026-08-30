"""
raw_items.jsonl -> cleaned_words.jsonl

각 raw_word 를 game_word 로 정제하고, 품사 필터를 적용하고,
같은 game_word 로 정제되는 서로 다른 표제어(동음이의어)들을 하나로 통합한다
(규칙 15, 44). 원본(raw_word/dictionary_word)과 뜻풀이는 전부 보존한다.
"""
from __future__ import annotations

import json
from collections import defaultdict

import config
from normalizer import normalize_to_game_word
from pos_filter import has_allowed_pos


# 사전 메타데이터(방언/옛말/북한어/전문어/외래어) 판별에 쓰는 type/cat 키워드.
# 실제 API가 제공하는 필드(sense.type, sense.cat)만 사용한다 (규칙 14, 32).
def _classify_meta(senses: list[dict]) -> dict:
    meta = {"dialect": False, "archaic": False, "north_korean": False,
            "technical": False, "foreign": False}
    for s in senses:
        type_ = (s.get("type_") or s.get("type") or "")
        cat = s.get("cat") or ""
        if "방언" in type_:
            meta["dialect"] = True
        if "옛말" in type_ or "옛말" in cat:
            meta["archaic"] = True
        if "북한어" in type_:
            meta["north_korean"] = True
        if cat and cat not in ("", "0"):
            meta["technical"] = True
        if "외래어" in type_:
            meta["foreign"] = True
    return meta


def run_clean(cp) -> None:
    # game_word -> 통합 레코드
    merged: dict[str, dict] = {}
    cleaned_count = 0
    playable_count = 0

    with open(config.RAW_DATA_PATH, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if line_no <= cp.get("clean", "current_line", 0):
                continue
            line = line.strip()
            if not line:
                continue
            raw = json.loads(line)
            raw_word = raw["raw_word"]
            dictionary_word = raw_word  # 규칙 3: 표제어 원문 자체를 보존

            result = normalize_to_game_word(raw_word)
            cleaned_count += 1

            pos_list = []
            if raw.get("pos"):
                pos_list.append(raw["pos"])
            for s in raw.get("senses", []):
                if s.get("pos"):
                    pos_list.append(s["pos"])
            pos_list = list(dict.fromkeys(pos_list))

            playable = bool(result.playable and has_allowed_pos(pos_list))
            reject_reason = result.reject_reason
            if result.playable and not has_allowed_pos(pos_list):
                reject_reason = "verb_or_adjective_only"

            game_word = result.game_word if result.game_word else None

            record_key = game_word if (playable and game_word) else None

            entry = {
                "raw_word": raw_word,
                "dictionary_word": dictionary_word,
                "target_code": raw.get("target_code"),
                "game_word": game_word,
                "playable": playable,
                "reject_reason": reject_reason,
                "pos_list": pos_list,
                "definitions": [
                    {"definition": s.get("definition", ""), "pos": s.get("pos", "")}
                    for s in raw.get("senses", [])
                ],
                "meta": _classify_meta(raw.get("senses", [])),
            }

            if record_key is None:
                # playable 이 아닌 항목도 word/word_pos/definitions 보존 차원에서 그대로 기록한다.
                merged[f"__unplayable__:{raw.get('target_code')}"] = entry
                continue

            if record_key not in merged:
                merged[record_key] = {
                    "game_word": game_word,
                    "playable": True,
                    "pos_set": set(pos_list),
                    "source_target_codes": [],
                    "definitions": [],
                    "meta": {"dialect": False, "archaic": False, "north_korean": False,
                              "technical": False, "foreign": False},
                    "raw_entries": [],
                }
                playable_count += 1

            m = merged[record_key]
            m["pos_set"].update(pos_list)
            m["source_target_codes"].append(raw.get("target_code"))
            for d in entry["definitions"]:
                m["definitions"].append({**d, "target_code": raw.get("target_code")})
            for k, v in entry["meta"].items():
                m["meta"][k] = m["meta"][k] or v
            m["raw_entries"].append({
                "raw_word": raw_word,
                "dictionary_word": dictionary_word,
                "target_code": raw.get("target_code"),
            })

            cp.update("clean", current_line=line_no, cleaned_count=cleaned_count,
                      playable_count=playable_count)

    with open(config.CLEANED_DATA_PATH, "w", encoding="utf-8") as out:
        for key, m in merged.items():
            if key.startswith("__unplayable__"):
                out.write(json.dumps(m, ensure_ascii=False) + "\n")
                continue
            m["pos_set"] = sorted(m["pos_set"])
            gw = m["game_word"]
            m["first_syllable"] = gw[0]
            m["last_syllable"] = gw[-1]
            out.write(json.dumps(m, ensure_ascii=False) + "\n")

    print(f"[clean] 처리 {cleaned_count}건, 게임가능 통합 단어 {playable_count}건")
