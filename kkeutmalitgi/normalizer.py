"""
raw_word -> game_word 로 가는 정제 파이프라인.

순서 (프롬프트 5~10, 44-4~10 규칙을 그대로 따른다):
  1. 자모 표현 정규화 (ㄱ자 -> 기역자 등)   [괄호 제거보다 먼저 처리해야
     "ㄱ자^홈(1)" 같은 표기에서 '^'를 지우기 전에 자모를 정확히 식별할 수 있다]
  2. 괄호 및 괄호 내부 전체 제거 (중첩 포함)
  3. 숫자 제거 (일반/전각/위첨자/아래첨자)
  4. 특수문자 제거 (사전 전용 기호 포함)
  5. 띄어쓰기 검사 -> 공백이 있으면 정제해서 붙이지 않고 "제외"
  6. 최종 한글 음절 검증 + 최소 2글자 검증
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# 1. 자모 표현 정규화
# ---------------------------------------------------------------------------
JAMO_NAME_MAP = {
    "ㄱ": "기역", "ㄴ": "니은", "ㄷ": "디귿", "ㄹ": "리을", "ㅁ": "미음",
    "ㅂ": "비읍", "ㅅ": "시옷", "ㅇ": "이응", "ㅈ": "지읒", "ㅊ": "치읓",
    "ㅋ": "키읔", "ㅌ": "티읕", "ㅍ": "피읖", "ㅎ": "히읗",
}
# "ㄱ자", "ㄴ자" 처럼 자모 뒤에 '자'가 붙는 표기를 실제 명칭으로 치환한다.
_JAMO_JA_PATTERN = re.compile("(" + "|".join(JAMO_NAME_MAP.keys()) + ")자")


def normalize_jamo(text: str) -> str:
    return _JAMO_JA_PATTERN.sub(lambda m: JAMO_NAME_MAP[m.group(1)] + "자", text)


# ---------------------------------------------------------------------------
# 2. 괄호 및 내부 제거 (중첩 포함)
# ---------------------------------------------------------------------------
BRACKET_PAIRS = {
    "(": ")", "[": "]", "{": "}", "<": ">",
    "〈": "〉", "《": "》", "「": "」", "『": "』",
    "【": "】", "〔": "〕", "≪": "≫",
}
_OPENERS = set(BRACKET_PAIRS.keys())
_CLOSERS = {v: k for k, v in BRACKET_PAIRS.items()}


def strip_brackets(text: str) -> str:
    """스택 기반으로 중첩 괄호까지 포함해 괄호와 그 내부 전체를 제거한다."""
    out = []
    depth = 0
    for ch in text:
        if ch in _OPENERS:
            depth += 1
            continue
        if ch in _CLOSERS:
            if depth > 0:
                depth -= 1
            continue
        if depth == 0:
            out.append(ch)
    return "".join(out)


# ---------------------------------------------------------------------------
# 3. 숫자 제거 (일반/전각/위첨자/아래첨자)
# ---------------------------------------------------------------------------
_SUPERSCRIPT_DIGITS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_SUBSCRIPT_DIGITS = "₀₁₂₃₄₅₆₇₈₉"
_FULLWIDTH_DIGITS = "０１２３４５６７８９"
_ASCII_DIGITS = "0123456789"

_DIGIT_CHARS = set(_ASCII_DIGITS + _FULLWIDTH_DIGITS + _SUPERSCRIPT_DIGITS + _SUBSCRIPT_DIGITS)


def strip_digits(text: str) -> str:
    return "".join(ch for ch in text if ch not in _DIGIT_CHARS)


# ---------------------------------------------------------------------------
# 4. 특수문자 제거
# ---------------------------------------------------------------------------
_ASCII_SPECIAL = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
_DICTIONARY_MARKS = "^†‡ⓘ·※◇◆□■○●△▲▽▼"


def _is_removable_char(ch: str) -> bool:
    if ch in _ASCII_SPECIAL or ch in _DICTIONARY_MARKS:
        return True
    category = unicodedata.category(ch)
    # P* : 문장부호(Punctuation), S* : 기호(Symbol) -> 한글/공백이 아니면 전부 제거 대상
    if category.startswith("P") or category.startswith("S"):
        return True
    return False


def strip_special_chars(text: str) -> str:
    return "".join(ch for ch in text if not _is_removable_char(ch))


# ---------------------------------------------------------------------------
# 5. 띄어쓰기(공백) 검사 - 일반 공백 + 유니코드 공백 전부 검사
# ---------------------------------------------------------------------------
def contains_whitespace(text: str) -> bool:
    return any(unicodedata.category(ch) == "Zs" or ch in "\t\n\r\v\f" for ch in text)


# ---------------------------------------------------------------------------
# 6. 최종 한글 음절 검증
# ---------------------------------------------------------------------------
_HANGUL_SYLLABLE_RE = re.compile(r"^[가-힣]+$")


def is_valid_game_word(text: str) -> bool:
    if len(text) < 2:
        return False
    return bool(_HANGUL_SYLLABLE_RE.match(text))


@dataclass
class NormalizeResult:
    game_word: str | None
    playable: bool
    reject_reason: str | None


def normalize_to_game_word(raw_word: str) -> NormalizeResult:
    """raw_word 하나를 game_word 후보로 정제하고, 최종 검증까지 수행한다."""
    text = raw_word

    # 어깨번호 등으로 이미 분리된 순수 표제어만 들어온다고 가정하되,
    # 방어적으로 유니코드 정규화(NFC)까지 맞춰준다.
    text = unicodedata.normalize("NFC", text)

    # 1) 띄어쓰기가 있으면 붙이지 않고 즉시 제외 (규칙 8, 44-8)
    if contains_whitespace(text):
        return NormalizeResult(None, False, "contains_whitespace")

    # 2) 자모 표기 정규화
    text = normalize_jamo(text)

    # 3) 괄호(중첩 포함) 제거
    text = strip_brackets(text)

    # 4) 숫자 제거
    text = strip_digits(text)

    # 5) 특수문자 제거
    text = strip_special_chars(text)

    # 6) 정제 과정에서 새로 생긴 공백도 다시 한번 검사 (예: 괄호 제거 후 잔여 공백)
    #    -> 정제로 "만들어진" 결과에 공백이 남으면 이는 원래 없던 구조이므로 제거한다.
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Zs")

    # 7) 최종 검증
    if not is_valid_game_word(text):
        reason = "too_short" if 0 < len(text) < 2 else "invalid_characters"
        if len(text) == 0:
            reason = "empty_after_cleaning"
        return NormalizeResult(text or None, False, reason)

    return NormalizeResult(text, True, None)
