import base64
import json
import os
import sqlite3
import urllib.request
import urllib.parse
import http.cookiejar

import cv2
import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(PROJECT_ROOT, 'database', 'proctoring.db')

# Find latest student exam ID from the database.
with sqlite3.connect(DB_PATH) as conn:
    cursor = conn.cursor()
    cursor.execute('SELECT id, user_id, status FROM exams ORDER BY id DESC LIMIT 1')
    row = cursor.fetchone()
    if not row:
        raise SystemExit('No exam records found in database.')
    exam_id, user_id, status = row
    print('Found exam:', exam_id, 'user_id:', user_id, 'status:', status)

# Create a simple grayscale frame and encode as JPEG.
frame = np.zeros((480, 640, 3), dtype=np.uint8)
frame[:, :, 1] = 255  # green background for simple test
_, jpeg = cv2.imencode('.jpg', frame)
image_bytes = jpeg.tobytes()
image_base64 = base64.b64encode(image_bytes).decode('ascii')
data_url = f'data:image/jpeg;base64,{image_base64}'

# Login as student and invoke proctor API.
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(cj),
    urllib.request.HTTPRedirectHandler(),
)

login_data = urllib.parse.urlencode({
    'username': 'student',
    'password': 'student123',
    'role': 'student',
}).encode('utf-8')
login_req = urllib.request.Request('http://127.0.0.1:5000/login', data=login_data, method='POST')
login_req.add_header('Content-Type', 'application/x-www-form-urlencoded')
with opener.open(login_req) as login_resp:
    print('login status', login_resp.status)
    print('login url', login_resp.geturl())

payload = {
    'exam_id': exam_id,
    'image': data_url,
    'fullscreen': True,
    'visibility_state': 'visible',
    'tab_switch_count': 0,
}
request_data = json.dumps(payload).encode('utf-8')
req = urllib.request.Request('http://127.0.0.1:5000/api/proctor/frame', data=request_data, method='POST')
req.add_header('Content-Type', 'application/json')
with opener.open(req) as resp:
    print('proctor status', resp.status)
    print(resp.read().decode('utf-8'))
