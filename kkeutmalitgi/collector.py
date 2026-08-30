"""
표준국어대사전 오픈 API 수집기.

API 스펙 (2026-08, https://stdict.korean.go.kr/openapi/openApiInfo.do 확인):
  GET https://stdict.korean.go.kr/api/search.do
    key       : 인증키 (필수)
    q         : 검색어 (필수)
    req_type  : json
    start     : 1~1000
    num       : 10~100
    method    : exact | include | start | end | wildcard
    target    : 1=표제어 ...
    pos       : 0=전체, 1=명사...15=품사없음 (콤마로 다중 선택)

응답(JSON): channel.total / channel.start / channel.num / channel.item[]
  item: target_code, word, sup_no, pos, sense{ definition, pos, type, cat, origin, link, ... }
  (sense 가 배열로 여러 개 올 수도, 단일 객체로 올 수도 있어 두 경우 모두 처리한다)

핵심 문제 - 페이지네이션 한도:
  start 는 최대 1000까지만 허용되고 num 은 최대 100이므로, 검색어 하나(q)당
  최대로 긁을 수 있는 결과는 대략 1000 + 100 - 1 = 1099건 뿐이다.
  40만+ 표제어를 모두 받으려면 "q"를 잘게 쪼개서 각 구간의 total 이
  STDIC_BUCKET_CAPACITY 이하가 되도록 재귀적으로 분할한다 (prefix 검색,
  method=start). 특정 음절로 시작하는 표제어가 너무 많으면(예: '가'),
  그 뒤에 올 수 있는 실제 두 번째 글자들을 붙여서 더 잘게 쪼갠다.
  이 분할 결과(prefix 목록과 완료 여부)는 checkpoint 에 저장되어 중단 후
  재개가 가능하다 (규칙 36).
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from typing import Iterator

import requests

import config
from checkpoint import Checkpoint
from models import RawItem, RawSense

_last_request_time = 0.0


def _throttle() -> None:
    global _last_request_time
    min_interval = 1.0 / max(config.STDIC_REQUESTS_PER_SECOND, 0.1)
    elapsed = time.monotonic() - _last_request_time
    if elapsed < min_interval:
        time.sleep(min_interval - elapsed)
    _last_request_time = time.monotonic()


class StdicApiError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


def _request(params: dict) -> dict:
    """단일 API 호출. 429/5xx/timeout/network error 는 지수 백오프로 재시도한다."""
    params = {"key": config.require_stdic_key(), "req_type": "json", **params}
    last_exc: Exception | None = None
    for attempt in range(config.MAX_RETRIES):
        _throttle()
        try:
            resp = requests.get(config.STDIC_BASE_URL, params=params, timeout=15)
        except (requests.ConnectionError, requests.Timeout) as e:
            last_exc = e
            wait = config.BACKOFF_BASE_SECONDS * (2 ** attempt)
            time.sleep(wait)
            continue

        if resp.status_code == 429 or 500 <= resp.status_code < 600:
            wait = config.BACKOFF_BASE_SECONDS * (2 ** attempt)
            time.sleep(wait)
            last_exc = requests.HTTPError(f"HTTP {resp.status_code}")
            continue

        resp.raise_for_status()
        try:
            data = resp.json()
        except json.JSONDecodeError as e:
            last_exc = e
            wait = config.BACKOFF_BASE_SECONDS * (2 ** attempt)
            time.sleep(wait)
            continue

        if "error" in data:
            err = data["error"]
            code = str(err.get("error_code", "unknown"))
            msg = err.get("message", "")
            # 020/021(키 문제)는 재시도해도 소용없으므로 즉시 중단
            if code in {"020", "021"}:
                raise StdicApiError(code, msg)
            last_exc = StdicApiError(code, msg)
            wait = config.BACKOFF_BASE_SECONDS * (2 ** attempt)
            time.sleep(wait)
            continue

        return data

    raise RuntimeError(f"API 요청이 {config.MAX_RETRIES}회 재시도 후에도 실패했습니다: {last_exc}")


def _search_prefix(prefix: str, start: int, num: int) -> dict:
    return _request({
        "q": prefix,
        "method": "start",   # 시작 검색: prefix 로 시작하는 모든 표제어
        "target": 1,          # 표제어 대상
        "start": start,
        "num": num,
    })


def get_total_count(prefix: str) -> int:
    data = _search_prefix(prefix, start=1, num=10)
    return int(data["channel"].get("total", 0))


# 표제어 두 번째 글자 분할에 쓸 후보 음절: 실제 사용되는 현대 한글 음절 전체(11,172개)를
# 무작정 다 시도하면 비효율적이므로, 자주 쓰이는 초성/중성 조합을 우선순위로 시도하되
# 필요하면 전체 완성형 음절 범위(가~힣)를 순회한다.
_ALL_HANGUL_SYLLABLES = [chr(c) for c in range(0xAC00, 0xD7A4)]


def _split_prefix(prefix: str) -> list[str]:
    """total 이 한도를 넘는 prefix 를 다음 글자를 붙여 더 잘게 쪼갠다."""
    return [prefix + ch for ch in _ALL_HANGUL_SYLLABLES]


def _parse_senses(item: dict) -> list[RawSense]:
    raw_sense = item.get("sense", [])
    if isinstance(raw_sense, dict):
        raw_sense = [raw_sense]
    senses = []
    for s in raw_sense:
        senses.append(RawSense(
            sense_no=s.get("sense_no"),
            definition=s.get("definition", ""),
            pos=s.get("pos") or item.get("pos", ""),
            type_=s.get("type"),
            cat=s.get("cat"),
            origin=s.get("origin"),
            link=s.get("link"),
        ))
    return senses


def _parse_items(data: dict) -> list[RawItem]:
    items = data.get("channel", {}).get("item", [])
    if isinstance(items, dict):
        items = [items]
    result = []
    for it in items:
        result.append(RawItem(
            target_code=str(it.get("target_code", "")),
            raw_word=it.get("word", ""),
            sup_no=it.get("sup_no"),
            pos=it.get("pos", ""),
            senses=_parse_senses(it),
        ))
    return result


def iter_prefix_items(prefix: str) -> Iterator[RawItem]:
    """이 prefix 로 시작하는 모든 표제어를 페이지네이션으로 전부 순회한다."""
    total = get_total_count(prefix)
    if total == 0:
        return
    start = 1
    num = config.STDIC_MAX_NUM
    fetched = 0
    while fetched < total and start <= config.STDIC_MAX_START:
        data = _search_prefix(prefix, start=start, num=num)
        items = _parse_items(data)
        if not items:
            break
        for it in items:
            yield it
        fetched += len(items)
        start += num


def collect_all(cp: Checkpoint) -> None:
    """
    전체 수집 엔트리 포인트.
    가~힣 완성형 음절을 1차 prefix 로 순회하고, total 이 버킷 용량을 넘으면
    재귀적으로 다음 글자를 붙여 분할한다. 결과는 raw_items.jsonl 에 append 하고
    처리한 prefix 는 checkpoint 에 기록해 재실행 시 건너뛴다.
    """
    done_prefixes = set(cp.get("collect", "done_prefixes", []))
    processed_count = cp.get("collect", "processed_count", 0)

    queue: list[str] = list(_ALL_HANGUL_SYLLABLES)

    with open(config.RAW_DATA_PATH, "a", encoding="utf-8") as f:
        while queue:
            prefix = queue.pop(0)
            if prefix in done_prefixes:
                continue
            try:
                total = get_total_count(prefix)
            except StdicApiError as e:
                print(f"[collect] prefix={prefix!r} API 오류로 건너뜀: {e}")
                continue

            if total == 0:
                done_prefixes.add(prefix)
                cp.update("collect", done_prefixes=sorted(done_prefixes))
                continue

            if total > config.STDIC_BUCKET_CAPACITY:
                # 더 잘게 쪼갠다 (규칙: start 파라미터 한도 회피)
                queue = _split_prefix(prefix) + queue
                continue

            count_this_prefix = 0
            for item in iter_prefix_items(prefix):
                f.write(json.dumps(asdict(item), ensure_ascii=False, default=str) + "\n")
                count_this_prefix += 1
                processed_count += 1

            f.flush()
            done_prefixes.add(prefix)
            cp.update(
                "collect",
                done_prefixes=sorted(done_prefixes),
                processed_count=processed_count,
                last_successful_request=prefix,
            )
            print(f"[collect] '{prefix}' 로 시작하는 표제어 {count_this_prefix}건 수집 "
                  f"(누적 {processed_count})")
