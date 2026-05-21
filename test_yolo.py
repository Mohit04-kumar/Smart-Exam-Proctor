import os
import sys
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from yolo_detector import YOLODetector

frame = np.zeros((120, 160, 3), dtype=np.uint8)
frame[:, :] = (0, 255, 0)
print('frame shape', frame.shape)

yt = YOLODetector()
print('yolo available', yt.available)
try:
    result = yt.analyze(frame)
    print('analyze result available', result.get('available'))
    print('objects count', len(result.get('objects', [])))
    print('message', result.get('message'))
except Exception as exc:
    print('exception', repr(exc))
