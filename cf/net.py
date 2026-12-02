"""Firebase Realtime Database: аккаунты, лобби, синхронизация матча.

Простая REST-обёртка без внешних SDK. Для офлайн-режима все методы
возвращают None/False, игра не падает.
"""

import hashlib
import secrets
import json
import random
import string
import threading
import time
import urllib.error
import urllib.request

from .constants import FIREBASE_URL, LOBBY_CODE_LEN


def _hash(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200000).hex()


def gen_code():
    return "".join(random.choice(string.digits) for _ in range(LOBBY_CODE_LEN))


class Firebase:
    def __init__(self, base=FIREBASE_URL):
        self.base = base.rstrip("/")
        self.timeout = 5
        self.last_error = ""

    def _req(self, method, path, data=None):
        url = f"{self.base}/{path}.json"
        body = None
        if data is not None:
            body = json.dumps(data).encode("utf-8")
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                self.last_error = ""
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            self.last_error = "Доступ Firebase запрещён (проверьте Rules)" if exc.code in (401, 403) else f"Firebase HTTP {exc.code}"
            return None
        except (urllib.error.URLError, OSError, ValueError) as exc:
            self.last_error = f"Нет связи с Firebase: {exc}"
            return None

    def get(self, path):
        return self._req("GET", path)

    def put(self, path, data):
        return self._req("PUT", path, data)

    def post(self, path, data):
        return self._req("POST", path, data)

    def patch(self, path, data):
        return self._req("PATCH", path, data)

    def delete(self, path):
        return self._req("DELETE", path)

    def create_if_absent(self, path, data):
        """Conditional PUT: never overwrite an existing account or lobby."""
        url = f"{self.base}/{path}.json"
        try:
            request = urllib.request.Request(url, headers={"X-Firebase-ETag": "true"})
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                current = json.load(response)
                etag = response.headers["ETag"]
            if current is not None:
                return False
            request = urllib.request.Request(url, data=json.dumps(data).encode(), method="PUT",
                headers={"If-Match": etag, "Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=self.timeout):
                return True
        except (OSError, ValueError, KeyError):
            return False

    def transaction(self, path, change):
        """Retry a read/modify/write without losing concurrent lobby changes."""
        url = f"{self.base}/{path}.json"
        for _ in range(6):
            try:
                req = urllib.request.Request(url, headers={"X-Firebase-ETag": "true"})
                with urllib.request.urlopen(req, timeout=self.timeout) as response:
                    current = json.load(response)
                    etag = response.headers["ETag"]
                updated = change(current)
                if updated is None:
                    return None
                req = urllib.request.Request(url, method="PUT", data=json.dumps(updated).encode(),
                    headers={"If-Match": etag, "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=self.timeout):
                    return updated
            except urllib.error.HTTPError as exc:
                if exc.code == 412:
                    continue
                self.last_error = f"Firebase HTTP {exc.code}"
                return None
            except (OSError, ValueError, KeyError) as exc:
                self.last_error = str(exc)
                return None
        self.last_error = "Конкурирующее изменение лобби, повторите"
        return None

    def start_lobby(self, code, username):
        def start(data):
            if not data or data.get("host") != username or data.get("state") != "waiting":
                return None
            players = data.get("players") or {}
            if not players or any(not v.get("ready") for v in players.values()
                                  if v.get("name") != username):
                return None
            data["state"] = "starting"
            data["match_id"] = "lobby_" + secrets.token_hex(12)
            return data
        return self.transaction(f"lobbies/{code}", start)

    # --- auth ---
    def register(self, username, password):
        username = username.strip()
        if not username or not password:
            return False, "Введите логин и пароль"
        if len(username) < 3 or len(password) < 4:
            return False, "Логин >= 3, пароль >= 4 символов"
        safe = _safe_name(username)
        existing = self.get(f"users/{safe}")
        if existing:
            return False, "Такой логин уже занят"
        salt = secrets.token_hex(16)
        created = self.create_if_absent(f"users/{safe}", {
            "name": username,
            "pass": _hash(password, salt), "salt": salt,
            "created": int(time.time()),
            "wins": 0, "losses": 0, "kills": 0,
        })
        if not created:
            return False, "Нет соединения с сервером"
        return True, "Регистрация успешна"

    def login(self, username, password):
        safe = _safe_name(username.strip())
        data = self.get(f"users/{safe}")
        if not data:
            return False, "Пользователь не найден / нет сети"
        if not data.get("salt") or not secrets.compare_digest(data.get("pass", ""), _hash(password, data["salt"])):
            return False, "Неверный пароль"
        return True, data

    def add_stats(self, username, win=False, kills=0):
        safe = _safe_name(username)
        data = self.get(f"users/{safe}")
        if not data:
            return
        data["kills"] = int(data.get("kills", 0)) + kills
        if win:
            data["wins"] = int(data.get("wins", 0)) + 1
        else:
            data["losses"] = int(data.get("losses", 0)) + 1
        self.put(f"users/{safe}", data)

    # --- matchmaking ---
    def join_queue(self, username, team=None):
        safe = _safe_name(username)
        self.put(f"queue/{safe}", {
            "name": username, "team": team, "ts": int(time.time()),
        })
        return True

    def leave_queue(self, username):
        self.delete(f"queue/{_safe_name(username)}")
        self.delete(f"matchmaking/queue/{_safe_name(username)}")

    def queue_list(self):
        data = self.get("queue")
        if not isinstance(data, dict):
            return []
        now = int(time.time())
        out = []
        for key, val in data.items():
            if not isinstance(val, dict):
                continue
            if now - int(val.get("ts", 0)) > 60:
                self.delete(f"queue/{key}")
                continue
            out.append({"key": key, "name": val.get("name", key),
                        "team": val.get("team"), "ts": val.get("ts", 0)})
        out.sort(key=lambda x: x["ts"])
        return out

    def matchmake(self, username):
        """Atomic queue + assignments transaction using RTDB ETags.

        A single shared assignment is published for all selected players.
        """
        for _ in range(4):
            url = f"{self.base}/matchmaking.json"
            req = urllib.request.Request(url, headers={"X-Firebase-ETag": "true"})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as response:
                    data = json.load(response) or {}
                    etag = response.headers["ETag"]
                now = time.time()
                key = _safe_name(username)
                assignments = (data.get("assignments") or {})
                assigned = assignments.get(key)
                if assigned and now - assigned.get("ts", 0) < 40:
                    return {"match": assigned, "queue": []}
                queue = {k: v for k, v in (data.get("queue") or {}).items()
                         if now - v["ts"] < 20}
                item = queue.get(key, {"name": username, "since": now})
                item["ts"] = now
                queue[key] = item
                ordered = sorted(queue.items(), key=lambda kv: (kv[1]["since"], kv[0]))
                if len(ordered) >= 10 or now - ordered[0][1]["since"] >= 12:
                    chosen = ordered[:10]
                    teams = {v["name"]: "CT" if i % 2 == 0 else "T"
                             for i, (k, v) in enumerate(chosen)}
                    match = {"id": "mm_" + secrets.token_hex(8), "teams": teams,
                             "host": chosen[0][1]["name"], "ts": now}
                    for k, _ in chosen:
                        assignments[k] = match
                        queue.pop(k, None)
                assignments = {k: v for k, v in assignments.items() if now - v["ts"] < 40}
                body = json.dumps({"queue": queue, "assignments": assignments}).encode()
                req = urllib.request.Request(url, data=body, method="PUT",
                                             headers={"If-Match": etag, "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=self.timeout):
                    pass
                return {"match": assignments.get(key), "queue": list(queue.values())}
            except urllib.error.HTTPError as exc:
                if exc.code == 412:
                    continue
                return None
            except (OSError, ValueError, KeyError):
                return None
        return None

    # --- lobbies ---
    def create_lobby(self, host, team="CT"):
        for _ in range(5):
            code = gen_code()
            if self.create_if_absent(f"lobbies/{code}", {
                "host": host, "created": int(time.time()), "state": "waiting", "map": "dust2",
                "players": {_safe_name(host): {"name": host, "team": team, "ready": False,
                                                "ts": int(time.time())}}}):
                return code
            # A network failure must not be mistaken for a successful lobby.
            if self.get(f"lobbies/{code}") is None:
                return None
        return None

    def join_lobby(self, code, username, team="T"):
        if len(code) != 6 or not code.isascii() or not code.isdigit():
            return False, "Нужны 6 цифр"
        def join(data):
            if not data or data.get("state") != "waiting":
                return None
            players = data.get("players") or {}
            key = _safe_name(username)
            if key in players:
                return data
            if len(players) >= 10:
                return None
            chosen = team
            if sum(v.get("team") == chosen for v in players.values()) >= 5:
                chosen = "CT" if chosen == "T" else "T"
            players[key] = {"name": username, "team": chosen, "ready": False, "ts": time.time()}
            data["players"] = players
            return data
        result = self.transaction(f"lobbies/{code}", join)
        return (True, "OK") if result else (False, "Лобби недоступно, заполнено или матч уже начался")

    def get_lobby(self, code):
        return self.get(f"lobbies/{code}")

    def leave_lobby(self, code, username):
        def leave(data):
            if not data or data.get("state") != "waiting":
                return None
            players = data.get("players") or {}
            players.pop(_safe_name(username), None)
            data["players"] = players
            if not players:
                data["state"] = "closed"
            elif data.get("host") == username:
                data["host"] = next(iter(players.values()))["name"]
            return data
        return self.transaction(f"lobbies/{code}", leave)

    def set_lobby_state(self, code, state):
        self.patch(f"lobbies/{code}", {"state": state})

    def set_team(self, code, username, team):
        if team not in ("CT", "T"):
            return None
        def change(data):
            if not data or data.get("state") != "waiting":
                return None
            players = data.get("players") or {}
            key = _safe_name(username)
            if key not in players or sum(v.get("team") == team for k, v in players.items() if k != key) >= 5:
                return None
            players[key].update(team=team, ready=False)
            return data
        return self.transaction(f"lobbies/{code}", change)

    def set_ready(self, code, username, ready):
        safe = _safe_name(username)
        self.patch(f"lobbies/{code}/players/{safe}", {"ready": ready})

    # --- realtime game state ---
    def push_state(self, match_id, player_id, state):
        self.put(f"matches/{match_id}/players/{player_id}", state)

    def get_match_players(self, match_id):
        return self.get(f"matches/{match_id}/players")

    def push_event(self, match_id, event):
        self.post(f"matches/{match_id}/events", event)

    def get_events(self, match_id):
        return self.get(f"matches/{match_id}/events")

    def clear_match(self, match_id):
        self.delete(f"matches/{match_id}")

    def set_match_meta(self, match_id, meta):
        self.put(f"matches/{match_id}/meta", meta)

    def get_match_meta(self, match_id):
        return self.get(f"matches/{match_id}/meta")


def _safe_name(name):
    out = ""
    for ch in name:
        if ch.isalnum() or ch in "_-":
            out += ch
        else:
            out += "_"
    return out.lower() or "user"


class AsyncWorker:
    """Фоновые сетевые вызовы, чтобы не фризить игру."""

    def __init__(self):
        self.jobs = []
        self.lock = threading.Lock()

    def submit(self, fn, callback=None, *args, **kwargs):
        t = threading.Thread(target=self._run, args=(fn, callback, args, kwargs), daemon=True)
        t.start()

    def _run(self, fn, callback, args, kwargs):
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            result = ("__error__", str(exc))
        if callback:
            with self.lock:
                self.jobs.append((callback, result))

    def poll(self):
        with self.lock:
            jobs, self.jobs = self.jobs, []
        for cb, res in jobs:
            try:
                cb(res)
            except Exception:
                pass