import urllib.request
import urllib.parse

url = 'http://127.0.0.1:5000/login'
data = urllib.parse.urlencode({'username':'student','password':'student123','role':'student'}).encode('utf-8')
req = urllib.request.Request(url, data=data, method='POST')
req.add_header('Content-Type', 'application/x-www-form-urlencoded')
with urllib.request.urlopen(req) as resp:
    print(resp.status)
    print(resp.geturl())
    html = resp.read(400).decode('utf-8', 'ignore')
    print(html)
