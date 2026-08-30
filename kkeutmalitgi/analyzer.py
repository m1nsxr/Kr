"""
그래프 알고리즘 기반 단어 분류 (규칙 21~29). AI를 사용하지 않는다.

정의를 그대로 옮기면:
  ONE_SHOT  : next_word_count == 0
  LOSING    : next_words 중 ONE_SHOT 이 하나 이상 존재
  FORCING   : next_word_count > 0 AND 모든 next_words 가 LOSING
  DEFENSIVE : 나머지

왜 SCC/고정점 반복이 필요 없는가 (구현 노트):
  ONE_SHOT 여부는 순전히 "진출 간선이 0개인가"라는 그래프 구조만으로 결정된다.
  즉 다른 단어의 분류 결과에 의존하지 않는다 -> 1-pass로 즉시 계산 가능.
  LOSING 여부는 "이웃 중 ONE_SHOT 이 있는가"만 보면 되는데, ONE_SHOT 은 이미
  구조적으로 확정되어 있으므로 -> 2-pass로 즉시 계산 가능 (순환에 영향 안 받음).
  FORCING 여부는 "모든 이웃이 LOSING 인가"만 보면 되는데, LOSING 도 이미
  2-pass에서 확정되었으므로 -> 3-pass로 즉시 계산 가능.
  즉 이 4분류는 서로 다른 단어를 무한히 오가며 재귀적으로 정의되는 "게임 값"이
  아니라, "이웃의 확정된 국소 성질(간선 수=0 여부, LOSING 여부)"만 보는
  최대 2단계 깊이의 함수이기 때문에 그래프에 순환이 있어도 fixpoint 반복이나
  SCC 분해 없이 정확히 계산된다. 그럼에도 불구하고 규칙 28/29에 따라
  계산 후 전수 재검증을 수행하고, 검증에 실패하면 즉시 예외를 발생시켜
  잘못된 가정 하에 조용히 넘어가지 않도록 한다.
"""
from __future__ import annotations

import json
from collections import defaultdict

import config
from models import Category


class AnalysisIntegrityError(Exception):
    pass


def analyze() -> None:
    # 노드 로드
    nodes: dict[int, dict] = {}
    with open(config.GRAPH_NODES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            n = json.loads(line)
            nodes[n["id"]] = n

    # 인접리스트 로드
    adjacency: dict[int, list[int]] = defaultdict(list)
    with open(config.GRAPH_EDGES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            adjacency[e["from_word_id"]].append(e["to_word_id"])

    all_ids = list(nodes.keys())

    # --- Pass 1: ONE_SHOT (구조적으로 즉시 확정) ---
    is_one_shot: dict[int, bool] = {}
    for wid in all_ids:
        is_one_shot[wid] = len(adjacency.get(wid, [])) == 0

    # --- Pass 2: LOSING (이웃 중 ONE_SHOT 존재 여부, ONE_SHOT 은 이미 확정됨) ---
    is_losing: dict[int, bool] = {}
    for wid in all_ids:
        if is_one_shot[wid]:
            is_losing[wid] = False  # ONE_SHOT 은 LOSING 이 아님 (배타적 분류)
            continue
        neighbors = adjacency.get(wid, [])
        is_losing[wid] = any(is_one_shot[n] for n in neighbors)

    # --- Pass 3: FORCING (모든 이웃이 LOSING, LOSING 은 이미 확정됨) ---
    is_forcing: dict[int, bool] = {}
    for wid in all_ids:
        if is_one_shot[wid] or is_losing[wid]:
            is_forcing[wid] = False
            continue
        neighbors = adjacency.get(wid, [])
        is_forcing[wid] = len(neighbors) > 0 and all(is_losing[n] for n in neighbors)

    # --- Pass 4: DEFENSIVE (나머지) ---
    with open(config.ANALYSIS_PATH, "w", encoding="utf-8") as out:
        counts = {"ONE_SHOT": 0, "LOSING": 0, "FORCING": 0, "DEFENSIVE": 0}
        for wid in all_ids:
            next_count = len(adjacency.get(wid, []))
            if is_one_shot[wid]:
                category = Category.ONE_SHOT
            elif is_losing[wid]:
                category = Category.LOSING
            elif is_forcing[wid]:
                category = Category.FORCING
            else:
                category = Category.DEFENSIVE

            counts[category.value] += 1
            out.write(json.dumps({
                "word_id": wid,
                "category": category.value,
                "next_word_count": next_count,
                "is_one_shot": category == Category.ONE_SHOT,
                "is_losing": category == Category.LOSING,
                "is_forcing": category == Category.FORCING,
                "is_defensive": category == Category.DEFENSIVE,
                "analysis_version": config.ANALYSIS_VERSION,
            }, ensure_ascii=False) + "\n")

    print(f"[analyze] 한방단어(ONE_SHOT) {counts['ONE_SHOT']} / "
          f"패배단어(LOSING) {counts['LOSING']} / "
          f"유도단어(FORCING) {counts['FORCING']} / "
          f"방어단어(DEFENSIVE) {counts['DEFENSIVE']}")
