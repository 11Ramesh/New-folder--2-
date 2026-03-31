import urllib.request, urllib.parse
from http.cookiejar import CookieJar

cj = CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# register
data = urllib.parse.urlencode({'username': 'z', 'password': 'z'}).encode()
try:
    r = opener.open('http://localhost:5000/register', data=data)
    print("registered/logged in")
except Exception as e:
    print("register error:", getattr(e, 'code', e))

# login
try:
    r = opener.open('http://localhost:5000/login', data=data)
    print("logged in")
except Exception as e:
    print("login error:", getattr(e, 'code', e))

try:
    r = opener.open('http://localhost:5000/')
    print("index", r.getcode())
except Exception as e:
    print("index error:", getattr(e, 'code', e))

try:
    r = opener.open('http://localhost:5000/history/q')
    print("history", r.getcode())
except Exception as e:
    print("history error:", getattr(e, 'code', e))
