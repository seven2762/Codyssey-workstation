# A3-1 · OpenCV 문서 스캐너

사진에서 문서 네 모서리를 찾아 정면으로 펴고 흑백 PNG로 저장한다. [분석 보고서](REPORT.md)에서 표준 원본 20장의 성공률과 실패 원인을 볼 수 있다.

[발표 노트](PRESENTATION.md)에는 1분 설명문, 시연 순서와 예상 질문을 정리했다.

## 처음 실행할 때

Python 3.8 이상과 데스크톱 환경을 사용한다. 아래 명령은 저장소의 `a3-1` 폴더에서 실행한다. 검증 환경은 macOS, Python 3.9.6, OpenCV 5.1.0, NumPy 2.0.2, Matplotlib 3.9.4다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
curl -fL https://download.codyssey.kr/cv19_test_images.zip -o cv19.zip
python prepare.py cv19.zip
python scanner.py data/15.png --format card
```

공식 ZIP의 체크섬과 파일 순서를 확인해 `data/01.png`부터 `20.png`까지 저장한다. 이미 준비한 폴더에서는 가상환경 활성화 후 스캐너만 실행하면 된다. 별도 사진은 ZIP 없이 사용할 수 있다.

## 조작법

- `python scanner.py` 실행 후 사진 경로를 입력하거나 `python scanner.py "사진 경로.jpg"`로 바로 연다.
- 원본, 흑백·블러, Canny, 윤곽선, 스캔 결과 창이 열린다. 4번 창에서 빨간 선과 노란 점이 종이 바깥쪽을 따르는지 먼저 본다.
- Controls에서 블러와 두 임계값을 바꾼다. 블러 눈금 n은 홀수 커널 2n+1이다. High가 Low 이하이면 실제 High는 Low+1이다. 적용값은 창의 숫자로 확인한다.
- `s`로 현재 스캔을 `output/`에 저장한다. `q`나 Esc로 종료한다. 미검출 시 저장하지 않는다.
- 출력 규격은 `--format a4`(기본), `landscape`, `receipt`, `card` 중 직접 선택한다. 규격이 맞지 않으면 글자가 늘어날 수 있다.
- `python scanner.py --camera`로 웹캠을 연다. OS에서 카메라 사용 권한이 필요하며 키 조작은 같다.

## 재현과 테스트

```bash
python scanner.py data/09.png --format receipt --params 5 20 60 --no-gui
python -m unittest -v
python evaluate.py
```

GUI 없는 실행은 `output/09_scan.png`처럼 같은 이름의 결과를 갱신한다. 검출 실패 시 종료 코드는 1이다. 평가 스크립트는 원본을 변경하지 않는다.

| 파일 | 용도 |
|---|---|
| [scanner.py](scanner.py) | 검출, 직접 구현한 좌표 정렬, 투시 변환, 이진화, 화면 조작 |
| [cases.csv](cases.csv) | 장면별 조명·각도·배경, 수동 기준점과 출력 규격 |
| [evaluate.py](evaluate.py) | 히스토그램, 설정 5개 비교, 통제된 기울기 실험 |
| [scores.csv](results/scores.csv) | 원본별 밝기, 성공 여부, 최대 오차, 엣지 픽셀 수 |
| [tilt.csv](results/tilt.csv) | 별도 각도 실험 결과 |
| `output/review/` | 로컬 검토용 윤곽선·엣지·변환 결과. 오검출 후보도 포함 |

원본, 개별 스캔, 가상환경은 Git에 포함하지 않는다. 과제 범위에서 보너스인 직접 구현한 가우시안 필터, 자동 종횡비 결정, PDF 출력은 제외했다.
