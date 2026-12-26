"""A1 Xplore TV GO API client - authentication and GraphQL."""

import json
import os
import uuid
import base64
import ssl
import urllib.request
import urllib.parse
import urllib.error

import certifi
import xbmcaddon

ADDON = xbmcaddon.Addon()

AUTH_BASE = "https://web.xploretv.si:8843/ext_dev_facade/auth"
GRAPHQL_URL = "https://web.xploretv.si:8443/sdsmiddleware/A1_Slovenia/graphql/4.0"
LICENSE_URL = "https://wvps.a1xploretv.bg:8063/"
CHANNEL_LIST_ID = "8-17267"

GRAPHQL_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "graphql")


def _ssl_context():
    return ssl.create_default_context(cafile=certifi.where())


def get_setting(key):
    return ADDON.getSetting(key)


def set_setting(key, value):
    ADDON.setSetting(key, str(value))


def get_device_id():
    dev_id = get_setting("device_id")
    if not dev_id:
        dev_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, uuid.uuid4().hex))
        set_setting("device_id", dev_id)
    return dev_id


def get_license_url():
    dev_id = get_device_id()
    dev_b64 = base64.b64encode(dev_id.encode("utf-8")).decode("utf-8")
    return "{}?deviceId={}".format(LICENSE_URL, dev_b64)


def _auth_request(action, params=None, method="POST"):
    """Make a request to the auth endpoint with query parameters."""
    url = "{}/{}".format(AUTH_BASE, action)
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, method=method)
    req.add_header("Content-Type", "application/json")
    try:
        resp = urllib.request.urlopen(req, context=_ssl_context(), timeout=15)
        return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise Exception("Auth error {}: {}".format(e.code, body))


def login():
    """Login and return (user_id, session_id) or raise on failure."""
    username = get_setting("username")
    password = get_setting("password")
    if not username or not password:
        raise Exception("Please configure username and password in addon settings")

    dev_id = get_device_id()

    # Try login with device ID
    data = _auth_request("Login", {
        "devId": dev_id,
        "user": username,
        "pwd": password,
        "rqT": "true"
    })

    error = data.get("error_code", "")

    if error == "errClDevNotFound":
        # Device not registered - login with empty device ID, then register
        data = _auth_request("Login", {
            "devId": "",
            "user": username,
            "pwd": password,
            "rqT": "true"
        })
        if data.get("error_code"):
            raise Exception("Login failed: {}".format(data.get("error_code")))

        user_id = str(data["user_id"])
        session_id = data["token"]
        set_setting("user_id", user_id)
        set_setting("session_id", session_id)

        # Register device
        _register_device(dev_id)

        # Re-login with device
        data = _auth_request("Login", {
            "devId": dev_id,
            "user": username,
            "pwd": password,
            "rqT": "true"
        })
        if data.get("error_code"):
            raise Exception("Login failed after device registration: {}".format(data.get("error_code")))

    elif error:
        raise Exception("Login failed: {}".format(error))

    user_id = str(data["user_id"])
    session_id = data["token"]
    set_setting("user_id", user_id)
    set_setting("session_id", session_id)
    return user_id, session_id


def check_token():
    """Check if the current session token is still valid. Returns True/False."""
    session_id = get_setting("session_id")
    dev_id = get_device_id()
    if not session_id:
        return False
    try:
        data = _auth_request("CheckToken", {
            "devId": dev_id,
            "token": session_id,
            "apply": "true"
        }, method="GET")
        return not data.get("error_code")
    except Exception:
        return False


def ensure_session():
    """Ensure we have a valid session, logging in if needed."""
    if not check_token():
        login()


def _register_device(dev_id):
    """Register this device via GraphQL createDevice mutation."""
    query = _load_graphql("createDevice")
    variables = {
        "input": {
            "clientGeneratedDeviceId": dev_id,
            "deviceType": "LINUX",
            "name": "Kodi"
        }
    }
    return graphql_request(query, variables)


def _load_graphql(name):
    """Load a .graphql query file by name."""
    path = os.path.join(GRAPHQL_DIR, "{}.graphql".format(name))
    with open(path, "r") as f:
        return f.read()


def graphql_request(query, variables=None):
    """Execute a GraphQL request with auth headers."""
    user_id = get_setting("user_id")
    session_id = get_setting("session_id")
    dev_id = get_device_id()

    payload = json.dumps({
        "query": query,
        "variables": variables or {}
    }).encode("utf-8")

    req = urllib.request.Request(GRAPHQL_URL, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "Mozilla/5.0")
    req.add_header("SDSEVO_USER_ID", user_id)
    req.add_header("SDSEVO_DEVICE_ID", dev_id)
    req.add_header("SDSEVO_SESSION_ID", session_id)

    try:
        resp = urllib.request.urlopen(req, context=_ssl_context(), timeout=20)
        data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise Exception("GraphQL error {}: {}".format(e.code, body))

    if "errors" in data:
        raise Exception("GraphQL: {}".format(data["errors"][0].get("message", data["errors"])))

    return data.get("data", {})


def graphql_query(name, variables=None):
    """Load and execute a named GraphQL query."""
    query = _load_graphql(name)
    return graphql_request(query, variables)


def keep_alive():
    """Send keepAlive to extend the session."""
    try:
        graphql_query("keepAlive")
    except Exception:
        pass
