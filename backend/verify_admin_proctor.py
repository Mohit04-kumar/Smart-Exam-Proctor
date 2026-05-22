import urllib.request
import urllib.parse
import http.cookiejar
import json

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        return None

# Admin login session
admin_jar = http.cookiejar.CookieJar()
admin_opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(admin_jar),
    NoRedirect(),
)
url = 'http://127.0.0.1:5000/login'
data = urllib.parse.urlencode({'username': 'admin', 'password': 'admin123', 'role': 'admin'}).encode('utf-8')
req = urllib.request.Request(url, data=data, method='POST')
req.add_header('Content-Type', 'application/x-www-form-urlencoded')
try:
    resp = admin_opener.open(req)
    print('admin login status:', resp.status)
    print('admin login final URL:', resp.geturl())
except urllib.error.HTTPError as e:
    print('admin login http status:', e.code)
    print('admin login location:', e.headers.get('Location'))

admin_page = admin_opener.open('http://127.0.0.1:5000/admin/dashboard')
print('admin dashboard status:', admin_page.status)
print(admin_page.read(200).decode('utf-8', 'ignore')[:300])

# Student proctor API test
student_jar = http.cookiejar.CookieJar()
student_opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(student_jar),
    NoRedirect(),
)
student_data = urllib.parse.urlencode({'username': 'student', 'password': 'student123', 'role': 'student'}).encode('utf-8')
student_req = urllib.request.Request(url, data=student_data, method='POST')
student_req.add_header('Content-Type', 'application/x-www-form-urlencoded')
try:
    student_resp = student_opener.open(student_req)
    print('student login status:', student_resp.status)
    print('student login final URL:', student_resp.geturl())
except urllib.error.HTTPError as e:
    print('student login http status:', e.code)
    print('student login location:', e.headers.get('Location'))

try:
    req = urllib.request.Request('http://127.0.0.1:5000/api/proctor/frame', data=b'{}', method='POST')
    req.add_header('Content-Type', 'application/json')
    resp = student_opener.open(req)
    print('proctor api status:', resp.status)
    print(resp.read(200).decode('utf-8', 'ignore'))
except urllib.error.HTTPError as e:
    print('proctor api http error:', e.code)
    print(e.read(200).decode('utf-8', 'ignore'))
