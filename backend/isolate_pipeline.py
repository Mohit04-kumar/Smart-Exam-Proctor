import os
import sys
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from face_tracker import FaceTracker
from yolo_detector import YOLODetector

frame = np.zeros((120, 160, 3), dtype=np.uint8)
frame[:, :] = (0, 255, 0)
print('frame shape:', frame.shape)

ft = FaceTracker()
print('face tracker available:', ft.available)
try:
    result = ft.analyze(frame)
    print('face analyze returned:', result.get('face_present'), result.get('face_count'))
except Exception as exc:
    print('face analyze exception:', repr(exc))

yt = YOLODetector()
print('yolo available:', yt.available)
try:
    result = yt.analyze(frame)
    print('yolo analyze returned:', result.get('available'), 'objects', len(result.get('objects', [])))
except Exception as exc:
    print('yolo analyze exception:', repr(exc))
