"""Canny 윤곽선과 밝은 영역을 이용한 문서 스캐너."""
import argparse
import math
import os
import sys
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import cv2 as cv
import numpy as np

# 사용자가 선택하는 고정 출력 크기 (가로, 세로)
SIZES = {'a4': (990, 1400), 'landscape': (1400, 990),
         'receipt': (700, 1400), 'card': (1080, 600)}
DEFAULT = (5, 20, 60)


def read_image(path):
    """파일을 열 수 없는 경우와 이미지가 손상된 경우를 구분한다."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f'이미지 파일을 찾을 수 없습니다. {path}')
    if not path.is_file():
        raise ValueError(f'사진 파일을 선택하세요. {path}')
    if not os.access(path, os.R_OK):
        raise PermissionError(f'이미지 읽기 권한이 없습니다. {path}')
    try:
        image = cv.imread(str(path))
    except cv.error as exc:
        raise ValueError(f'이미지 해석에 실패했습니다. 파일 크기와 형식을 확인하세요. {path}') from exc
    if image is None or image.size == 0:
        raise ValueError(f'손상되었거나 지원하지 않는 이미지입니다. {path}')
    return image


def validate_image(image):
    if (not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3
            or image.dtype != np.uint8 or image.size == 0):
        raise ValueError('비어 있지 않은 8비트 BGR 사진이 필요합니다.')


def validate_params(params):
    if (not isinstance(params, (tuple, list)) or len(params) != 3
            or any(type(v) is not int for v in params)):
        raise ValueError('커널 크기, Low, High는 정수 세 개로 입력하세요.')
    k, low, high = params
    if k not in range(1, 32, 2) or not 0 <= low < high <= 255:
        raise ValueError('K는 1~31 홀수, 0 ≤ LOW < HIGH ≤ 255')


def order_points(points):
    """화면에서 가장 수평에 가까운 변 쌍을 위·아래로 정한다."""
    points = np.asarray(points, dtype=np.float32)
    if points.size != 8 or not np.isfinite(points).all():
        raise ValueError('유효한 좌표 네 쌍이 필요합니다.')
    points = points.reshape(4, 2)
    cx, cy = points.mean(axis=0)
    # 이미지 좌표에서는 아래가 +y이므로 각도가 증가하면 시계 방향이다.
    ring = sorted(points, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))

    if not cv.isContourConvex(np.float32(ring)):
        raise ValueError('서로 다른 네 점으로 볼록 사각형을 만들 수 없습니다.')

    def horizontal(i):
        x, y = ring[(i + 1) % 4] - ring[i]
        return abs(x) / max(math.hypot(x, y), 1e-6)

    pair = 0 if horizontal(0) + horizontal(2) >= horizontal(1) + horizontal(3) else 1
    start = min((pair, pair + 2), key=lambda i: ring[i][1] + ring[(i + 1) % 4][1])
    return np.array(ring[start:] + ring[:start], dtype=np.float32)


def quadrilaterals(mask):
    contours, _ = cv.findContours(mask, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)
    for contour in contours:
        if cv.contourArea(contour) < mask.size * 0.12:
            continue
        perimeter = cv.arcLength(contour, True)
        poly = cv.approxPolyDP(contour, 0.025 * perimeter, True)
        if len(poly) != 4 or not cv.isContourConvex(poly):
            continue
        area = cv.contourArea(poly) / mask.size
        x, y = poly.reshape(4, 2).T
        h, w = mask.shape
        touches = (x < 3) | (x >= w - 3) | (y < 3) | (y >= h - 3)
        if touches.sum() < 2 and 0.12 <= area <= 0.95:
            yield poly.reshape(4, 2), area


def edge_support(points, nearby, gray):
    """네 변에 고르게 실제 Canny 엣지가 있는지 확인한다."""
    coverage = []
    contrast = []
    h, w = gray.shape
    center = points.mean(axis=0)
    for a, b in zip(points, np.roll(points, -1, axis=0)):
        samples = np.linspace(a, b, 100)
        x, y = samples.round().astype(int).T
        coverage.append(np.mean(nearby[y, x] > 0))
        # 점을 중심 방향과 바깥 방향으로 조금씩 옮겨 종이와 배경을 비교한다.
        delta = 0.04 * (center - samples)
        ix, iy = (samples + delta).round().astype(int).T
        ox, oy = (samples - delta).round().astype(int).T
        outside = gray[oy.clip(0, h - 1), ox.clip(0, w - 1)]
        contrast.append(np.mean(gray[iy, ix].astype(float) - outside > 10))
    return min(coverage), np.mean(coverage), np.mean(contrast)


def detect(image, params=DEFAULT):
    validate_params(params)
    validate_image(image)
    kernel, low, high = params
    height, width = image.shape[:2]
    scale = min(1.0, 1000 / max(width, height))
    if min(height, width) * scale < 2:
        raise ValueError('이미지가 너무 작거나 한쪽으로 길어 문서를 검출할 수 없습니다.')
    small = cv.resize(image, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
    gray = cv.cvtColor(small, cv.COLOR_BGR2GRAY)
    blur = cv.GaussianBlur(gray, (kernel, kernel), 0)
    edges = cv.Canny(blur, low, high)
    fine = np.ones((5, 5), np.uint8)
    closed = cv.morphologyEx(edges, cv.MORPH_CLOSE, fine)
    # 엣지가 끊긴 경우 밝은 종이 영역에서도 후보를 얻는다.
    otsu, bright = cv.threshold(blur, 0, 255, cv.THRESH_BINARY + cv.THRESH_OTSU)
    # 갈색 책상 위의 흰색·파란색 종이는 B 채널에서 배경과 더 잘 구분된다.
    blue = cv.GaussianBlur(small[:, :, 0], (kernel, kernel), 0)
    blue_cut, _ = cv.threshold(blue, 0, 255, cv.THRESH_BINARY + cv.THRESH_OTSU)
    blue_mask = cv.threshold(blue, blue_cut * 0.85, 255, cv.THRESH_BINARY)[1]
    masks = [closed]
    for mask in (blue_mask, bright, cv.threshold(blur, min(255, otsu + 30), 255, cv.THRESH_BINARY)[1]):
        opened = cv.morphologyEx(mask, cv.MORPH_OPEN, fine)
        masks.append(cv.morphologyEx(opened, cv.MORPH_CLOSE, np.ones((13, 13), np.uint8)))

    nearby = cv.dilate(edges, np.ones((15, 15), np.uint8))
    best, best_score = None, 0
    for mask in masks:
        for points, area in quadrilaterals(mask):
            weakest, mean, contrast = edge_support(points, nearby, blur)
            score = area * mean * (0.25 + contrast)
            if weakest >= 0.35 and mean >= 0.60 and score > best_score:
                best = order_points(points)
                best_score = score
    if best is not None:
        best *= (width / gray.shape[1], height / gray.shape[0])
    return blur, edges, best


def rectify(image, points, size):
    validate_image(image)
    if (not isinstance(size, (tuple, list)) or len(size) != 2
            or any(type(v) is not int or v < 2 for v in size)):
        raise ValueError('출력 크기는 가로와 세로가 각각 2픽셀 이상의 정수여야 합니다.')
    w, h = size
    points = np.asarray(points, dtype=np.float32)
    if (points.shape != (4, 2) or not np.isfinite(points).all()
            or not cv.isContourConvex(points) or (points < 0).any()
            or (points >= image.shape[1::-1]).any()):
        raise ValueError('사진 안에 있는 네 모서리를 순서대로 지정하세요.')
    target = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    matrix = cv.getPerspectiveTransform(points, target)
    flat = cv.warpPerspective(image, matrix, size)
    gray = cv.cvtColor(flat, cv.COLOR_BGR2GRAY)
    return cv.adaptiveThreshold(gray, 255, cv.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv.THRESH_BINARY, 31, 11)


def overlay(image, points):
    marked = image.copy()
    if points is not None:
        corners = points.round().astype(np.int32)
        cv.polylines(marked, [corners], True, (0, 0, 255), 5)
        for point in corners:
            cv.circle(marked, tuple(point), 9, (0, 215, 255), -1)
    else:
        cv.putText(marked, 'No document', (10, 38), cv.FONT_HERSHEY_SIMPLEX,
                   1, (0, 0, 255), 2)
    return marked


def save(path, scan, *, verbose=True):
    """쓰기 도중 실패해도 기존 스캔을 보존한다."""
    if not isinstance(scan, np.ndarray) or scan.size == 0:
        raise ValueError('저장할 이미지가 비어 있습니다.')
    path = Path(path)
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as file:
            temp = Path(file.name)
        if not cv.imwrite(str(temp), scan):
            raise OSError('이미지 기록에 실패했습니다.')
        temp.replace(path)
        temp = None
    except (OSError, cv.error) as exc:
        raise OSError(f'저장 실패 {path} — 쓰기 권한과 남은 용량을 확인하세요. ({exc})') from exc
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError as exc:
                print(f'임시 파일 정리 실패 {exc}', file=sys.stderr)
    if verbose:
        print(f'저장 완료 {path}')


def preview(image):
    scale = min(370 / image.shape[1], 310 / image.shape[0])
    return cv.resize(image, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)


def interactive(image, camera, size, stem, defaults):
    panel = 'Controls'
    labels = ['Blur (2n+1)', 'Canny Low', 'Canny High']
    names = ['1 Original', '2 Gray + Blur', '3 Canny', '4 Contours', '5 Scan']
    cv.namedWindow(panel)
    cv.moveWindow(panel, 790, 415)
    for label, initial, limit in zip(labels, [defaults[0] // 2, *defaults[1:]], [15, 254, 255]):
        cv.createTrackbar(label, panel, initial, limit, lambda _: None)
    previous = None
    first = True
    print('s 저장 | q 또는 Esc 종료')
    while True:
        if camera is not None:
            ok, image = camera.read()
            if not ok or image is None or image.size == 0:
                raise OSError('웹캠 프레임을 읽지 못했습니다.')
        n, low, high = [cv.getTrackbarPos(label, panel) for label in labels]
        params = (2 * n + 1, low, max(low + 1, high))
        if camera is not None or previous != params:
            blur, edges, points = detect(image, params)
            scan = None if points is None else rectify(image, points, size)
            info = np.full((88, 360, 3), 35, np.uint8)
            for y, msg in [(30, 'Kernel %d   Low %d   High %d' % params),
                           (65, 's: save    q: quit' if scan is not None else 'No document - adjust sliders')]:
                cv.putText(info, msg, (12, y), 0, 0.57, (240, 240, 240), 1, cv.LINE_AA)
            cv.imshow(panel, info)
            stages = [image, blur, edges, overlay(image, points),
                      scan if scan is not None else info]
            for i, (name, stage) in enumerate(zip(names, stages)):
                cv.imshow(name, preview(stage))
                if first:
                    cv.moveWindow(name, 10 + 390 * (i % 3), 45 + 370 * (i // 3))
            first = False
            previous = params
        key = cv.waitKey(25) & 0xff
        if key in (27, ord('q')) or any(cv.getWindowProperty(w, cv.WND_PROP_VISIBLE) < 1
                                          for w in names + [panel]):
            break
        if key == ord('s') and scan is not None:
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            try:
                save(Path('output') / f'{stem}_{stamp}.png', scan)
            except OSError as exc:
                print(f'{exc} 원인을 해결한 뒤 s로 다시 저장하세요.', file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('image', nargs='?')
    source.add_argument('--camera', action='store_true')
    parser.add_argument('--format', choices=SIZES, default='a4')
    parser.add_argument('--no-gui', action='store_true', help='바로 PNG 저장')
    parser.add_argument('--params', nargs=3, type=int, metavar=('K', 'LOW', 'HIGH'), default=DEFAULT)
    args = parser.parse_args()
    try:
        validate_params(args.params)
    except ValueError as exc:
        parser.error(str(exc))
    size = SIZES[args.format]
    if args.camera and args.no_gui:
        parser.error('웹캠은 GUI에서 사용하세요.')
    camera = None
    gui_started = False
    try:
        if not args.camera:
            raw = args.image
            if raw is None:
                raw = input('이미지 경로 > ').strip().strip('"\'')
            if not raw.strip():
                parser.error('이미지 경로를 입력하세요.')
            try:
                path = Path(raw).expanduser()
            except RuntimeError as exc:
                raise ValueError(f'홈 폴더 경로를 확인하세요. {raw}') from exc
            image = read_image(path)
            if args.no_gui:
                _, _, points = detect(image, args.params)
                if points is None:
                    parser.exit(1, '문서 미검출. --params를 조절하세요.\n')
                save(Path('output') / f'{path.stem}_scan.png', rectify(image, points, size))
                return
        if (sys.platform.startswith('linux') and not args.no_gui
                and not (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'))):
            raise OSError('화면을 찾지 못했습니다. 사진은 --no-gui 옵션으로 실행하세요.')
        if args.camera:
            camera = cv.VideoCapture(0)
            if not camera.isOpened():
                raise OSError('웹캠 연결과 카메라 권한을 확인하세요.')
            image, stem = None, 'camera'
        else:
            stem = path.stem
        gui_started = True
        interactive(image, camera, size, stem, args.params)
    except KeyboardInterrupt:
        parser.exit(130, '\n사용자가 실행을 중단했습니다.\n')
    except EOFError:
        parser.exit(1, '이미지 경로 입력이 중단되었습니다.\n')
    except cv.error as exc:
        hint = ' 창이 열리지 않으면 --no-gui로 실행하세요.' if gui_started and not args.camera else ''
        parser.exit(1, f'OpenCV 처리 실패{hint} {exc}\n')
    except (OSError, ValueError) as exc:
        parser.exit(1, f'{exc}\n')
    finally:
        if camera is not None:
            try:
                camera.release()
            except cv.error as exc:
                print(f'웹캠 해제 실패 {exc}', file=sys.stderr)
        if gui_started:
            try:
                cv.destroyAllWindows()
            except cv.error as exc:
                print(f'창 정리 실패 {exc}', file=sys.stderr)


if __name__ == '__main__':
    main()
