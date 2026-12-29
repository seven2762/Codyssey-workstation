# A3-1 · OpenCV 문서 스캐너

사진에서 문서 네 모서리를 찾아 정면으로 펴고 흑백 PNG로 저장한다. 표준 원본 20장에서 9장을 올바르게 변환했다. 사각형이 검출돼도 문서 내부의 표만 선택하면 실패로 판정했다.

처음이라면 **[사진 한 장으로 이해하기](PRESENTATION.md#사진-한-장으로-이해하기)**에서 작은 모눈표로 문서 경계를 찾아보자. [선행지식](PRESENTATION.md#선행지식)과 [전문 용어 해설](PRESENTATION.md#전문-용어-해설)은 필요한 부분을 찾아 읽으면 된다.

코드의 실행 순서와 설계 이유는 [scanner.py 함수별 해설](PRESENTATION.md#함수별-해설)에서 15번 명함 예시로 따라갈 수 있다. 발표를 준비할 때는 [1분 설명과 시연 순서](PRESENTATION.md#1분-설명), 평가 근거가 필요할 때는 [분석 보고서](REPORT.md)를 참고한다.

## 빠른 실행

Python 3.8 이상의 내장 `venv`와 `pip`를 사용한다. 아래 명령은 macOS 터미널 기준이며, 저장소 위치가 다르면 첫 줄을 실제 과제 폴더 경로로 바꾼다.

**처음 설치할 때** 프로젝트 폴더 안에 가상환경을 만들고 [requirements.txt](requirements.txt)의 패키지를 설치한다.

```bash
cd ~/Desktop/Codyssey-workstation/a3-1
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

**다음에 새 터미널을 열 때**는 폴더 이동과 활성화만 하면 된다. 아래 실행 예시는 모두 가상환경이 활성화된 상태를 기준으로 한다.

```bash
cd ~/Desktop/Codyssey-workstation/a3-1
source .venv/bin/activate
```

**표준 사진이 이미 있으면** 다음 한 줄로 명함 스캔을 시작한다.

```bash
python scanner.py data/15.png --format card
```

**처음 내려받은 저장소라면** 아래 명령으로 [공식 테스트셋](https://download.codyssey.kr/cv19_test_images.zip)을 한 번 준비한다. `prepare.py`는 ZIP의 SHA-256 체크섬이 일치할 때만 내부 순서대로 `data/01.png`부터 `data/20.png`까지 저장한다.

```bash
curl -fL https://download.codyssey.kr/cv19_test_images.zip -o cv19.zip
python prepare.py cv19.zip
python scanner.py data/15.png --format card
```

**개인 사진을 스캔할 때는** ZIP 없이 `python scanner.py`를 실행하고 사진 경로를 입력한다. 파일 이름에 공백이 있으면 `python scanner.py "사진 경로.jpg"`처럼 따옴표로 묶는다.

## 가상환경 관리

- 설치 목록은 `requirements.txt`에서 관리한다. OpenCV는 사진 처리와 GUI, NumPy는 배열 연산, Matplotlib은 평가 그래프에 사용한다.
- 패키지 목록이 바뀌면 활성화한 상태에서 `python -m pip install -r requirements.txt`를 다시 실행한다. `python -m pip check`로 의존성 충돌을 확인할 수 있다.
- 활성화를 생략하고 `.venv/bin/python scanner.py data/15.png --format card`처럼 직접 실행해도 된다. IDE에서 선택할 인터프리터는 `a3-1/.venv/bin/python`이다.
- 작업이 끝나면 `deactivate`로 가상환경에서 나온다. `.venv/`는 각 컴퓨터에서 생성하며 Git에 올리지 않는다.

검증 환경은 macOS, Python 3.9.6, OpenCV 5.1.0, NumPy 2.0.2, Matplotlib 3.9.4다. requirements.txt에는 과제에서 요구하는 최소 버전을 지정했다.

## 조작법

- 원본, 흑백·블러, Canny, 윤곽선, 스캔 결과 창이 열린다. 4번 창에서 빨간 선과 노란 점이 종이 바깥쪽을 따르는지 먼저 본다.
- Controls에서 블러와 두 임계값을 바꾼다. 블러 눈금 n은 홀수 커널 2n+1이다. High가 Low 이하이면 실제 High는 Low+1이다. 적용값은 창의 숫자로 확인한다.
- `s`로 현재 스캔을 `output/`에 저장한다. `q`나 Esc로 종료한다. 미검출 시 저장하지 않는다.
- 출력 규격은 `--format a4`(기본), `landscape`, `receipt`, `card` 중 직접 선택한다. 규격이 맞지 않으면 글자가 늘어날 수 있다.
- `python scanner.py --camera`로 웹캠을 연다. OS에서 카메라 사용 권한이 필요하며 키 조작은 같다.

## 오류가 날 때

| 상황 | 확인하거나 다시 시도할 일 |
|---|---|
| 사진을 읽지 못함 | 파일 경로와 읽기 권한을 확인한다. 손상된 표준 사진은 공식 ZIP으로 다시 준비한다. |
| 블러 또는 Canny 설정 오류 | `--params 5 20 60`으로 다시 실행한다. 첫 값은 1~31의 홀수이고 나머지 두 값은 0~255에서 작은 값이 먼저다. |
| 창이 열리지 않음 | 데스크톱 환경인지 확인한다. 파일 입력은 `--no-gui`로도 처리할 수 있다. |
| 저장 실패 | 터미널에 표시된 경로의 쓰기 권한과 저장 공간을 확인한다. 스캔본은 임시 파일에 먼저 기록하므로 쓰기 실패 시 기존 파일이 유지된다. 창에서는 `s`로 재시도할 수 있다. |
| 웹캠을 열거나 읽지 못함 | 카메라 연결과 OS 권한을 확인한 뒤 다시 실행한다. |
| 평가 중단 | 오류에 표시된 사진 번호와 `cases.csv`의 순서, 규격, 기준점을 확인한다. 입력 오류를 검출 실패로 집계하지 않는다. |

스캐너 종료 코드는 정상 완료 0, 파일 오류 또는 창 없는 실행의 미검출 1, 잘못된 인자 2, 실행 중 Ctrl+C로 취소한 경우 130이다.

## 재현과 테스트

```bash
python -m pip check
python -m unittest -v
python scanner.py data/09.png --format receipt --params 5 20 60 --no-gui
python evaluate.py
```

단위 테스트는 표준 사진 없이 실행할 수 있다. 마지막 두 명령에는 표준 사진이 필요하다. GUI 없는 실행은 `output/09_scan.png`처럼 같은 이름의 결과를 갱신한다. 검출 실패 시 종료 코드는 1이다. 평가 스크립트는 원본을 유지하고 `results/`의 표와 그래프를 다시 만든다.

| 파일 | 용도 |
|---|---|
| [scanner.py](scanner.py) | 검출, 직접 구현한 좌표 정렬, 투시 변환, 이진화, 화면 조작 |
| [cases.csv](cases.csv) | 장면별 조명·각도·배경, 수동 기준점과 출력 규격 |
| [evaluate.py](evaluate.py) | 히스토그램, 설정 5개 비교, 통제된 기울기 실험 |
| [scores.csv](results/scores.csv) | 원본별 밝기, 성공 여부, 최대 오차, 엣지 픽셀 수 |
| [tilt.csv](results/tilt.csv) | 별도 각도 실험 결과 |
| `output/review/` | 로컬 검토용 윤곽선·엣지·변환 결과. 오검출 후보도 포함 |

원본, 개별 스캔, 가상환경은 Git에 포함하지 않는다. 보너스인 가우시안 필터 직접 구현, 자동 종횡비 결정, PDF 출력은 제외했다.
