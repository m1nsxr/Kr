"""
파이프라인 전체에서 공유하는 데이터 구조.

raw_word / dictionary_word / game_word 를 명확히 분리한다 (규칙 3, 44-3).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Category(str, Enum):
    ONE_SHOT = "ONE_SHOT"
    LOSING = "LOSING"
    FORCING = "FORCING"
    DEFENSIVE = "DEFENSIVE"


# 동사/형용사만 제외 대상 (규칙 11, 44-11~13)
EXCLUDED_POS = {"동사", "형용사"}


@dataclass
class RawSense:
    """API의 sense 컨테이너 1개 = 뜻풀이 1개."""
    sense_no: Optional[str]
    definition: str
    pos: str  # item.pos 가 비어 있을 때 sense 레벨 pos 를 쓰는 사전 항목이 있어 item/sense 양쪽을 다 받는다
    type_: Optional[str] = None       # 범주(일반어 등)
    cat: Optional[str] = None         # 전문 분야
    origin: Optional[str] = None      # 원어
    link: Optional[str] = None


@dataclass
class RawItem:
    """API 응답 item 하나를 그대로 보존한 원본 레코드."""
    target_code: str          # 표제어 고유 번호 (word_no)
    raw_word: str              # 표제어 원문, 예: "ㄱ자^홈(1)"
    sup_no: Optional[str]      # 어깨번호 (동형이의어 구분)
    pos: str                   # item 레벨 품사 (없을 수 있음)
    senses: list[RawSense] = field(default_factory=list)


@dataclass
class DictionaryWord:
    """괄호/기호 등 사전 표기만 남긴, 아직 게임용으로 정규화되진 않은 표제어."""
    raw_word: str
    dictionary_word: str  # 표제어 원문 그대로 (raw_word 와 동일하게 보존)
    target_code: str
    pos_list: list[str]
    definitions: list[str]


@dataclass
class GameWord:
    """게임용으로 완전히 정제된 단어. 여러 target_code(동음이의어)가 하나로 통합될 수 있다."""
    game_word: str
    playable: bool
    reject_reason: Optional[str] = None
    first_syllable: str = ""
    last_syllable: str = ""
    normalized_first: str = ""
    normalized_last: str = ""
    pos_set: set[str] = field(default_factory=set)
    source_target_codes: list[str] = field(default_factory=list)
    definitions: list[dict] = field(default_factory=list)  # {definition, pos, target_code, order}
    dialect: bool = False
    archaic: bool = False
    north_korean: bool = False
    technical: bool = False
    foreign: bool = False


@dataclass
class WordNode:
    id: int
    game_word: str
    first_syllable: str
    last_syllable: str
    normalized_first: str
    normalized_last: str


@dataclass
class WordEdge:
    from_word_id: int
    to_word_id: int
    from_ending: str
    to_starting: str
    is_dueum_rule: bool
    connection_type: str = "standard"


@dataclass
class WordAnalysisResult:
    word_id: int
    category: Category
    next_word_count: int
    is_one_shot: bool
    is_losing: bool
    is_forcing: bool
    is_defensive: bool
    analysis_version: str
