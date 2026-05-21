import urllib.request
import urllib.parse
import http.cookiejar

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(cj),
    urllib.request.HTTPRedirectHandler(),
)

url = 'http://127.0.0.1:5000/login'
data = urllib.parse.urlencode({'username': 'student', 'password': 'student123', 'role': 'student'}).encode('utf-8')
req = urllib.request.Request(url, data=data, method='POST')
req.add_header('Content-Type', 'application/x-www-form-urlencoded')
resp = opener.open(req)
print('login status:', resp.status)
print('login final URL:', resp.geturl())

# Access student dashboard
dashboard = opener.open('http://127.0.0.1:5000/student/dashboard')
print('dashboard status:', dashboard.status)
print('dashboard page title snippet:')
print(dashboard.read(300).decode('utf-8', 'ignore'))

# Start exam
start_req = urllib.request.Request('http://127.0.0.1:5000/exam/start', data=b'', method='POST')
start_req.add_header('Content-Type', 'application/x-www-form-urlencoded')
start_resp = opener.open(start_req)
print('exam start status:', start_resp.status)
print('exam start redirected to:', start_resp.geturl())

# Visit exam page
exam_page = opener.open(start_resp.geturl())
print('exam page status:', exam_page.status)
print('exam page snippet:')
print(exam_page.read(300).decode('utf-8', 'ignore'))
