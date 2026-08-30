"""
전역 설정.

- API 키/Supabase 키는 .env 에서만 읽는다 (하드코딩 금지, 규칙 40 / 절대규칙 35).
- normalization_version / analysis_version 은 정제·분류 로직을 바꿀 때마다 올려서
  기존 데이터를 재계산할 수 있게 한다 (규칙 38).
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# 경로
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

RAW_DATA_PATH = DATA_DIR / "raw_items.jsonl"          # 원본 API 응답 (수집 단계)
CLEANED_DATA_PATH = DATA_DIR / "cleaned_words.jsonl"   # 정제된 game_word 데이터
GRAPH_NODES_PATH = DATA_DIR / "graph_nodes.jsonl"
GRAPH_EDGES_PATH = DATA_DIR / "graph_edges.jsonl"
ANALYSIS_PATH = DATA_DIR / "analysis.jsonl"
CHECKPOINT_PATH = DATA_DIR / "checkpoint.json"

# ---------------------------------------------------------------------------
# 표준국어대사전 오픈 API
#   공식 문서: https://stdict.korean.go.kr/openapi/openApiInfo.do (2026-08 확인)
#   요청 URL : https://stdict.korean.go.kr/api/search.do
#   start    : 1~1000 (검색 시작 번호)
#   num      : 10~100 (한 번에 가져올 개수)
#   -> 한 검색어(q)당 최대로 조회 가능한 결과는 대략 start_max(1000) + num_max(100) - 1
#      = 1099건 정도로 제한된다. 40만+ 표제어를 모두 받으려면 검색어(prefix)를
#      잘게 쪼개서 각 구간이 이 한도 밑으로 떨어지도록 재귀적으로 분할해야 한다.
#      (collector.py 의 prefix 분할 전략 참고)
# ---------------------------------------------------------------------------
STDIC_BASE_URL = "https://stdict.korean.go.kr/api/search.do"
STDIC_API_KEY = os.getenv("STDIC_API_KEY", "")

STDIC_MAX_START = 1000
STDIC_MAX_NUM = 100
# 안전 마진을 둔 "한 prefix 버킷이 담을 수 있는 최대 건수"
STDIC_BUCKET_CAPACITY = STDIC_MAX_START + STDIC_MAX_NUM - 1  # 1099

STDIC_REQUESTS_PER_SECOND = float(os.getenv("STDIC_REQUESTS_PER_SECOND", "5"))

# 동사(5)/형용사(6)/보조 동사(12)/보조 형용사(13) 코드는 pos_filter.py 에서
# "표시용"으로만 쓰고, 실제 제외 판단은 API가 돌려주는 pos 문자열 값
# ("동사"/"형용사")을 기준으로 한다 (규칙 11: 동사·형용사만 제외).
STDIC_POS_CODE_ALL = 0

# ---------------------------------------------------------------------------
# Supabase
# ---------------------------------------------------------------------------
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
SUPABASE_BATCH_SIZE = int(os.getenv("SUPABASE_BATCH_SIZE", "500"))

# ---------------------------------------------------------------------------
# 버전 (재처리 시 사용)
# ---------------------------------------------------------------------------
NORMALIZATION_VERSION = "1.0.0"
ANALYSIS_VERSION = "1.0.0"

# 재시도/백오프
MAX_RETRIES = 6
BACKOFF_BASE_SECONDS = 1.0  # 1,2,4,8,16,32 ...


def require_stdic_key() -> str:
    if not STDIC_API_KEY:
        raise RuntimeError(
            "STDIC_API_KEY 가 설정되지 않았습니다. .env 파일에 STDIC_API_KEY=<32자리 16진수>를 입력하세요."
        )
    return STDIC_API_KEY


def require_supabase() -> tuple[str, str]:
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise RuntimeError(
            "SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY 가 설정되지 않았습니다. .env 파일을 확인하세요."
        )
    return SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY
