"""
품사 필터 (규칙 11~13, 44-11~21).

원칙: 동사/형용사'만' 제외한다. 방언/옛말/북한어/전문어/고유어/한자어/외래어 등은
품사가 아니라 별도 분류이므로 절대 제외 사유로 쓰지 않는다.

하나의 표제어가 여러 품사를 가질 수 있으므로, 동사/형용사가 아닌 허용 품사가
"하나라도" 있으면 그 표제어는 허용한다 (규칙 13).

주의: 표준국어대사전 API의 pos 코드표에는 '보조 동사'(12), '보조 형용사'(13) 도
별도로 존재한다. 프롬프트 규칙 11은 명시적으로 "동사"와 "형용사"만 제외한다고
못박고 있으므로, 본 구현은 API가 실제로 내려주는 pos 문자열 값이 정확히
"동사" 또는 "형용사"인 경우만 제외 대상으로 판정한다. '보조 동사'/'보조 형용사'를
동일하게 취급하고 싶다면 EXCLUDED_POS 상수만 수정하면 된다.
"""
from __future__ import annotations

EXCLUDED_POS = {"동사", "형용사"}


def is_excluded_pos(pos: str) -> bool:
    return pos.strip() in EXCLUDED_POS


def has_allowed_pos(pos_list: list[str]) -> bool:
    """동사/형용사가 아닌 품사가 하나라도 있으면 True."""
    non_va = [p for p in pos_list if p and not is_excluded_pos(p)]
    return len(non_va) > 0


def filter_allowed_pos(pos_list: list[str]) -> list[str]:
    """저장용: 동사/형용사가 아닌 품사만 남긴다 (동사/형용사 자체도 별도 저장은 word_pos에 전부 남겨도 무방하나,
    게임 허용 여부 판단과 별개로 사전정보 보존 차원에서 원본 pos_list 전체를 word_pos 테이블에 저장하는 것을 권장한다).
    """
    return list(dict.fromkeys(pos_list))  # 순서 보존 중복 제거
