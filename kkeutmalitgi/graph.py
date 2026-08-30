"""
cleaned_words.jsonl (playable=true 인 것만) -> 끝말잇기 방향 그래프

노드 = game_word, 간선 = "이 단어를 내면 상대가 낼 수 있는 단어"
두음법칙이 허용하는 연결도 포함한다 (규칙 16~20).

메모리 최적화(규칙 34): 문자열을 반복 저장하지 않고 word -> int id 매핑을 만들어
간선은 (from_id, to_id) 정수 쌍으로만 보관한다. 마지막 음절별로 시작 단어를
모아둔 인덱스(dict[str, list[int]])를 이용해 O(단어수 + 음절별 후보수)로 간선을 만든다.
"""
from __future__ import annotations

import json
from collections import defaultdict

import config
from dureum import possible_next_start_syllables


def build_graph() -> None:
    words: list[dict] = []
    with open(config.CLEANED_DATA_PATH, "r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            if rec.get("playable") and rec.get("game_word"):
                words.append(rec)

    # id 부여 (1부터 시작, Supabase bigint id 와 맞추기 쉽게)
    word_to_id: dict[str, int] = {}
    id_to_word: list[str] = [""]  # 0번 index 는 사용 안 함
    for w in words:
        gw = w["game_word"]
        if gw in word_to_id:
            continue  # 이미 처리된 동일 game_word (안전장치, cleaner에서 이미 dedup 되어 있어야 함)
        word_to_id[gw] = len(id_to_word)
        id_to_word.append(gw)

    # 첫 음절별 인덱스: 그 음절로 "시작하는" 단어들의 id 목록
    first_syllable_index: dict[str, list[int]] = defaultdict(list)
    for gw, wid in word_to_id.items():
        first_syllable_index[gw[0]].append(wid)

    with open(config.GRAPH_NODES_PATH, "w", encoding="utf-8") as nf:
        for gw, wid in word_to_id.items():
            nf.write(json.dumps({
                "id": wid,
                "game_word": gw,
                "first_syllable": gw[0],
                "last_syllable": gw[-1],
                "normalized_first": gw[0],
                "normalized_last": gw[-1],
            }, ensure_ascii=False) + "\n")

    edge_count = 0
    with open(config.GRAPH_EDGES_PATH, "w", encoding="utf-8") as ef:
        for gw, wid in word_to_id.items():
            last = gw[-1]
            candidates: dict[int, bool] = {}  # to_id -> is_dueum_rule
            for start_syllable in possible_next_start_syllables(last):
                is_dueum = start_syllable != last
                for to_id in first_syllable_index.get(start_syllable, []):
                    if to_id == wid:
                        continue  # 자기 자신으로의 연결(같은 단어 재사용)은 그래프 간선에서 제외
                    # 동일 to_id 가 일반 연결과 두음법칙 연결 둘 다로 도달 가능하면
                    # "일반 연결"을 우선 기록한다(더 기본적인 규칙이므로).
                    if to_id not in candidates or candidates[to_id] is True:
                        candidates[to_id] = is_dueum

            for to_id, is_dueum in candidates.items():
                to_word = id_to_word[to_id]
                ef.write(json.dumps({
                    "from_word_id": wid,
                    "to_word_id": to_id,
                    "from_ending": last,
                    "to_starting": to_word[0],
                    "is_dueum_rule": is_dueum,
                    "connection_type": "dueum" if is_dueum else "standard",
                }, ensure_ascii=False) + "\n")
                edge_count += 1

    print(f"[build-graph] 노드 {len(word_to_id)}개, 간선 {edge_count}개 생성")
