# 배포·운영 매뉴얼

[프로젝트 개요](../README.md) · [구현 상세](implementation.md)

아래 명령은 저장소 루트에서 실행합니다. 기본 서비스명은 `testmate`이며, 호스트 포트는 `5002`, 컨테이너 포트는 `8765`입니다. `.env`와 백업에는 운영 정보가 들어갈 수 있으므로 Git에 올리지 않습니다.

## 1. 최초 배포

```bash
cp .env.example .env
# PowerShell: Copy-Item .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

실행 순서는 다음과 같습니다.

1. Python 3.11 slim 이미지에 `libgomp1`, `curl`, Python 의존성을 설치합니다.
2. 백엔드·프런트엔드·학습 산출물을 복사하고 빌드 메타데이터를 `/app/.version`에 기록합니다.
3. Entrypoint가 모델 존재 여부를 확인합니다. 누락된 경우 원본 CSV가 마운트되어 있어야 자동 학습할 수 있으며, 둘 다 없으면 오류를 출력하고 종료합니다.
4. `SEED_DEMO=1`이면 DB가 비어 있을 때만 가상 신청 3건을 생성합니다. 시드 실패는 숨기지 않고 기동 오류로 드러냅니다.
5. FastAPI 기동 과정에서 테이블 생성과 모델 로딩을 수행한 뒤 Uvicorn이 요청을 받습니다.
6. `/api/dashboard` 응답을 이용한 Docker 헬스체크가 시작됩니다.

최초 이미지 빌드에는 패키지 다운로드를 위한 네트워크가 필요합니다. 통계 차트와 Excel 내보내기는 브라우저에서 CDN의 Chart.js·SheetJS를 사용합니다. API 키가 없어도 예측과 로컬 상담·문서 점검은 동작합니다.

기본 바인딩은 `127.0.0.1`입니다. 외부 서버에 공개할 때는 TLS와 관리자 접근 제어를 구성하고 프록시 경유 또는 `BIND_ADDRESS` 변경 여부를 결정합니다. 현재 애플리케이션 자체에는 로그인·권한 검증이 없습니다.

## 2. 버전을 식별할 수 있는 배포

Git 커밋이 있는 저장소에서 빌드 직전에 실행합니다. 환경변수는 `.env` 값보다 우선합니다.

Bash:

```bash
export GIT_SHA="$(git rev-parse --short HEAD)"
export BUILD_DATE="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
export IMAGE_TAG="$GIT_SHA"
docker compose up -d --build --wait
curl -fsS http://localhost:5002/api/version
```

PowerShell:

```powershell
$env:GIT_SHA = git rev-parse --short HEAD
$env:BUILD_DATE = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$env:IMAGE_TAG = $env:GIT_SHA
docker compose up -d --build --wait
Invoke-RestMethod http://localhost:5002/api/version
```

`/api/version`의 `git`, `built_at`과 관리자 화면 푸터에서 배포 정보를 확인합니다. 이 값들은 자동으로 Git에서 추출되지 않으므로 명시적으로 주입해야 합니다. Git 메타데이터가 없는 ZIP 다운로드본은 기본값 `unknown`으로 실행하거나 식별 값을 직접 지정합니다.

운영 서버에서는 `.env`의 `IMAGE_TAG`도 선택한 릴리스 태그로 맞춥니다. 이후 점검·복구 명령에서 같은 태그를 사용하고, 갱신 전에는 아래 DB 백업을 수행합니다.

## 3. 상태·로그·자원 확인

```bash
# 컨테이너 상태와 포트
docker compose ps

# 최근 로그 및 실시간 로그
docker compose logs --tail=100 testmate
docker compose logs -f --tail=100 testmate

# CPU·메모리 등 자원 사용 확인
docker compose stats --no-stream

# 컨테이너 내부 API 점검
docker compose exec -T testmate curl -fsS http://127.0.0.1:8765/api/dashboard
docker compose exec -T testmate curl -fsS http://127.0.0.1:8765/api/version
```

- **헬스체크:** 주기 30초, 타임아웃 5초, 시작 유예 20초, 실패 기준 3회. API와 DB 조회 경로를 확인합니다. 외부 LLM·모든 예측 API를 검사하지는 않습니다.
- **재시작:** `restart: unless-stopped`. 프로세스 종료 후 재시작 정책이 적용되며, 수동으로 중지한 서비스는 중지 상태를 유지합니다. `unhealthy` 상태만으로 프로세스를 재시작하지는 않습니다.
- **로그:** Uvicorn과 초기화 출력은 컨테이너 로그로 확인합니다. `json-file` 드라이버의 `max-size=10m`, `max-file=3`으로 파일 증가를 제한합니다. 별도 중앙 수집기는 없습니다.

| 증상 | 확인과 조치 |
|---|---|
| Docker 엔진 연결 실패 | Docker Desktop/Engine 기동 여부와 `docker info` 확인 |
| 포트 충돌 | `.env`의 `HOST_PORT`를 변경하고 `docker compose up -d --wait` 실행 |
| `unhealthy` 또는 반복 기동 | `logs`에서 모델 파일·의존성·DB 접근 오류 확인. 원인을 수정한 뒤 재생성 |
| 변경한 설정이 적용되지 않음 | 환경변수 변경은 `up -d`, 소스·모델·빌드 인자 변경은 `up -d --build` 사용 |
| LLM 응답을 사용하지 않음 | API 키·모델 설정과 응답의 `llm` 상태 확인. 실패하면 로컬 처리로 계속 응답할 수 있음 |
| 통계 차트·Excel 출력 실패 | 브라우저의 CDN 접근 여부 확인 |

## 4. 데이터 저장과 서비스 중지

| 데이터 | 위치 | 수명 |
|---|---|---|
| 서비스 코드·화면·학습 산출물 | 이미지의 `/app/backend`, `/app/frontend` | 이미지 태그에 종속 |
| 접수·시료 DB | `/app/backend/data/ktl.db` | Compose의 `testmate-db` named volume에 보존 |
| 원본 학습 CSV | 필요할 때만 `./data/`에서 마운트 | 저장소·기본 이미지에 미포함 |
| 외부 보관 백업 | `./backups/` | 운영자가 별도 보관 |

```bash
# 컨테이너를 제거해도 DB 볼륨은 보존
docker compose down

# 같은 Compose 프로젝트에서 다시 기동
docker compose up -d --wait
```

`docker compose down -v`는 DB 볼륨도 삭제하므로 데이터 초기화가 목적일 때만 사용합니다. Compose의 프로젝트명(기본값은 디렉터리명)을 바꾸면 다른 볼륨이 연결됩니다. 운영 중에는 프로젝트명을 유지하거나 매번 같은 `-p` 값을 사용합니다.

`SEED_DEMO=0`은 새 데모 삽입만 막습니다. 기존 신청 데이터는 삭제하지 않습니다.

## 5. SQLite 백업·복구

### 백업

기동 중인 DB는 SQLite의 Backup API로 일관된 스냅샷을 만든 뒤 컨테이너 밖으로 복사합니다. Bash에서는 `mkdir -p backups`, PowerShell에서는 `New-Item -ItemType Directory -Force backups`로 폴더를 먼저 만듭니다.

```bash
docker compose exec -T testmate python -c "import sqlite3; from backend.db import DB_PATH; src=sqlite3.connect(DB_PATH); dst=sqlite3.connect('/tmp/testmate-backup.db'); src.backup(dst); dst.close(); src.close()"
docker compose cp testmate:/tmp/testmate-backup.db ./backups/ktl.db
docker compose exec -T testmate python -c "from pathlib import Path; Path('/tmp/testmate-backup.db').unlink()"
```

명령이 성공했는지 확인하고 백업을 날짜·배포 태그별로 보관합니다. 예시의 `backups/ktl.db`는 같은 이름의 기존 백업을 덮어쓰므로 보관용 파일은 별도 이름을 사용합니다. `.env`와 이미지 태그도 접근이 제한된 위치에 함께 기록합니다. 자동 백업 스케줄러는 구성되어 있지 않습니다.

### 복구

백업 파일을 `backups/ktl.db`에 준비하고 현재 DB를 먼저 백업합니다. 아래 절차는 서비스를 중지한 상태에서 현재 DB를 백업 시점으로 되돌립니다. 복구 대상은 같은 Compose 프로젝트의 `testmate-db` 볼륨입니다.

```bash
docker compose stop testmate
docker compose run --rm --no-deps --entrypoint python --volume ./backups:/backups:ro testmate -c "import sqlite3; from backend.db import DB_PATH; src=sqlite3.connect('file:/backups/ktl.db?mode=ro', uri=True); assert src.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'; dst=sqlite3.connect(DB_PATH); src.backup(dst); dst.close(); src.close()"
docker compose up -d --wait
docker compose exec -T testmate curl -fsS http://127.0.0.1:8765/api/dashboard
```

복구 명령이 실패하면 로그와 백업 파일을 확인한 뒤 다음 단계로 진행합니다. 이 절차는 소규모 SQLite 배포를 위한 수동 운영 절차이며, 무중단 복구를 제공하지 않습니다.

## 6. 재배포와 이전 이미지로 복귀

새 코드·모델로 빌드할 때는 고유한 `IMAGE_TAG`, `GIT_SHA`, `BUILD_DATE`를 지정하고 2절의 배포 명령을 실행합니다. 기본 구성은 모델을 호스트에서 덮어쓰지 않으므로 코드와 모델이 같은 이미지로 배포됩니다. DB는 유지됩니다.

이전 이미지가 해당 호스트에 남아 있다면 `.env`의 `IMAGE_TAG`를 이전 태그로 바꾸고 실행합니다. 현재 셸에 `IMAGE_TAG` 환경변수가 있으면 같은 이전 태그로 함께 바꿔야 합니다.

```bash
docker compose up -d --no-build --wait
docker compose exec -T testmate curl -fsS http://127.0.0.1:8765/api/version
```

이전 이미지가 없으면 해당 Git 버전과 모델로 다시 빌드해야 합니다. 이미지 복귀는 DB를 과거 상태로 되돌리지 않습니다. 현재는 DB 마이그레이션 도구가 없으므로 스키마를 변경하는 릴리스는 호환성을 검토하고 필요한 경우 5절의 백업으로 복구합니다.

## 7. 모델 재학습

재학습이 필요한 경우에만 원본 CSV를 `data/통합_시험접수_현황.csv`에 준비합니다. 필수 컬럼과 학습 범위는 [구현 상세](implementation.md)를 참고합니다. 아래 명령은 호스트의 `backend/artifacts/`를 덮어쓰므로 실행 전 기존 산출물을 보관합니다.

```bash
# 이미 빌드한 서비스 이미지로 학습 작업만 실행
docker compose run --rm --no-deps --entrypoint python --volume ./data:/app/data:ro --volume ./backend/artifacts:/app/backend/artifacts testmate backend/train.py

# 갱신된 모델을 새 이미지에 포함해 배포
docker compose up -d --build --wait
```

학습 스크립트가 갱신하는 파일은 모델, 분류 매핑, 전역 통계와 분류별 처리기간 집계입니다. `05_...`부터 `12_...`까지의 업무량 통계 CSV를 재생성하는 파이프라인은 현재 학습 스크립트에 포함되어 있지 않습니다. 모델 데이터와 업무량 집계를 함께 갱신해야 할 때는 별도의 집계 작업이 필요합니다.

