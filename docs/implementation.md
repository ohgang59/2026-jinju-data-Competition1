# 구현 상세

[프로젝트 개요](../README.md) · [배포·운영 매뉴얼](operations.md)

## 요청 처리 구조

1. 신청자·관리자 화면의 Vanilla JavaScript가 같은 호스트의 `/api/*`를 호출합니다.
2. [app.py](../backend/app.py)가 Pydantic으로 요청을 파싱하고 예측·추천·통계·업무 관리 모듈을 호출합니다.
3. [predictor.py](../backend/predictor.py)의 공유 예측 인스턴스가 모델과 통계를 메모리에 읽습니다. SHAP 설명기는 최초 설명 요청 시 생성합니다.
4. 신청 정보와 시료는 [db.py](../backend/db.py)의 SQLAlchemy 모델로 SQLite에 저장합니다. HTTP 요청별 세션은 요청 종료 시 닫습니다.
5. 화면은 API 결과를 렌더링합니다. 관리자 KPI는 5초마다 갱신하고, 알림·집중 분야는 별도 조회로 표시합니다.

## 예측과 추천

### 학습

[train.py](../backend/train.py)는 다음 과정을 수행합니다.

- CSV의 접수일자·처리일수를 변환하고, 유효한 날짜와 `0 ≤ 처리일수 ≤ 365`인 행을 사용합니다.
- 사업구분·중분류·소분류·요일·월·분기를 범주형 피처로, 연도·월일·연중일·월총접수량·사업구분별 월접수량을 수치형 피처로 구성합니다.
- `log1p(처리일수)`를 타깃으로 LightGBM 회귀 모델을 학습합니다. 마지막 12개월을 검증 구간으로 나누며 early stopping을 사용합니다.
- 모델, 분류 매핑, 검증 MAE, 전역·분류별 통계를 `backend/artifacts/`에 저장합니다.

| 보관된 산출물에서 확인한 항목 | 값 | 근거 |
|---|---|---|
| 분류별 학습 집계 건수 합계 | 1,166,203건 | [biz_stats.csv](../backend/artifacts/biz_stats.csv)의 `count` 합계 |
| 모델에 저장된 월별 집계 범위 | 2006-01 ~ 2023-02 | [global_stats.json](../backend/artifacts/global_stats.json) |
| Best iteration | 146 | [category_maps.json](../backend/artifacts/category_maps.json) |
| 저장된 검증 MAE | 약 27.23일 | 같은 파일의 `test_mae` |
| 업무량 차트용 월별 집계 범위 | 2012-05 ~ 2023-02 | [05_monthly_count.csv](../backend/artifacts/05_monthly_count.csv) |

이 값들은 포함된 학습 산출물에 기록된 결과입니다. 원본 CSV는 저장소에 포함되어 있지 않으므로 현재 코드로 전체 학습·평가를 다시 수행한 결과와 구분합니다. 월별 집계 피처는 시간 분할 전에 계산되므로, 실제 접수 시점에 알 수 있는 정보만 사용하는 검증은 추가 설계가 필요합니다.

### 추론·설명·추천

- 학습 시 저장한 범주 순서로 입력을 구성하고 LightGBM 출력에 `expm1`을 적용합니다. 학습 범위 밖 분류는 해당 컬럼의 첫 범주로 대체되므로 `/api/catalog`의 분류를 선택하는 흐름을 사용합니다.
- 입력 월의 집계가 없으면 전체 월평균 접수량을 대체값으로 사용합니다. 따라서 미래 월별 혼잡도를 실시간 접수량으로 계산하는 모델은 아닙니다.
- 처리기간 범위는 예측값과 과거 표준편차로, 신뢰도는 표본 수와 편차로 계산한 휴리스틱입니다. 통계적으로 보정된 80% 예측구간이나 확률로 해석하지 않습니다.
- SHAP은 로그 공간에서 피처 기여도를 분해합니다. 상위 피처와 기준값을 API로 반환하고 관리자 화면에 표시합니다.
- [recommender.py](../backend/recommender.py)는 기본 21일 범위의 평일 후보를 예측하고, 빠른 완료·안정성·혼잡 회피·마감 충족 가중치로 정렬합니다.
- 완료일 계산은 주말을 제외하며 공휴일은 반영하지 않습니다. 학습 타깃의 처리일수와 영업일 기준 완료일 환산의 정합성은 실제 운영 데이터로 추가 검증해야 합니다.

## 관리자 업무 관리

| 영역 | 구현 |
|---|---|
| 신청과 시료 | `applications`와 `samples`의 1:N 관계, 신청 삭제 시 시료 관계 정리 |
| KPI | 오늘·이번 달 접수, 대기·완료·전체 건수 집계 |
| 지연·임박 알림 | 미완료 건 중 예상 완료일 경과 건, 예상 완료일까지 0~3일 남은 건 |
| 이상치 | 완료 건의 실제 소요일과 예측값 차이를 과거 표준편차와 비교 |
| 업무량 예측 | 최근 12개월의 계절 조정 수준 × 월별 계절 인자. 보관된 시계열 마지막 월 다음부터 전망 |
| 집중 분야 | 다음 달의 과거 접수 비중을 연평균과 비교해 사업·중분류 후보 정렬 |
| 병목 API | 대기 건수·평균 예측일수·과거 편차를 가중 합산 |
| 인력 시뮬레이션 API | 인원·일일 처리량·우선 처리 건수를 입력받아 가정에 따른 처리기간 비교 |
| DB 콘솔 | 셀 수정·행 삭제, UTF-8 BOM CSV와 SheetJS 기반 Excel 출력 |

업무량 전망은 포함된 과거 집계 자료에 기반합니다. 현재 날짜를 기준으로 최신 데이터가 자동 수집되는 구조는 아닙니다. 병목 점수와 인력 시뮬레이션은 운영 의사결정을 돕는 계산식이며 실측 효율 개선 수치를 의미하지 않습니다.

## 상담과 서류 점검

[agent.py](../backend/agent.py)는 질문에서 분류·날짜·우선순위를 추출하고 실제 예측·추천 결과로 답변을 구성합니다. API 키가 없으면 정규식과 템플릿을 사용합니다. 키를 설정하면 [ai_client.py](../backend/ai_client.py)가 외부 API로 슬롯 추출과 답변 구성을 요청하며, 호출에 실패하면 로컬 로직을 사용합니다.

[decision_support.py](../backend/decision_support.py)의 서류 점검은 텍스트 추출 → 필수 항목 확인 → [샘플 지식베이스](../backend/rag_knowledge.py) 검색 → 위험도·보완 안내 순서로 처리합니다. 검색은 키워드·토큰 점수 기반이며 벡터 DB를 사용하지 않습니다. LLM은 선택적으로 결과를 보완합니다.

텍스트와 DOCX를 읽고 PDF는 간단한 텍스트 추출만 시도합니다. OCR과 범용 PDF 파서는 포함되어 있지 않습니다. 지식베이스는 데모용 예시 기준이며 공식 심사 결과를 제공하는 기능이 아닙니다. 업로드 문서는 점검 과정에서 읽으며 별도 파일 저장 기능은 없습니다.

## 주요 API

정확한 요청·응답 스키마는 실행 후 [Swagger UI](http://localhost:5002/docs)에서 확인합니다.

| 메서드 | 경로 | 역할 |
|---|---|---|
| GET | `/api/catalog` | 사업구분 → 중분류 → 소분류 목록 |
| POST | `/api/predict`, `/api/explain` | 처리일수·완료일 예측, SHAP 설명 |
| POST | `/api/recommend` | 접수일 후보 추천 |
| POST | `/api/deadline-success`, `/api/risk-explain` | 마감 위험 추정과 원인 설명 |
| POST | `/api/agent/optimize` | 마감·서류 위험을 반영한 신청 계획 |
| POST | `/api/chat` | 자연어 상담 |
| POST | `/api/document-review` | 파일·분류 정보를 이용한 서류 점검 |
| GET / POST | `/api/applications` | 신청 목록·생성 |
| GET / PATCH / DELETE | `/api/applications/{id}` | 신청 조회·수정·삭제 |
| POST | `/api/applications/{id}/complete` | 완료 처리 |
| GET | `/api/applications/{id}/explain` | 저장된 신청의 예측 근거 |
| GET | `/api/dashboard`, `/api/alerts` | 업무 현황·지연·임박·이상치 |
| GET | `/api/stats/{biz,mid,sub,monthly,yearly,seasonality}` | 분류별·시계열 통계 |
| GET | `/api/forecast/{overall,hotspots,biz-heat,biz-yoy,biz-series}` | 업무량 전망·집중 분야·추이 |
| GET | `/api/ops/bottlenecks` | 병목 후보 점수 |
| POST | `/api/ops/simulate` | 인력 배정 시뮬레이션 |
| GET | `/api/version` | API 버전·Git SHA·빌드 시각 |

`{biz,mid,...}` 표기는 여러 개의 개별 엔드포인트를 묶어 적은 것입니다.

## 로컬 Python 실행

Docker와 동일한 Python 3.11 환경을 권장합니다.

```bash
python -m venv .venv
source .venv/bin/activate
# PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m backend.seed
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

로컬 Python 실행 주소는 `http://localhost:8765`이며 Docker의 기본 호스트 포트 `5002`와 다릅니다. 기본 DB는 `backend/data/ktl.db`에 생성되며, 필요하면 `KTL_DB_PATH` 환경변수로 변경할 수 있습니다. 빈 DB로 시작하려면 `backend.seed` 실행을 생략합니다.

재학습에 필요한 CSV 컬럼은 `사업구분명`, `단위사업중분류명`, `단위사업소분류명`, `접수일자`, `처리일수`입니다. [운영 매뉴얼](operations.md)의 별도 학습 명령을 사용하면 기본 서비스 이미지에 원본 CSV를 넣지 않고 산출물을 갱신할 수 있습니다.

