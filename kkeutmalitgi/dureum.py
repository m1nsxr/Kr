"""
한국어 두음법칙(한글 맞춤법 제10항~제12항)을 음절 단위로 정확히 구현한다.

핵심 규칙 (단어 첫머리에 오는 한자음 ㄴ/ㄹ 초성에 대해서만 적용):

  제10항: 'ㄴ' 초성 + {이,야,여,예,요,유} 계열 모음 → 초성이 탈락(ㅇ)
          예) 녀→여, 뇨→요, 뉴→유, 니→이, 냐→야
  제11항: 'ㄹ' 초성 + {이,야,여,예,요,유} 계열 모음 → 초성이 탈락(ㅇ)
          예) 랴→야, 려→여, 례→예, 료→요, 류→유, 리→이
  제12항: 'ㄹ' 초성 + 그 밖의 모음(아,애,오,외,우,으 등) → 초성이 'ㄴ'으로 바뀜
          예) 라→나, 래→내, 로→노, 뢰→뇌, 루→누, 르→느
          (받침은 그대로 유지되므로 력→역, 록→녹, 률→율, 륭→융 등도
           동일한 규칙으로 자동으로 도출된다.)

단순 문자열 치환("모든 력을 역으로 바꾼다")이 아니라, 유니코드 한글 음절을
초성/중성/종성으로 분해한 뒤 규칙에 맞는 음절만 변환한다 (규칙 16 경고사항).

두음법칙은 "단어 자체"를 바꾸는 것이 아니라 끝말잇기 "연결 관계"에서만
사용한다 (규칙 17). 즉 game_word 자체는 사전 표기 그대로 두고,
그 단어의 마지막 음절을 기준으로 "상대가 이어서 낼 수 있는 시작 음절 집합"을
계산할 때만 이 모듈을 사용한다.
"""
from __future__ import annotations

HANGUL_BASE = 0xAC00
HANGUL_LAST = 0xD7A3

CHOSUNG = [
    "ㄱ", "ㄲ", "ㄴ", "ㄷ", "ㄸ", "ㄹ", "ㅁ", "ㅂ", "ㅃ", "ㅅ",
    "ㅆ", "ㅇ", "ㅈ", "ㅉ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ",
]
JUNGSUNG = [
    "ㅏ", "ㅐ", "ㅑ", "ㅒ", "ㅓ", "ㅔ", "ㅕ", "ㅖ", "ㅗ", "ㅘ",
    "ㅙ", "ㅚ", "ㅛ", "ㅜ", "ㅝ", "ㅞ", "ㅟ", "ㅠ", "ㅡ", "ㅢ", "ㅣ",
]
JONGSUNG = [
    "", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ",
    "ㄻ", "ㄼ", "ㄽ", "ㄾ", "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ", "ㅅ",
    "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ",
]

CHO_NIEUN = CHOSUNG.index("ㄴ")
CHO_RIEUL = CHOSUNG.index("ㄹ")
CHO_IEUNG = CHOSUNG.index("ㅇ")

# 이/야/여/예/요/유 계열 중성 (제10항, 제11항이 적용되는 모음군)
Y_CLASS_JUNGSUNG = {"ㅑ", "ㅕ", "ㅖ", "ㅛ", "ㅠ", "ㅣ"}


def is_hangul_syllable(ch: str) -> bool:
    return len(ch) == 1 and HANGUL_BASE <= ord(ch) <= HANGUL_LAST


def decompose(ch: str) -> tuple[int, int, int]:
    """완성형 한글 음절 1개를 (초성idx, 중성idx, 종성idx)로 분해한다."""
    if not is_hangul_syllable(ch):
        raise ValueError(f"한글 음절이 아닙니다: {ch!r}")
    code = ord(ch) - HANGUL_BASE
    cho = code // (21 * 28)
    jung = (code % (21 * 28)) // 28
    jong = code % 28
    return cho, jung, jong


def compose(cho: int, jung: int, jong: int) -> str:
    code = HANGUL_BASE + (cho * 21 + jung) * 28 + jong
    return chr(code)


def apply_dueum(syllable: str) -> str | None:
    """
    주어진 음절이 단어 첫머리에 왔을 때 두음법칙이 적용된 형태를 반환한다.
    규칙이 적용되지 않는 음절이면 None을 반환한다 (문자열 무차별 치환 금지).
    """
    if not is_hangul_syllable(syllable):
        return None

    cho, jung, jong = decompose(syllable)
    jung_char = JUNGSUNG[jung]

    if cho == CHO_RIEUL:
        if jung_char in Y_CLASS_JUNGSUNG:
            # 제11항: 랴/려/례/료/류/리 계열 → 야/여/예/요/유/이 (+받침 유지)
            return compose(CHO_IEUNG, jung, jong)
        else:
            # 제12항: 라/래/로/뢰/루/르 등 → 나/내/노/뇌/누/느 (+받침 유지)
            return compose(CHO_NIEUN, jung, jong)

    if cho == CHO_NIEUN:
        if jung_char in Y_CLASS_JUNGSUNG:
            # 제10항: 냐/녀/뇨/뉴/니 → 야/여/요/유/이 (+받침 유지)
            return compose(CHO_IEUNG, jung, jong)
        return None  # 나/노/누 등은 두음법칙 대상 아님

    return None


def possible_next_start_syllables(last_syllable: str) -> set[str]:
    """
    어떤 단어의 마지막 음절(last_syllable)로 끝말잇기를 이었을 때,
    상대방 단어가 시작할 수 있는 음절의 집합을 반환한다.
    (원래 음절 자체 + 두음법칙이 적용된 음절, 있다면)
    """
    result = {last_syllable}
    dueum = apply_dueum(last_syllable)
    if dueum is not None:
        result.add(dueum)
    return result


def normalize_for_connection(start_syllable: str) -> str:
    """
    어떤 단어의 첫 음절을, "그 음절로 시작하는 단어를 두음법칙 없이 낸 상대가
    이어받을 수 있는 표준형"으로 정규화한다. 표준국어대사전 표제어들은
    이미 두음법칙이 적용된 형태(예: '역사')로 등재되어 있으므로 별도 역변환은
    하지 않고 항등 함수로 둔다. graph.py 에서 normalized_first 컬럼에 사용된다.
    """
    return start_syllable
