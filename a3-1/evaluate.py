"""공식 20장 평가. 수동 좌표는 판정과 별도 각도 실험에만 사용한다."""
import csv
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import cv2 as cv
import numpy as np

from scanner import DEFAULT, SIZES, detect, overlay, rectify

REPORT = Path('results')
TRIALS = {'A': DEFAULT, 'B': (3, 10, 30), 'C': (7, 70, 210),
          'D': (3, 30, 90), 'E': (5, 30, 90)}


def write_csv(name, rows):
    with (REPORT / name).open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def assess(points, reference, long_side):
    if points is None:
        return 'miss', ''
    if reference is None:
        return 'wrong', ''
    distances = np.linalg.norm(points - reference, axis=1)
    error = 100 * distances.max() / long_side
    return ('ok' if error <= 3 else 'wrong'), round(float(error), 2)


def project(image, reference, angle):
    # 카메라 앞 평면을 x축 주위로 회전한 뒤 초점 거리 900으로 원근 투영한다.
    x = np.float32([-260, 260, 260, -260])
    y = np.float32([-350, -350, 350, 350])
    theta = math.radians(angle)
    scale = 900 / (1000 + y * math.sin(theta))
    target = np.float32([500 + scale * x, 400 + scale * y * math.cos(theta)]).T.copy()
    matrix = cv.getPerspectiveTransform(reference, target)
    scene = np.full((800, 1000, 3), 60, np.uint8)
    mask = np.zeros(scene.shape[:2], np.uint8)
    cv.fillConvexPoly(mask, target.round().astype(np.int32), 255)
    warped = cv.warpPerspective(image, matrix, (1000, 800))
    scene[mask > 0] = warped[mask > 0]
    return scene, target


def plot_histograms(histograms, easy):
    x = np.arange(256)
    fig, axes = plt.subplots(5, 4, figsize=(11, 10), sharex=True, constrained_layout=True)
    for i, (hist, ax) in enumerate(zip(histograms, axes.flat)):
        ax.fill_between(x, hist, color='#08796e' if easy[i] else '#b95229')
        ax.set_title(f'{i+1:02}    mean {hist @ x / 100:.1f}', fontsize=10)
        ax.set_xlim(0, 255)
        ax.set_ylim(bottom=0)
    fig.suptitle('Grayscale distributions  |  pixel share (%) per intensity')
    fig.savefig(REPORT / 'all.png', dpi=125)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 3.8), constrained_layout=True)
    for mask, name, color in [(easy, 'Front (5)', '#08796e'), (~easy, 'Other conditions (15)', '#b95229')]:
        avg = histograms[mask].mean(axis=0).reshape(32, 8).sum(axis=1)
        ax.plot(np.arange(4, 256, 8), avg, color=color, linewidth=2.5, label=name)
    ax.set(xlim=(0, 255), ylim=(0, None), xlabel='Gray intensity (8 levels per bin)',
           ylabel='Mean share of pixels (%)', title='Brightness by condition')
    ax.grid(axis='y', alpha=.25)
    ax.legend(frameon=False)
    fig.savefig(REPORT / 'brightness.png', dpi=150)
    plt.close(fig)


def evaluate():
    REPORT.mkdir(exist_ok=True)
    review = Path('output/review')
    review.mkdir(parents=True, exist_ok=True)
    with open('cases.csv', encoding='utf-8') as file:
        cases = list(csv.DictReader(file))
    assert [c['id'] for c in cases] == [f'{i:02}' for i in range(1, 21)]
    rows, histograms, angles = [], [], []
    for case in cases:
        number = case['id']
        image = cv.imread(f'data/{number}.png')
        if image is None:
            raise FileNotFoundError('먼저 prepare.py로 공식 ZIP을 준비하세요.')
        side = max(image.shape[:2])
        coords = case['corners']
        ref = np.float32(coords.split()).reshape(4, 2) * (side / 1000) if coords else None
        gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
        histograms.append(np.bincount(gray.ravel(), minlength=256) * 100 / gray.size)
        row = dict(id=number, group=case['group'], mean=round(gray.mean(), 2),
                   std=round(gray.std(), 2), dark_pct=round(100 * (gray < 80).mean(), 2))
        for key, params in TRIALS.items():
            _, edges, points = detect(image, params)
            row[key], row[key + '_err_pct'] = assess(points, ref, side)
            row[key + '_edges'] = cv.countNonZero(edges)
            if key == 'A':
                cv.imwrite(str(review / f'{number}_outline.jpg'), overlay(image, points))
                cv.imwrite(str(review / f'{number}_edges.png'), edges)
                if points is not None:
                    scan = rectify(image, points, SIZES[case['format']])
                    cv.imwrite(str(review / f'{number}_scan.png'), scan)
        rows.append(row)

        if case['group'] == '정면':
            angle = 45 + 5 * len(angles)
            scene, target = project(image, ref, angle)
            points = detect(scene)[2]
            status, error = assess(points, target, 1000)
            angles.append(dict(source=number, angle=angle, status=status, error_pct=error))
            cv.imwrite(str(review / f'tilt_{angle}.jpg'), overlay(scene, points))
            if points is not None:
                flat = rectify(scene, points, SIZES[case['format']])
                cv.imwrite(str(review / f'tilt_{angle}_scan.png'), flat)

    write_csv('scores.csv', rows)
    write_csv('tilt.csv', angles)
    easy = np.array([case['group'] == '정면' for case in cases])
    histograms = np.array(histograms)
    plot_histograms(histograms, easy)
    for mask in (easy, ~easy):
        avg = histograms[mask].mean(axis=0)
        print(mask.sum(), '장 평균 밝기', round(avg @ np.arange(256) / 100, 2),
              '80 미만 비율(%)', round(avg[:80].sum(), 2))
    for group in ('정면', '그림자', '사선', '복잡', '전체'):
        selected = [r for r in rows if group in (r['group'], '전체')]
        print(group, len(selected), {k: sum(r[k] == 'ok' for r in selected) for k in TRIALS})


if __name__ == '__main__':
    evaluate()
