"""
Supabase 저장 (규칙 30, 33, 36, 40, 44-33~37).

- 배치 단위로 upsert (idempotent, 규칙 39 "중복 데이터가 발생해도 안전하도록")
- 진행 상황을 checkpoint 에 기록해 중단 후 재개 가능
- API 키와 Supabase 키는 .env 로만 읽는다 (config.py)
"""
from __future__ import annotations

import json
from collections import defaultdict

from supabase import Client, create_client

import config
from checkpoint import Checkpoint


def get_client() -> Client:
    url, key = config.require_supabase()
    return create_client(url, key)


def _chunks(seq: list, size: int):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def save_all(cp: Checkpoint) -> None:
    client = get_client()
    batch_size = config.SUPABASE_BATCH_SIZE

    # 1) cleaned_words.jsonl 로부터 words / word_pos / definitions 적재
    words_records = []
    with open(config.CLEANED_DATA_PATH, "r", encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            if not rec.get("playable"):
                continue
            words_records.append(rec)

    print(f"[supabase] words 저장 대상 {len(words_records)}건")
    saved = cp.get("supabase_save", "supabase_saved_count", 0)
    start_index = saved

    for batch_no, batch in enumerate(_chunks(words_records[start_index:], batch_size)):
        payload = [{
            "game_word": r["game_word"],
            "playable": True,
            "first_syllable": r["first_syllable"],
            "last_syllable": r["last_syllable"],
            "normalized_first": r["first_syllable"],
            "normalized_last": r["last_syllable"],
            "dialect": r["meta"]["dialect"],
            "archaic": r["meta"]["archaic"],
            "north_korean": r["meta"]["north_korean"],
            "technical": r["meta"]["technical"],
            "foreign": r["meta"]["foreign"],
            "normalization_version": config.NORMALIZATION_VERSION,
        } for r in batch]

        res = client.table("words").upsert(payload, on_conflict="game_word").execute()
        word_ids_by_word = {row["game_word"]: row["id"] for row in res.data}

        pos_payload = []
        def_payload = []
        for r in batch:
            wid = word_ids_by_word.get(r["game_word"])
            if wid is None:
                continue
            for pos in r.get("pos_set", []):
                pos_payload.append({"word_id": wid, "pos": pos})
            for order, d in enumerate(r.get("definitions", []), start=1):
                def_payload.append({
                    "word_id": wid,
                    "definition": d["definition"],
                    "definition_order": order,
                })

        if pos_payload:
            for chunk in _chunks(pos_payload, batch_size):
                client.table("word_pos").upsert(chunk, on_conflict="word_id,pos").execute()
        if def_payload:
            for chunk in _chunks(def_payload, batch_size):
                client.table("definitions").insert(chunk).execute()

        saved = start_index + (batch_no + 1) * batch_size
        cp.update("supabase_save", supabase_saved_count=min(saved, len(words_records)))
        print(f"[supabase] words 배치 {batch_no + 1} 저장 완료 (누적 {min(saved, len(words_records))})")

    # word_id 매핑 (game_word -> supabase id) 확보 - 연결/분석 저장에 필요
    id_map: dict[str, int] = {}
    page = 0
    page_size = 1000
    while True:
        res = client.table("words").select("id,game_word").range(page * page_size, page * page_size + page_size - 1).execute()
        if not res.data:
            break
        for row in res.data:
            id_map[row["game_word"]] = row["id"]
        if len(res.data) < page_size:
            break
        page += 1

    # 2) 그래프 노드의 로컬 id -> supabase word_id 매핑 (game_word 기준)
    local_to_supabase: dict[int, int] = {}
    with open(config.GRAPH_NODES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            n = json.loads(line)
            sb_id = id_map.get(n["game_word"])
            if sb_id is not None:
                local_to_supabase[n["id"]] = sb_id

    # 3) word_connections 저장
    conn_payload = []
    with open(config.GRAPH_EDGES_PATH, "r", encoding="utf-8") as f:
        for line in f:
            e = json.loads(line)
            from_id = local_to_supabase.get(e["from_word_id"])
            to_id = local_to_supabase.get(e["to_word_id"])
            if from_id is None or to_id is None:
                continue
            conn_payload.append({
                "from_word_id": from_id,
                "to_word_id": to_id,
                "from_ending": e["from_ending"],
                "to_starting": e["to_starting"],
                "is_dueum_rule": e["is_dueum_rule"],
                "connection_type": e["connection_type"],
            })
    print(f"[supabase] word_connections 저장 대상 {len(conn_payload)}건")
    for i, chunk in enumerate(_chunks(conn_payload, batch_size)):
        client.table("word_connections").upsert(
            chunk, on_conflict="from_word_id,to_word_id"
        ).execute()
        if i % 20 == 0:
            print(f"[supabase] word_connections 배치 {i + 1} 저장 중...")

    # 4) word_analysis 저장
    analysis_payload = []
    with open(config.ANALYSIS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            a = json.loads(line)
            sb_id = local_to_supabase.get(a["word_id"])
            if sb_id is None:
                continue
            analysis_payload.append({
                "word_id": sb_id,
                "category": a["category"],
                "next_word_count": a["next_word_count"],
                "is_one_shot": a["is_one_shot"],
                "is_losing": a["is_losing"],
                "is_forcing": a["is_forcing"],
                "is_defensive": a["is_defensive"],
                "analysis_version": a["analysis_version"],
            })
    print(f"[supabase] word_analysis 저장 대상 {len(analysis_payload)}건")
    for chunk in _chunks(analysis_payload, batch_size):
        client.table("word_analysis").upsert(chunk, on_conflict="word_id").execute()

    print("[supabase] 전체 저장 완료")
