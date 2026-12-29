from contextlib import ExitStack
import itertools
import unittest
from unittest.mock import Mock, patch

import cv2 as cv
import numpy as np

from scanner import DEFAULT, SIZES, detect, interactive, order_points, rectify


class ScannerTest(unittest.TestCase):
    def setUp(self):
        self.points = np.float32([[130, 60], [450, 90], [515, 430], [85, 410]])
        self.image = np.full((500, 600, 3), 45, np.uint8)
        cv.fillConvexPoly(self.image, self.points.astype(np.int32), (225, 225, 225))
        cv.putText(self.image, 'SCAN', (175, 240), 0, 2, (20, 20, 20), 5)

    def test_all_corner_orders(self):
        for permutation in itertools.permutations(self.points):
            np.testing.assert_array_equal(order_points(permutation), self.points)

    def test_document_and_output(self):
        blur, edges, points = detect(self.image)
        self.assertEqual(blur.ndim, 2)
        self.assertGreater(np.count_nonzero(edges), 0)
        np.testing.assert_allclose(points, self.points, atol=6)
        scan = rectify(self.image, points, (360, 480))
        self.assertEqual(scan.shape, (480, 360))
        self.assertEqual(set(np.unique(scan)), {0, 255})

    def test_uniform_and_small_regions(self):
        image = np.zeros_like(self.image)
        self.assertIsNone(detect(image)[2])
        cv.rectangle(image, (30, 30), (70, 80), (250, 250, 250), -1)
        self.assertIsNone(detect(image)[2])

    def test_camera_frames_and_save(self):
        camera = Mock()
        camera.read.return_value = True, self.image
        with ExitStack() as stack:
            for name in ['namedWindow', 'moveWindow', 'createTrackbar', 'imshow']:
                stack.enter_context(patch.object(cv, name))
            stack.enter_context(patch.object(cv, 'waitKey', side_effect=[ord('s'), ord('q')]))
            stack.enter_context(patch.object(cv, 'getTrackbarPos', side_effect=[2, 20, 60] * 2))
            stack.enter_context(patch.object(cv, 'getWindowProperty', return_value=1))
            save = stack.enter_context(patch('scanner.save'))
            interactive(None, camera, SIZES['a4'], 'camera', DEFAULT)
            self.assertEqual(camera.read.call_count, 2)
            save.assert_called_once()


if __name__ == '__main__':
    unittest.main()
