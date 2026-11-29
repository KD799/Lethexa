from getpass import getpass
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
import json

base = "http://127.0.0.1:8000"
email = input("Administrator email: ").strip()
password = getpass("Administrator password: ")

body = urlencode({
    "username": email,
    "password": password
}).encode()

login = Request(
    base + "/auth/login",
    data=body,
    headers={"Content-Type": "application/x-www-form-urlencoded"},
    method="POST"
)

try:
    with urlopen(login) as response:
        result = json.loads(response.read())
except HTTPError as error:
    print("LOGIN FAILED:", error.code)
    print(error.read().decode())
    raise SystemExit(1)

token = result["access_token"]

profile_request = Request(
    base + "/auth/me",
    headers={"Authorization": "Bearer " + token}
)

with urlopen(profile_request) as response:
    profile = json.loads(response.read())

print("LOGIN: SUCCESS")
print("JWT: ISSUED")
print("PROFILE:", profile["email"])
print("ROLE:", profile["role"])
