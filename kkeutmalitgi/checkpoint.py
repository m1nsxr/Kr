"""
단계별 체크포인트 관리 (규칙 36, 44-34).

40만+ 데이터를 다루므로 중간에 프로그램이 죽어도 마지막 성공 지점부터
재개할 수 있어야 한다. 단순 JSON 파일 하나에 각 단계의 진행 상태를 저장한다.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import config

_DEFAULT_STATE: dict[str, Any] = {
    "collect": {
        "done_prefixes": [],       # 수집이 끝난 prefix 목록 (재시작 시 skip)
        "processed_count": 0,
        "last_successful_request": None,
    },
    "clean": {
        "cleaned_count": 0,
        "playable_count": 0,
        "current_line": 0,
    },
    "build_graph": {
        "graph_processed_count": 0,
        "done": False,
    },
    "analyze": {
        "analysis_processed_count": 0,
        "done": False,
    },
    "verify": {
        "verified_count": 0,
        "failed_count": 0,
        "done": False,
    },
    "supabase_save": {
        "supabase_saved_count": 0,
        "last_word_id": 0,
    },
}


class Checkpoint:
    def __init__(self, path: Path = config.CHECKPOINT_PATH):
        self.path = path
        self.state = self._load()

    def _load(self) -> dict[str, Any]:
        if self.path.exists():
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            # 새 필드가 추가된 경우를 대비해 기본값과 병합
            merged = json.loads(json.dumps(_DEFAULT_STATE))
            for stage, values in loaded.items():
                merged.setdefault(stage, {}).update(values)
            return merged
        return json.loads(json.dumps(_DEFAULT_STATE))

    def save(self) -> None:
        self.state["_updated_at"] = datetime.now(timezone.utc).isoformat()
        tmp_path = self.path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=2)
        tmp_path.replace(self.path)

    def get(self, stage: str, key: str, default=None):
        return self.state.get(stage, {}).get(key, default)

    def set(self, stage: str, key: str, value) -> None:
        self.state.setdefault(stage, {})[key] = value
        self.save()

    def update(self, stage: str, **kwargs) -> None:
        self.state.setdefault(stage, {}).update(kwargs)
        self.save()

    def reset(self, stage: str | None = None) -> None:
        if stage is None:
            self.state = json.loads(json.dumps(_DEFAULT_STATE))
        else:
            self.state[stage] = json.loads(json.dumps(_DEFAULT_STATE[stage]))
        self.save()
