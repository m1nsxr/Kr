"""
실행 명령 (규칙 37, 44):

    python main.py collect       # 표준국어대사전 API 수집
    python main.py clean         # 정제 + 품사필터 + 중복통합
    python main.py build-graph   # 두음법칙 반영 끝말잇기 그래프 생성
    python main.py analyze       # 한방/패배/유도/방어단어 분류
    python main.py verify        # 분류 결과 재검증
    python main.py save          # Supabase 저장
    python main.py all           # 전체 파이프라인
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

import config
from checkpoint import Checkpoint


def cmd_collect(cp: Checkpoint):
    import collector
    collector.collect_all(cp)


def cmd_clean(cp: Checkpoint):
    import cleaner
    cleaner.run_clean(cp)


def cmd_build_graph(cp: Checkpoint):
    import graph
    graph.build_graph()
    cp.update("build_graph", done=True)


def cmd_analyze(cp: Checkpoint):
    import analyzer
    analyzer.analyze()
    cp.update("analyze", done=True)


def cmd_verify(cp: Checkpoint):
    import verifier
    ok = verifier.verify()
    cp.update("verify", done=ok)
    if not ok:
        sys.exit(1)


def cmd_save(cp: Checkpoint):
    import supabase_client
    supabase_client.save_all(cp)


def print_progress():
    """규칙 42: 진행률 표시."""
    def count_lines(path):
        try:
            return sum(1 for _ in open(path, encoding="utf-8"))
        except FileNotFoundError:
            return 0

    collected = count_lines(config.RAW_DATA_PATH)
    cleaned = count_lines(config.CLEANED_DATA_PATH)

    playable = 0
    if config.CLEANED_DATA_PATH.exists():
        with open(config.CLEANED_DATA_PATH, encoding="utf-8") as f:
            for line in f:
                if json.loads(line).get("playable"):
                    playable += 1

    cat_counts = Counter()
    if config.ANALYSIS_PATH.exists():
        with open(config.ANALYSIS_PATH, encoding="utf-8") as f:
            for line in f:
                cat_counts[json.loads(line)["category"]] += 1

    edges = count_lines(config.GRAPH_EDGES_PATH)

    print("=" * 40)
    print(f"수집          : {collected:,}")
    print(f"정제(고유표제어): {cleaned:,}")
    print(f"끝말잇기 가능  : {playable:,}")
    print()
    print(f"한방단어(ONE_SHOT) : {cat_counts['ONE_SHOT']:,}")
    print(f"패배단어(LOSING)   : {cat_counts['LOSING']:,}")
    print(f"유도단어(FORCING)  : {cat_counts['FORCING']:,}")
    print(f"방어단어(DEFENSIVE): {cat_counts['DEFENSIVE']:,}")
    print()
    print(f"그래프 연결   : {edges:,}")
    print("=" * 40)


STAGES = {
    "collect": cmd_collect,
    "clean": cmd_clean,
    "build-graph": cmd_build_graph,
    "analyze": cmd_analyze,
    "verify": cmd_verify,
    "save": cmd_save,
}


def main():
    parser = argparse.ArgumentParser(description="표준국어대사전 기반 끝말잇기 DB 구축")
    parser.add_argument(
        "stage",
        choices=list(STAGES.keys()) + ["all", "progress"],
    )
    args = parser.parse_args()

    cp = Checkpoint()

    if args.stage == "progress":
        print_progress()
        return

    if args.stage == "all":
        for name, fn in STAGES.items():
            print(f"\n### {name} 시작 ###")
            fn(cp)
            print_progress()
        return

    STAGES[args.stage](cp)
    print_progress()


if __name__ == "__main__":
    main()
