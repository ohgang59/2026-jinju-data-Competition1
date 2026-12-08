# KTL TestMate

> **시험 접수부터 처리기간 예측, 관리자 업무 관리, Docker 배포까지 연결한 웹 서비스**
>
> 주소 : https://ohgang59.github.io/ktl-mate/

시험 신청자는 처리기간과 접수일을 비교하고, 관리자는 접수 현황·지연 건·업무량을 확인할 수 있습니다. FastAPI가 REST API와 정적 화면을 함께 제공하며, 학습된 LightGBM 모델을 Docker 이미지에 포함해 원본 학습 데이터 없이 실행할 수 있습니다.

**구현 범위:** 신청자·관리자 화면 → API·DB → 예측·추천 → 컨테이너 배포 → 상태 확인·로그·데이터 보존·버전 추적

[Docker 실행](#docker로-실행) · [운영 매뉴얼](docs/operations.md) · [구현 상세](docs/implementation.md)

## Docker 배포와 시스템 관리

| 관리 영역 | 구현 내용 | 확인할 코드 |
|---|---|---|
| 실행 환경 구성 | Python 3.11 slim 기반 이미지, LightGBM용 `libgomp1`, 의존성 설치 레이어와 소스 복사 분리 | [Dockerfile](Dockerfile) |
| 서비스 배포 | 프런트엔드·API·모델을 하나의 이미지로 패키징, Compose로 포트·환경변수·볼륨 관리 | [docker-compose.yml](docker-compose.yml) |
| 기동 자동화 | 모델 존재 확인 → 선택적 데모 시드 → Uvicorn 실행. `exec`로 서버에 종료 신호 전달 | [entrypoint.sh](entrypoint.sh) |
| 상태 확인과 재시작 | 30초마다 API 헬스체크, 프로세스 종료 시 `unless-stopped` 정책 적용 | [Dockerfile](Dockerfile), [Compose](docker-compose.yml) |
| 데이터 영속화 | SQLite를 `testmate-db` named volume에 저장해 컨테이너 재생성과 DB 수명 분리 | [db.py](backend/db.py), [Compose](docker-compose.yml) |
| 로그 관리 | 표준출력 기반 서버 로그, 파일당 10MB·최대 3개 로테이션 | [Dockerfile](Dockerfile), [Compose](docker-compose.yml) |
| 배포 버전 추적 | 빌드 시 Git SHA·UTC 빌드 시각 주입 → `/api/version` → 관리자 화면 푸터 표시 | [app.py](backend/app.py), [version.js](frontend/admin/version.js) |
| 설정·데이터 분리 | API 키는 실행 환경변수로 전달. 원본 CSV·DB·백업·개인 Docker 설정은 Git과 이미지에서 제외 | [.env.example](.env.example), [.gitignore](.gitignore), [.dockerignore](.dockerignore) |
| 운영 절차 | 상태 점검, 장애 확인, 재배포·이전 이미지 복귀, SQLite 백업·복구 명령 정리 | [운영 매뉴얼](docs/operations.md) |

헬스체크는 상태를 표시하고, 재시작 정책은 컨테이너 프로세스가 종료될 때 작동합니다. `unhealthy` 표시만으로 자동 재시작되는 구성은 아닙니다.

## 시스템 구조

```mermaid
flowchart TB
    Browser["브라우저 · 신청자 / 관리자"] -->|"HTTP · 기본 localhost:5002"| API
    subgraph Container["Docker 컨테이너 · 내부 포트 8765"]
        API["FastAPI / Uvicorn"] --> UI["HTML · CSS · JavaScript"]
        API --> Predict["LightGBM 예측 · SHAP 설명 · 접수일 추천"]
        API --> Ops["통계 · 업무량 예측 · 지연 알림 · 병목 분석"]
        API --> Agent["상담 · 서류 점검"]
        Predict --> Artifacts["이미지에 포함된 모델 · 분류 매핑 · 집계 통계"]
        Ops --> Artifacts
        Agent --> Predict
        Agent --> KB["샘플 지식베이스 · 키워드 검색"]
        API --> ORM["SQLAlchemy"]
    end
    ORM --> DB[("SQLite · named volume")]
    Agent -. "API 키 설정 시" .-> LLM["외부 LLM API"]
    Health["Docker HEALTHCHECK"] -->|"/api/dashboard"| API
```

단일 서비스 구성으로 화면과 API의 배포 단위를 통일했습니다. 모델은 이미지에 고정하고, 실행 중 변경되는 접수 데이터만 외부 볼륨에 저장합니다. 따라서 코드·모델은 이미지 태그로 관리하고, DB는 별도로 백업할 수 있습니다.

## Docker로 실행

Docker Engine 또는 Docker Desktop과 Docker Compose가 필요합니다. 저장소를 내려받은 디렉터리에서 실행합니다.

```bash
docker compose up -d --build --wait
docker compose ps
```

기본 주소는 **[http://localhost:5002](http://localhost:5002)** 입니다. 원본 CSV와 API 키 없이 실행되며, 빈 DB에는 가상 데모 신청 3건이 생성됩니다.

| 화면 | 주소 | 확인할 기능 |
|---|---|---|
| 시작 화면 | [localhost:5002](http://localhost:5002/) | 신청자·관리자 진입 |
| 신청자 | [/applicant/](http://localhost:5002/applicant/) | 신청 접수, 처리기간·마감 위험 예측, 접수일 추천, 상담, 서류 점검 |
| 관리자 | [/admin/](http://localhost:5002/admin/) | 접수·처리 현황, 지연·임박 알림, 신청 상세와 SHAP 설명 |
| DB 콘솔 | [/admin/db.html](http://localhost:5002/admin/db.html) | 인라인 수정·삭제, CSV·Excel 내보내기 |
| 통계 콘솔 | [/admin/stats.html](http://localhost:5002/admin/stats.html) | 분류별 통계, 계절성, 업무량 전망, 이상치 |
| API 문서 | [/docs](http://localhost:5002/docs) | 요청·응답 스키마와 API 실행 |

설정을 바꾸려면 `.env.example`을 `.env`로 복사합니다.

```bash
cp .env.example .env
# PowerShell: Copy-Item .env.example .env
```

| 환경변수 | 기본값 | 용도 |
|---|---|---|
| `HOST_PORT` | `5002` | 호스트 접속 포트. 컨테이너 내부는 `8765` |
| `BIND_ADDRESS` | `127.0.0.1` | 기본 접속 범위는 로컬 호스트 |
| `SEED_DEMO` | `1` | `0`이면 데모 데이터 생성 생략. 기존 데이터는 유지 |
| `IMAGE_TAG` | `latest` | 빌드·실행할 이미지 태그 |
| `GIT_SHA`, `BUILD_DATE` | `unknown` | 빌드 시 명시적으로 주입하는 배포 식별 정보 |
| `OPENAI_API_KEY` | 빈 값 | 선택적 LLM 연동. 미설정 시 로컬 규칙 기반 처리 |
| `AI_MODEL` | `gpt-4.1-mini` | 외부 LLM 모델명 |
| `OPENAI_BASE_URL`, `AI_PROVIDER` | [.env.example](.env.example) 참고 | API 엔드포인트·표시용 제공자 이름 |

환경변수를 수정한 뒤에는 `docker compose up -d --wait`로 컨테이너를 재생성합니다. 빌드 정보 변경은 이미지 재빌드가 필요합니다.

## 서비스와 관리 기능 구현

| 기능 | 처리 방식 | 주요 모듈 |
|---|---|---|
| 처리기간 예측·근거 | 시험 분류·접수 날짜·과거 월별 접수량으로 LightGBM 추론, SHAP으로 피처 기여도 제공 | [predictor.py](backend/predictor.py) |
| 접수일 추천 | 기간 내 평일 후보를 예측하고 빠른 완료·안정성·혼잡 회피·마감 충족 가중치로 정렬 | [recommender.py](backend/recommender.py) |
| 신청·처리 관리 | 신청과 시료 관계를 DB에 저장, 상세 조회·부분 수정·완료 처리·삭제 API 제공 | [app.py](backend/app.py), [db.py](backend/db.py) |
| 관리자 모니터링 | KPI를 5초마다 갱신, 지연·3일 이내 임박·예측 대비 이상치를 화면에 표시 | [script.js](frontend/admin/script.js), [app.py](backend/app.py) |
| 업무량 전망 | 과거 월별 집계의 계절성과 최근 수준으로 접수량 예측, 다음 달 집중 분야 산출 | [forecast.py](backend/forecast.py) |
| 병목·인력 시뮬레이션 API | 대기 건수·예상 기간·과거 편차로 병목 점수 계산, 인력·처리량 가정에 따른 소요기간 비교 | [decision_support.py](backend/decision_support.py) |
| 상담·서류 점검 | 키워드 기반 지식 검색·필수 항목 검사, API 키가 있으면 LLM 추출·답변 보완, 호출 실패 시 로컬 처리 | [agent.py](backend/agent.py), [ai_client.py](backend/ai_client.py), [rag_knowledge.py](backend/rag_knowledge.py) |
| 화면·내보내기 마스킹 | 이름·전화·이메일 마스킹 상태를 관리자 화면과 CSV·Excel 출력에 반영 | [mask.js](frontend/admin/mask.js), [db.js](frontend/admin/db.js) |

모델의 입력·학습 방식, API 목록, 데이터 범위는 [구현 상세](docs/implementation.md)에 정리했습니다.

## 저장소 구성

```text
.
├── README.md                  # 프로젝트 개요·배포·운영 구현
├── Dockerfile                 # 실행 환경·빌드 메타데이터·헬스체크
├── docker-compose.yml         # 서비스·환경변수·DB 볼륨·로그 정책
├── entrypoint.sh               # 모델 확인·데모 시드·서버 기동
├── .env.example               # 비밀값 없는 설정 예제
├── .gitignore / .dockerignore  # 공개 파일과 이미지 빌드 범위
├── .gitattributes             # 셸 스크립트 LF 줄바꿈 유지
├── requirements.txt
├── docs/
│   ├── operations.md          # 배포·점검·백업·복구·재학습 절차
│   └── implementation.md      # 모듈별 구현·API·모델 상세
├── backend/
│   ├── app.py / db.py / seed.py
│   ├── predictor.py / train.py / recommender.py
│   ├── agent.py / ai_client.py / rag_knowledge.py
│   ├── decision_support.py / stats.py / forecast.py
│   └── artifacts/             # 실행에 필요한 모델·매핑·집계 통계
└── frontend/
    ├── index.html
    ├── applicant/             # 신청자 화면
    └── admin/                 # 관리자·DB·통계 화면
```

공개 대상은 서비스 소스, 실행에 필요한 학습 산출물, 배포 설정, 문서입니다. 원본 데이터(`data/`), 실행 DB(`backend/data/`), 백업(`backups/`), `.env`, 개인 Docker 설정, 캐시는 포함하지 않습니다.

## 현재 적용 범위

- 단일 컨테이너·SQLite 기반 데모입니다. 관리자 로그인·권한 분리·TLS·중앙 로그 수집·CI/CD는 현재 구성에 포함되어 있지 않습니다. 외부 공개 배포에는 해당 구성이 추가로 필요하며, 기본 포트는 로컬에만 바인딩합니다.
- 개인정보 마스킹은 화면·내보내기 기능입니다. API 응답과 DB에는 원본 값이 있으므로 접근 통제를 대신하지 않습니다. LLM을 활성화하면 질문·추출한 문서 내용 등이 외부 API로 전달됩니다.
- 예측 범위·신뢰도·마감 확률과 인력 배정 효과는 휴리스틱 추정입니다. 서류 점검은 샘플 기준을 사용하며, OCR은 구현되어 있지 않습니다.
- 보관된 모델의 검증 MAE는 약 **27.23일**입니다. 저장된 평가값이며, 이 저장소에 원본 학습 데이터가 없어 재학습 평가는 별도로 수행해야 합니다. 세부 한계는 [구현 상세](docs/implementation.md)를 참고하세요.

