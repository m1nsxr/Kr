# 표준국어대사전 기반 끝말잇기 DB 구축 시스템

AI API를 전혀 사용하지 않고, **결정론적 그래프 알고리즘**만으로 한방단어 /
패배단어 / 유도단어 / 방어단어를 계산해 Supabase에 저장하는 파이프라인입니다.

## 0. 확인된 실제 API 스펙 (추측 아님)

`https://stdict.korean.go.kr/openapi/openApiInfo.do` 문서 기준 (2026-08 확인):

- 요청 URL: `https://stdict.korean.go.kr/api/search.do`
- 필수 파라미터: `key`(인증키, 16진수 32자리), `q`(검색어)
- 페이지네이션: `start`는 **1~1000**, `num`은 **10~100** 만 허용
  → 검색어 하나당 최대로 가져올 수 있는 결과는 약 **1,099건**으로 제한됩니다.
- 응답: `channel.total/start/num/item[]`, item에 `target_code, word, sup_no, pos,
  sense{definition, pos, type, cat, origin, link, ...}`
- 에러코드: 000/020/021/100~217 (본 구현은 020/021은 즉시 중단, 나머지는 백오프 재시도)

### 40만+ 건을 어떻게 다 받는가 (핵심 설계 포인트)

검색어(q) 하나당 ~1,099건 한도가 있으므로, **완성형 한글 음절(가~힣, 11,172개)을
시작 문자열(prefix)로 삼아 `method=start`로 쪼개서** 수집합니다.
특정 prefix의 `total`이 한도를 넘으면(예: '가'로 시작하는 표제어가 너무 많음)
그 뒤에 글자를 하나 더 붙여 재귀적으로 더 잘게 쪼갭니다. 이 로직은
`collector.py::collect_all` / `_split_prefix` 에 있습니다.

이 방식은 API 호출 수가 매우 많아집니다(1차 sweep만 11,172회 + 분할 시 추가).
`.env`의 `STDIC_REQUESTS_PER_SECOND`로 속도를 조절하고, `checkpoint.json`에
완료된 prefix를 기록하므로 **여러 날에 나눠 실행해도 이어서 진행**됩니다.

## 1. 설치

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # STDIC_API_KEY / SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY 입력
```

## 2. Supabase 테이블 생성

Supabase 대시보드 → SQL Editor 에서 `schema.sql` 내용을 실행하세요.
(`words / word_pos / definitions / word_connections / word_analysis` 5개 테이블 + 인덱스)

## 3. 실행

```bash
python main.py collect       # 1) 표준국어대사전 API 수집 (raw_word 그대로 보존)
python main.py clean         # 2) 정제 + 품사필터(동사/형용사만 제외) + 중복 통합
python main.py build-graph   # 3) 두음법칙 반영 끝말잇기 그래프 생성
python main.py analyze       # 4) 한방/패배/유도/방어단어 그래프 분류
python main.py verify        # 5) 분류 결과 재검증 (실패 시 자동 재계산)
python main.py save          # 6) Supabase 배치 upsert (idempotent)

python main.py all           # 위 전체를 순서대로 실행
python main.py progress      # 현재 진행률만 출력
```

각 단계는 독립적으로 재실행 가능하며, `data/checkpoint.json`에 진행 상태가
저장되어 중단 후 이어서 실행할 수 있습니다.

## 4. 파이프라인이 지키는 규칙 요약

- **AI 미사용**: 분류는 오직 그래프 구조(진출 간선 수, 이웃의 확정된 성질)로만
  결정됩니다. 같은 그래프 입력 → 항상 같은 출력 (`analyzer.py` 주석 참고).
- **원본 보존**: `raw_word`(사전 원문) / `dictionary_word` / `game_word`를
  분리해서 저장하며, 정제 규칙이 바뀌어도 원본은 그대로 남습니다.
- **품사 필터**: 오직 `동사`, `형용사`만 제외합니다. 방언/옛말/북한어/전문어/
  고유어/한자어/외래어는 제외 사유가 아니라 `words` 테이블의 별도 boolean
  메타데이터(`dialect, archaic, north_korean, technical, foreign`)로만 남습니다.
- **두음법칙**: 문자열 무차별 치환이 아니라 한글 음절을 초성/중성/종성으로
  분해해 제10~12항 규칙을 적용합니다 (`dureum.py`). 단어 자체는 바꾸지 않고
  "끝말잇기 연결 가능 여부" 판단에만 사용하며, `word_connections.is_dueum_rule`
  로 기록됩니다.
- **분류 정의** (`analyzer.py`):
  - `ONE_SHOT`  : 다음 단어가 0개
  - `LOSING`    : 다음 단어 중 `ONE_SHOT`이 하나 이상
  - `FORCING`   : 다음 단어가 1개 이상이고 전부 `LOSING`
  - `DEFENSIVE` : 나머지
  - 이 4개 정의는 이웃의 "확정된 국소 성질"만 참조하므로(최대 2단계 깊이),
    그래프에 순환이 있어도 fixpoint 반복이나 SCC 분해 없이 3-pass로
    정확히 계산되며, `verifier.py`가 이를 전수 재검증합니다.

## 5. 알아두어야 할 점 / 조정이 필요할 수 있는 부분

1. **API 일일 요청 한도**: 표준국어대사전 오픈 API의 정확한 일일 한도는
   발급받은 인증키의 콘솔에서 확인해야 합니다(자매 서비스인 한국어기초사전은
   1일 5만 건으로 공개되어 있으나 표준국어대사전은 키 발급 시 확인 필요).
   한도에 걸리면 429로 응답하며 `collector.py`가 지수 백오프로 재시도합니다.
2. **보조 동사/보조 형용사**: 프롬프트 규칙은 "동사, 형용사"만 제외한다고
   명시하므로 `pos_filter.py`는 API의 `보조 동사/보조 형용사` 문자열은
   제외 대상에 넣지 않았습니다. 이를 동일하게 취급하려면
   `pos_filter.EXCLUDED_POS`에 추가하세요.
3. **첫 sweep 비용**: 11,172개 음절 prefix에 대해 최소 1회씩 `total` 조회가
   필요합니다. 오래 걸릴 수 있으므로 백그라운드/장시간 실행을 권장합니다.
4. `.env`는 Git에 커밋하지 마세요 (`.env.example`만 커밋).

## 6. 프로젝트 구조

```
kkeutmalitgi/
├── main.py            # CLI 엔트리포인트
├── config.py           # .env 로드 및 상수
├── collector.py         # 표준국어대사전 API 수집 (prefix 분할 페이지네이션)
├── normalizer.py        # 괄호/숫자/특수문자/자모/공백 정제 + 최종 검증
├── cleaner.py            # normalizer+pos_filter 적용, 동음이의어 통합
├── pos_filter.py          # 동사/형용사만 제외
├── dureum.py               # 두음법칙 (음절 분해 기반)
├── graph.py                 # 끝말잇기 방향 그래프 생성
├── analyzer.py                # 한방/패배/유도/방어단어 분류
├── verifier.py                 # 분류 결과 재검증
├── supabase_client.py           # Supabase 배치 upsert
├── checkpoint.py                 # 체크포인트 저장/복원
├── models.py                      # 데이터 구조
├── schema.sql                      # Supabase 테이블/인덱스 DDL
├── requirements.txt
├── .env.example
└── data/                            # raw/clean/graph/analysis 산출물 (gitignore 권장)
```
