"""공식 ZIP에서 PNG 20장을 과제 평가 순서대로 꺼낸다."""
import argparse
import hashlib
from pathlib import Path
from zipfile import BadZipFile, ZipFile

ARCHIVE_HASH = '5a89619ffa06914ed232b7a6f3285954b5dc1c1e1bf6a07906a322c82d1973a6'


def prepare(archive):
    digest = hashlib.sha256()
    with archive.open('rb') as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != ARCHIVE_HASH:
        raise ValueError('평가에 사용한 ZIP과 다릅니다. 원본 및 좌표 대응을 확인하세요.')
    directory = Path('data')
    directory.mkdir(exist_ok=True)
    with ZipFile(archive) as z:
        for index, name in enumerate(z.namelist(), 1):
            path = directory / f'{index:02}.png'
            path.write_bytes(z.read(name))
            print(path, name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    try:
        prepare(args.archive)
    except (OSError, ValueError, BadZipFile) as exc:
        parser.exit(1, f'테스트 이미지 준비 실패 — {exc}\n')
    except KeyboardInterrupt:
        parser.exit(130, '준비를 취소했습니다.\n')
