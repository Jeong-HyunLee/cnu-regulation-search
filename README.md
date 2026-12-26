# cnu-regulation-search

충남대학교(CNU) 대학규정, 산학협력단 규정, 국가 연구개발 관련 법령을 자동 수집하고 SQLite FTS5 전문검색 인덱스를 구축하는 CLI 도구입니다. GitHub Actions로 수집과 인덱싱을 실행할 수 있습니다.

## 설치

```bash
# PyPI (향후)
pip install cnu-regulation-search

# 소스에서 설치
git clone https://github.com/YOUR_USER/cnu-regulation-search.git
cd cnu-regulation-search
pip install -e .
```

## 사용법

### 규정 검색

```bash
# 기본 검색
cnu-search -q "연구비 집행"

# 소스 필터 (iuc=산학협력단, univ=대학규정, law=국가법령)
cnu-search -q "연구윤리" -s iuc

# JSON 출력
cnu-search -q "계약학과" --json

# 결과 수 제한
cnu-search -q "안전보건" -l 5
```

### 규정 수집

```bash
# 산학협력단 규정 수집 (API 키 불필요)
cnu-collect --source iuc

# 대학규정 수집 (law.go.kr API 키 필요)
cnu-collect --source univ --oc YOUR_API_KEY

# 국가법령 수집
cnu-collect --source law --oc YOUR_API_KEY

# 전체 수집
cnu-collect --source all --oc YOUR_API_KEY
```

### 인덱스 빌드

```bash
cnu-build-index
```

수집 후 반드시 인덱스를 재빌드해야 검색에 반영됩니다.

## 데이터 디렉토리

기본 위치: `~/.cnu-regulations/`

환경변수 `CNU_REG_DATA_DIR`로 변경 가능합니다.

```
~/.cnu-regulations/
  texts/    # 추출된 규정 텍스트 (.txt)
  pdfs/     # 다운로드된 원본 PDF (산학협력단)
  index.db  # SQLite FTS5 검색 인덱스
```

## GitHub Actions 수집

Actions 탭에서 `Weekly Regulation Collection`을 직접 실행합니다. 매주 자동으로 돌리려면 `.github/workflows/weekly-collect.yml`의 주석에 있는 `schedule`을 켜십시오. 산학협력단 규정은 API 키 없이 수집됩니다.

대학규정과 국가법령 수집을 위해서는 Repository Settings > Secrets에 `LAW_GO_KR_OC`를 설정하십시오.

수집된 `texts/`, `index.db`는 저장소에 커밋되므로, clone만으로 검색이 가능합니다.

## law.go.kr API 키

1. https://open.law.go.kr 회원가입
2. Open API 사용 신청
3. OC 값 = 등록한 이메일 ID
4. IP/도메인 등록

환경변수 `LAW_GO_KR_OC` 또는 `--oc` 인자로 전달합니다.

## 테스트

```bash
pip install -e ".[test]"
python -m pytest -q
```

## 라이선스

MIT
