import base64
import json
import os
import sqlite3

import cv2
import numpy as np
import requests

PROJECT_ROOT = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(PROJECT_ROOT, 'database', 'proctoring.db')

with sqlite3.connect(DB_PATH) as conn:
    row = conn.execute('SELECT id, user_id, status FROM exams ORDER BY id DESC LIMIT 1').fetchone()
    if not row:
        raise SystemExit('No exam found.')
    exam_id, user_id, status = row
    print('Found exam:', exam_id, 'user_id:', user_id, 'status:', status)

frame = np.zeros((120, 160, 3), dtype=np.uint8)
frame[:, :] = (0, 255, 0)
_, jpeg = cv2.imencode('.jpg', frame)
image_base64 = base64.b64encode(jpeg.tobytes()).decode('ascii')
image_data = f'data:image/jpeg;base64,{image_base64}'

session = requests.Session()
login_resp = session.post(
    'http://127.0.0.1:5000/login',
    data={'username': 'student', 'password': 'student123', 'role': 'student'},
    allow_redirects=True,
)
print('login status', login_resp.status_code)
print('login final url', login_resp.url)

payload = {
    'exam_id': exam_id,
    'image': image_data,
    'fullscreen': True,
    'visibility_state': 'visible',
    'tab_switch_count': 0,
}
resp = session.post('http://127.0.0.1:5000/api/proctor/frame', json=payload)
print('proctor status', resp.status_code)
print(resp.text)
