"""파일, 입력값, 웹캠과 평가 자료의 실패 경로를 검증한다."""
from contextlib import ExitStack, redirect_stderr
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2 as cv
import numpy as np

from evaluate import load_cases
from prepare import prepare
from scanner import DEFAULT, detect, interactive, main, order_points, read_image, rectify, save


class ErrorTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.image = np.zeros((80, 100, 3), np.uint8)

    def test_missing_directory_and_corrupt_image(self):
        path = self.folder / '사진.png'
        with self.assertRaises(FileNotFoundError):
            read_image(path)
        with self.assertRaisesRegex(ValueError, '사진 파일'):
            read_image(self.folder)
        path.write_bytes(b'invalid')
        with self.assertRaisesRegex(ValueError, '손상'):
            read_image(path)

    def test_invalid_image_or_parameters(self):
        for image in (None, self.image[:0], self.image[:, :, 0], self.image[:1]):
            with self.assertRaises(ValueError):
                detect(image)
        for params in ((2, 0, 100), (3, 80, 80), (5, 1, 256), (3, 2), (5, 20.5, 60)):
            with self.subTest(params=params), self.assertRaises(ValueError):
                detect(self.image, params)

    def test_invalid_points_and_output_size(self):
        valid = [[1, 1], [40, 1], [40, 40], [1, 40]]
        for points in (valid[:3], [[1, 1]] * 4, valid[:3] + [[np.nan, 9]]):
            with self.assertRaises(ValueError):
                order_points(points)
        for points, size in [(valid, (0, 10)), (valid[::-1][:2], (10, 10)),
                             (valid[:3] + [[1, 81]], (10, 10))]:
            with self.assertRaises(ValueError):
                rectify(self.image, points, size)

    def test_failed_write_preserves_previous_scan(self):
        path = self.folder / 'scan.png'
        path.write_bytes(b'original')
        for error in (False, cv.error('encoder error')):
            with patch.object(cv, 'imwrite', side_effect=[error]):
                with self.assertRaisesRegex(OSError, 'scan.png'):
                    save(path, self.image)
            self.assertEqual(path.read_bytes(), b'original')
            self.assertEqual(list(self.folder.iterdir()), [path])
        save(path, self.image, verbose=False)
        np.testing.assert_array_equal(read_image(path), self.image)

    def test_empty_input_eof_and_cancellation(self):
        for value, code in [('   ', 2), (EOFError(), 1), (KeyboardInterrupt(), 130)]:
            with patch('sys.argv', ['scanner.py']), patch('builtins.input', side_effect=[value]):
                with redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as caught:
                    main()
            self.assertEqual(caught.exception.code, code)
            self.assertTrue(err.getvalue().strip())

    def test_camera_read_failure_and_cleanup(self):
        camera = Mock()
        camera.read.return_value = True, None
        with ExitStack() as stack:
            stack.enter_context(patch('sys.argv', ['scanner.py', '--camera']))
            stack.enter_context(patch.dict('os.environ', {'DISPLAY': ':0'}))
            stack.enter_context(patch.object(cv, 'VideoCapture', return_value=camera))
            for name in ('namedWindow', 'moveWindow', 'createTrackbar'):
                stack.enter_context(patch.object(cv, name))
            cleanup = stack.enter_context(patch.object(cv, 'destroyAllWindows',
                                                        side_effect=cv.error('cleanup')))
            with redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit) as caught:
                main()
        self.assertEqual(caught.exception.code, 1)
        self.assertIn('프레임', err.getvalue())
        camera.release.assert_called_once()
        cleanup.assert_called_once()

    def test_gui_can_retry_failed_save(self):
        with ExitStack() as stack:
            for name in ('namedWindow', 'moveWindow', 'createTrackbar', 'imshow'):
                stack.enter_context(patch.object(cv, name))
            stack.enter_context(patch.object(cv, 'waitKey', side_effect=map(ord, 'ssq')))
            stack.enter_context(patch.object(cv, 'getTrackbarPos', side_effect=[2, 20, 60] * 3))
            stack.enter_context(patch.object(cv, 'getWindowProperty', return_value=1))
            stack.enter_context(patch('scanner.detect', return_value=(self.image, self.image,
                                np.float32([[1, 1], [50, 1], [50, 50], [1, 50]]))))
            writer = stack.enter_context(patch('scanner.save', side_effect=[OSError('full'), None]))
            with redirect_stderr(StringIO()) as err:
                interactive(self.image, None, (60, 60), 'test', DEFAULT)
            self.assertEqual(writer.call_count, 2)
            self.assertIn('다시 저장', err.getvalue())

    def test_reject_unexpected_archive(self):
        archive = self.folder / 'test.zip'
        archive.write_bytes(b'wrong archive')
        with self.assertRaisesRegex(ValueError, 'ZIP'):
            prepare(archive)

    def test_evaluation_rejects_invalid_rows(self):
        source = Path(__file__).with_name('cases.csv').read_text(encoding='utf-8')
        path = self.folder / 'cases.csv'
        for data in ('id,format', source.replace('01,', '02,', 1),
                     source.replace(',card,', ',other,'), source.replace('46 36', 'nan 36'),
                     source.replace('46 36', 'bad')):
            path.write_text(data, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'cases.csv'):
                load_cases(path)
