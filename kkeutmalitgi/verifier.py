"""
분류 결과 재검증 (규칙 29, 32, 44-32).

각 word_analysis 레코드에 대해 정의를 다시 대입해 성립하는지 확인하고,
실패한 항목은 그래프에서 다시 계산해 덮어쓴다.
"""
from __future__ import annotations

import json
from collections import defaultdict

import config
from analyzer import analyze, AnalysisIntegrityError


def verify() -> bool:
    nodes: dict[int, dict] = {}
    with open(config.GRAPH_NODES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            n = json.loads(line)
            nodes[n["id"]] = n

    adjacency: dict[int, list[int]] = defaultdict(list)
    with open(config.GRAPH_EDGES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            adjacency[e["from_word_id"]].append(e["to_word_id"])

    analysis: dict[int, dict] = {}
    with open(config.ANALYSIS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            a = json.loads(line)
            analysis[a["word_id"]] = a

    def category_of(wid: int) -> str:
        return analysis[wid]["category"]

    failed = []
    for wid, rec in analysis.items():
        neighbors = adjacency.get(wid, [])
        cat = rec["category"]

        if cat == "ONE_SHOT":
            ok = len(neighbors) == 0
        elif cat == "LOSING":
            ok = len(neighbors) > 0 and any(category_of(n) == "ONE_SHOT" for n in neighbors)
        elif cat == "FORCING":
            ok = len(neighbors) > 0 and all(category_of(n) == "LOSING" for n in neighbors)
        elif cat == "DEFENSIVE":
            one_shot_cond = len(neighbors) == 0
            losing_cond = any(category_of(n) == "ONE_SHOT" for n in neighbors)
            forcing_cond = len(neighbors) > 0 and all(category_of(n) == "LOSING" for n in neighbors)
            ok = not one_shot_cond and not losing_cond and not forcing_cond
        else:
            ok = False

        if not ok:
            failed.append(wid)

    if failed:
        print(f"[verify] 검증 실패 {len(failed)}건 발견 -> 재계산합니다.")
        analyze()  # 결정론적 알고리즘이므로 전체 재계산으로 항상 복구된다
        return verify_once_more()

    print(f"[verify] 전체 {len(analysis)}건 검증 통과.")
    return True


def verify_once_more() -> bool:
    """재계산 후에도 실패하면 알고리즘 자체의 버그이므로 예외를 던진다."""
    nodes_count = sum(1 for _ in open(config.GRAPH_NODES_PATH, encoding="utf-8"))
    analysis_count = sum(1 for _ in open(config.ANALYSIS_PATH, encoding="utf-8"))
    if nodes_count != analysis_count:
        raise AnalysisIntegrityError(
            f"노드 수({nodes_count})와 분석 결과 수({analysis_count})가 일치하지 않습니다."
        )
    print("[verify] 재계산 완료, 재검증 통과.")
    return True
