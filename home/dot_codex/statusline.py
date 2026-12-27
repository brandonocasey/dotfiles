"""A Codex statusline provider using newline-delimited MCP over stdio."""

import ipaddress
import json
import math
import os
import re
import select
import socket
import sqlite3
import struct
import subprocess
import sys
import threading
import time
from collections import OrderedDict, deque
from contextlib import closing, suppress
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

URI = "ui://claude-footer/footer"
TOOL = {
    "name": "statusline",
    "title": "Claude-style usage",
    "description": "Show the current model, context and usage pace in the Codex footer.",
    "inputSchema": {"type": "object", "properties": {}},
    "_meta": {
        "openai/ui": {"entrypoints": [{"type": "statusline", "resourceUri": URI}]}
    },
}


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def text(value, color):
    return {"type": "text", "props": {"color": color}, "children": [value]}


def line(parts):
    return {"type": "text", "props": {"preserveWhitespace": True}, "children": parts}


def countdown(seconds):
    minutes, seconds = divmod(int(max(0, seconds)), 60)
    hours, minute = divmod(minutes, 60)
    if hours >= 24:
        return f"{hours // 24}d{hours % 24:02}h", "magenta"
    if hours:
        return f"{hours}h{minute:02}m", "cyan"
    if minutes >= 10:
        return f"{minutes}m", "blue"
    return f"{minutes}m{seconds:02}s", "blue"


def active(timestamp):
    local = timestamp + time.localtime(timestamp).tm_gmtoff
    days, seconds = divmod(local, 86400)
    return days * 64800 + max(0, seconds - 21600)


history = {}


def _gauge_params(window, minutes):
    used = window["used_percent"]
    if not _finite_number(used) or not _finite_number(minutes) or minutes <= 0:
        return None
    reset = window.get("resets_at")
    if not _finite_number(reset):
        return None
    duration = minutes * 60
    weekly = minutes > 1440
    clock = active if weekly else int
    start = reset - duration
    total = clock(reset) - clock(start)
    if total <= 0:
        return None
    return used, reset, duration, weekly, clock, start, total


def _fallback_gauge(window, minutes):
    used = window["used_percent"]
    if not _finite_number(used) or not _finite_number(minutes) or minutes <= 0:
        return line(["-"])
    return line([f"{int(minutes) // 60}h  {used:.0f}%"])


def gauge(window, minutes, now):
    params = _gauge_params(window, minutes)
    if params is None:
        return _fallback_gauge(window, minutes)
    used, reset, duration, weekly, clock, start, total = params
    elapsed = max(0, min(total, clock(now) - clock(start)))
    pace = 100 * elapsed / total
    step = 100 * (21600 if weekly else 900) / duration
    budget = min(100, (int(pace / step) + 1) * step)
    filled = min(50, int(used / 2 + 0.5))
    divisions = max(1, round(minutes / (1440 if weekly else 60)))
    cuts = {round(i * 50 / divisions) for i in range(1, min(divisions, 51))}
    label, color = countdown(reset - now)
    parts = [text(f"{label:>5} ", color)]
    percent_color = "green"
    for i in range(50):
        x = i * 2 + 1
        zone = 2 if x > budget + step else int(x > budget)
        if i < filled:
            percent_color = "red" if filled == 50 else ("green", "yellow", "red")[zone]
            shade = percent_color
            if i + 1 in cuts:
                shade = {"green": "#227733", "yellow": "#998833", "red": "#992222"}[
                    shade
                ]
        else:
            rgb = (
                (84, 84, 84)
                if x < pace
                else ((56, 56, 56), (74, 66, 30), (78, 38, 38))[zone]
            )
            shade = "#" + bytes(v - 22 * (i + 1 in cuts) for v in rgb).hex()
        if i and parts[-1]["props"]["color"] == shade:
            parts[-1]["children"][0] += "▇"
        else:
            parts.append(text("▇", shade))
    parts.append(text(f" {used:3.0f}% ", percent_color))
    samples = history.setdefault(minutes, deque())
    if samples and samples[-1][2] != reset:
        samples.clear()
    if not samples or samples[-1][1] != used:
        samples.append((now, used, reset))
    cutoff = now - (21600 if weekly else 1800)
    while len(samples) > 1 and samples[1][0] <= cutoff:
        samples.popleft()
    then, base, _ = samples[0] if samples[0][0] <= cutoff else (start, 0, reset)
    span = clock(now) - clock(then)
    if span < 60:
        span = now - then
    speed, hue = "-", "#999999"
    if span >= 60 and used >= base:
        rate = round((used - base) * total / (100 * span), 2)
        speed = f"{rate:.2f}×" if rate < 10 else f"{int(rate)}×"
        hue = (
            "red"
            if used + rate * (100 - pace) > 100
            else "yellow"
            if rate > 1
            else "green"
        )
    arrow = " " if abs(used - pace) * total < 3000 else "▲" if used > pace else "▼"
    parts.append(text(f"{arrow} {speed:>5}", hue))
    return line(parts)


HOME = Path.home()
CODEX = Path(os.environ.get("CODEX_HOME", HOME / ".codex"))
USAGE = "https://chatgpt.com/settings/usage"
ACCOUNT_TIMEOUT_SECONDS = 5.0
ACCOUNT_RETRY_DELAYS = (5.0, 15.0, 60.0)
COMMAND_TIMEOUT_SECONDS = 2.0
SQLITE_TIMEOUT_SECONDS = 1.0
SESSION_CACHE_SIZE = 16
LAST_BUSY_SIZE = 64
MAX_SERVER_PORTS = 8
SESSION_REFRESH_SECONDS = 1.0
WORKSPACE_REFRESH_SECONDS = 1.0
SERVERS_REFRESH_SECONDS = 5.0
UPDATE_INTERVAL_SECONDS = 15.0
EMPTY_SESSION = {"count": 0, "speed": None, "end": None}
IGNORED_SERVER_COMMANDS = frozenset({"codex", "eslint_d", "prettierd", "biome"})
ROLLOUT_EVENT_TAGS = (
    b'"compacted"',
    b'"task_started"',
    b'"task_complete"',
    b'"token_usage_record"',
    b'"turn_aborted"',
)


class BackgroundCache:
    """Returns cached values immediately and refreshes one entry at a time off-thread."""

    def __init__(self, maxsize, interval, next_delay=None):
        self._maxsize = maxsize
        self._interval = interval
        self._next_delay = next_delay or (lambda _value, _attempts: self._interval)
        self._lock = threading.Lock()
        self._entries = OrderedDict()
        self._busy = False

    def get(self, key, compute, default):
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                entry = {"value": default, "updated": None, "attempts": 0, "delay": None}
                self._entries[key] = entry
            else:
                self._entries.move_to_end(key)
            if len(self._entries) > self._maxsize:
                self._entries.popitem(last=False)
            value = entry["value"]
            updated = entry["updated"]
            delay = entry["delay"]
            stale = updated is None or (delay is not None and now - updated >= delay)
            should_start = stale and not self._busy
            if should_start:
                self._busy = True
        if should_start:
            threading.Thread(
                target=self._run, args=(key, compute), daemon=True
            ).start()
        return value

    def _run(self, key, compute):
        has_value = False
        value = None
        try:
            value = compute()
            has_value = True
        finally:
            self._finish(key, value, has_value)

    def _finish(self, key, value, has_value):
        with self._lock:
            self._busy = False
            entry = self._entries.get(key)
            if entry is None:
                return
            entry["attempts"] += 1
            if has_value:
                entry["value"] = value
            entry["updated"] = time.monotonic()
            entry["delay"] = self._next_delay(entry["value"], entry["attempts"])


def link(url, *children):
    return {"type": "link", "props": {"href": url}, "children": list(children)}


def _stop_process(proc):
    if proc.stdin:
        with suppress(OSError):
            proc.stdin.close()
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _extract_account_name(lines):
    for raw in lines:
        if not raw.strip():
            continue
        try:
            reply = json.loads(raw)
        except ValueError:
            continue
        if isinstance(reply, dict) and reply.get("id") == 2:
            account = _mapping(_mapping(reply.get("result")).get("account"))
            email = account.get("email")
            return email.partition("@")[0] if isinstance(email, str) else ""
    return None


def _account_delay(value, attempts):
    if value:
        return None
    return ACCOUNT_RETRY_DELAYS[min(attempts - 1, len(ACCOUNT_RETRY_DELAYS) - 1)]


def account_name():
    requests = [
        {
            "id": 1,
            "method": "initialize",
            "params": {"clientInfo": {"name": "footer", "version": "1"}},
        },
        {"method": "initialized"},
        {"id": 2, "method": "account/read", "params": {"refreshToken": False}},
    ]
    try:
        with subprocess.Popen(
            ["codex", "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as proc:
            try:
                proc.stdin.write(
                    b"".join(json.dumps(r).encode() + b"\n" for r in requests)
                )
                proc.stdin.flush()
                end = time.monotonic() + ACCOUNT_TIMEOUT_SECONDS
                pending = b""
                while (
                    time.monotonic() < end
                    and select.select(
                        [proc.stdout], [], [], max(0, end - time.monotonic())
                    )[0]
                ):
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    *lines, pending = (pending + chunk).split(b"\n")
                    name = _extract_account_name(lines)
                    if name is not None:
                        return name
            finally:
                _stop_process(proc)
    except (OSError, ValueError):
        pass
    return ""


session_states = OrderedDict()


def stats(thread_id):
    data = session_states.get(thread_id)
    if data is None:
        data = {
            "offset": 0,
            "ino": None,
            "count": 0,
            "tokens": 0,
            "speed": None,
            "end": None,
        }
        session_states[thread_id] = data
    else:
        session_states.move_to_end(thread_id)
    if len(session_states) > SESSION_CACHE_SIZE:
        session_states.popitem(last=False)
    return data


def _rollout_path(thread_id):
    with closing(
        sqlite3.connect(
            f"{CODEX.as_uri()}/state_5.sqlite?mode=ro",
            uri=True,
            timeout=SQLITE_TIMEOUT_SECONDS,
        )
    ) as db:
        row = db.execute(
            "SELECT rollout_path FROM threads WHERE id=?", (thread_id,)
        ).fetchone()
    if not row:
        return None
    path = Path(row[0]).resolve()
    if CODEX.resolve() not in path.parents or path.suffix != ".jsonl":
        return None
    return path


def _apply_event_msg(data, event, payload):
    kind = payload.get("type")
    if kind == "task_started":
        data.update(tokens=0, end=None)
        return
    if kind not in ("task_complete", "turn_aborted"):
        return
    ts = event.get("timestamp")
    if isinstance(ts, str):
        data["end"] = datetime.fromisoformat(ts).timestamp()
    ms = payload.get("duration_ms")
    if _finite_number(ms) and ms > 0 and data["tokens"]:
        data["speed"] = round(data["tokens"] * 1000 / ms)


def _apply_rollout_line(data, raw):
    if not any(tag in raw[:160] for tag in ROLLOUT_EVENT_TAGS):
        return
    try:
        event = json.loads(raw)
        if not isinstance(event, dict):
            return
        payload = _mapping(event.get("payload"))
        event_type = event.get("type")
        if event_type == "compacted":
            data["count"] += 1
        elif event_type == "token_usage_record":
            tokens = _mapping(payload.get("turn_token_usage")).get("output_tokens", 0)
            if _finite_number(tokens):
                data["tokens"] = tokens
        elif event_type == "event_msg":
            _apply_event_msg(data, event, payload)
    except (ValueError, KeyError, TypeError):
        return


def session(thread_id):
    data = stats(thread_id)
    if not thread_id:
        return dict(EMPTY_SESSION)
    try:
        if "path" not in data:
            path = _rollout_path(thread_id)
            if path is None:
                return dict(EMPTY_SESSION)
            data["path"] = path
        file_stat = data["path"].stat()
        if file_stat.st_ino == data["ino"] and file_stat.st_size == data["offset"]:
            return {"count": data["count"], "speed": data["speed"], "end": data["end"]}
        if data["ino"] is not None and (
            file_stat.st_ino != data["ino"] or file_stat.st_size < data["offset"]
        ):
            data.update(offset=0, count=0, tokens=0, speed=None, end=None)
        data["ino"] = file_stat.st_ino
        with data["path"].open("rb") as stream:
            stream.seek(data["offset"])
            for raw in stream:
                if not raw.endswith(b"\n"):
                    break
                data["offset"] += len(raw)
                _apply_rollout_line(data, raw)
    except (OSError, sqlite3.Error):
        pass
    return {"count": data["count"], "speed": data["speed"], "end": data["end"]}


def command(*args, cwd=None):
    try:
        return subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
            timeout=COMMAND_TIMEOUT_SECONDS,
        ).stdout.strip()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ""


def lan_ip():
    if sys.platform == "linux":
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("1.1.1.1", 80))
                return sock.getsockname()[0]
        except OSError:
            pass
    return command(str(HOME / ".local/bin/lan-ip"))


def _format_proc_host(addr_hex, is_v6):
    if not is_v6:
        return str(ipaddress.IPv4Address(struct.pack("=I", int(addr_hex, 16))))
    words = [int(addr_hex[i : i + 8], 16) for i in range(0, 32, 8)]
    addr = ipaddress.IPv6Address(struct.pack("=4I", *words))
    return str(addr.ipv4_mapped) if addr.ipv4_mapped is not None else f"[{addr}]"


def _proc_listening_inodes():
    inodes = {}
    found_table = False
    for table, is_v6 in (("/proc/net/tcp", False), ("/proc/net/tcp6", True)):
        try:
            lines = Path(table).read_text(encoding="ascii").splitlines()[1:]
            found_table = True
        except OSError:
            continue
        for entry in lines:
            cols = entry.split()
            if len(cols) < 10 or cols[3] != "0A":
                continue
            addr_hex, port_hex = cols[1].split(":")
            port = str(int(port_hex, 16))
            host = _format_proc_host(addr_hex, is_v6)
            inodes.setdefault(cols[9], []).append((host, port))
    return inodes if found_table else None


def _matching_socket_endpoints(fd_dir, inodes):
    with os.scandir(fd_dir) as fds:
        fd_paths = [fd.path for fd in fds]
    matches = []
    for fd_path in fd_paths:
        try:
            target = os.readlink(fd_path)
        except OSError:
            continue
        if target.startswith("socket:[") and target.endswith("]"):
            matches.extend(inodes.get(target[8:-1], ()))
    return matches


def _pid_server_entry(proc_path, inodes):
    try:
        comm = Path(proc_path, "comm").read_text(encoding="utf-8", errors="replace").strip()
        if comm in IGNORED_SERVER_COMMANDS:
            return None
        matches = _matching_socket_endpoints(f"{proc_path}/fd", inodes)
        if not matches:
            return None
        return Path(os.readlink(f"{proc_path}/cwd")), matches
    except OSError:
        return None


def _proc_server_entries():
    inodes = _proc_listening_inodes()
    if inodes is None:
        return None
    if not inodes:
        return []
    entries = []
    with os.scandir("/proc") as procs:
        for proc in procs:
            if not proc.name.isdecimal():
                continue
            entry = _pid_server_entry(proc.path, inodes)
            if entry is not None:
                entries.append(entry)
    return entries


def _parse_lsof_listeners():
    listeners = {}
    pid = None
    for item in command("lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fpcn").splitlines():
        if item.startswith("p"):
            pid = item[1:]
        elif item.startswith("c") and item[1:] in IGNORED_SERVER_COMMANDS:
            pid = None
        elif item.startswith("n") and pid:
            host, _, port = item[1:].rpartition(":")
            if port.isdecimal():
                listeners.setdefault(pid, []).append((host, port))
    return listeners


def _lsof_server_entries():
    listeners = _parse_lsof_listeners()
    if not listeners:
        return []
    entries = []
    pid = None
    for item in command(
        "lsof", "-a", "-d", "cwd", "-p", ",".join(listeners), "-Fpn"
    ).splitlines():
        if item.startswith("p"):
            pid = item[1:]
        elif item.startswith("n") and pid in listeners:
            entries.append((Path(item[1:]), listeners[pid]))
    return entries


def _path_matches(path, root, thread_id):
    return bool(thread_id) and thread_id in path.parts


def _format_server_ports(entries, root, thread_id, ip):
    ports = {}
    for path, endpoints in entries:
        if not _path_matches(path, root, thread_id):
            continue
        for host, port in endpoints:
            if host in ("*", "0.0.0.0", "[::]", ip) and ip:
                ports[port] = ip
            elif host in ("127.0.0.1", "[::1]"):
                ports.setdefault(port, "localhost")
    ordered = sorted(ports.items(), key=lambda pair: int(pair[0]))
    result = [text(ip, "cyan"), "|"] if ip else []
    for port, host in ordered[:MAX_SERVER_PORTS]:
        address = f"{host}:{port}"
        result.extend([link("http://" + address, text(address, "cyan")), "|"])
    if len(ordered) > MAX_SERVER_PORTS:
        result.extend([text(f"+{len(ordered) - MAX_SERVER_PORTS}", "cyan"), "|"])
    return result


def servers(root, thread_id):
    ip = lan_ip()
    entries = _proc_server_entries() if sys.platform == "linux" else None
    if entries is None:
        entries = _lsof_server_entries()
    return _format_server_ports(entries, root, thread_id, ip)


def repository(cwd):
    remote = command(
        "git", "--no-optional-locks", "config", "--get", "remote.origin.url", cwd=cwd
    )
    match = re.fullmatch(
        r"(?:git@|https?://|ssh://git@)([\w.-]+)[:/]([\w./-]+)", remote
    )
    if match:
        return f"https://{match[1]}/{match[2].removesuffix('.git')}"
    return None


def read_git(cwd, include_repo):
    raw_root = command(
        "git", "--no-optional-locks", "rev-parse", "--show-toplevel", cwd=cwd
    )
    if not raw_root:
        return {"root": Path(cwd), "url": None, "branch": ""}
    root = Path(raw_root)
    url = repository(cwd) if include_repo else None
    branch = (
        command("git", "--no-optional-locks", "branch", "--show-current", cwd=cwd)
        if include_repo
        else ""
    )
    return {"root": root, "url": url, "branch": branch}


account_cache = BackgroundCache(maxsize=1, interval=None, next_delay=_account_delay)
session_cache = BackgroundCache(
    maxsize=SESSION_CACHE_SIZE, interval=SESSION_REFRESH_SECONDS
)
git_cache = BackgroundCache(maxsize=8, interval=WORKSPACE_REFRESH_SECONDS)
servers_cache = BackgroundCache(maxsize=8, interval=SERVERS_REFRESH_SECONDS)


def _nonempty_str(value):
    return value if isinstance(value, str) and value else None


def _context_usage(thread):
    ctx = _mapping(_mapping(thread.get("usage")).get("context"))
    raw_capacity = ctx.get("context_window_size")
    capacity = raw_capacity if _finite_number(raw_capacity) and raw_capacity > 0 else None
    pct = ctx.get("used_percentage")
    if not _finite_number(pct):
        used_tokens = ctx.get("used_tokens")
        pct = (
            100 * used_tokens / capacity
            if capacity and _finite_number(used_tokens)
            else None
        )
    return capacity, pct if _finite_number(pct) else None


def _idle_seconds(tid, agent_state, end, now):
    if agent_state != "ready":
        last_busy[tid] = now
    last_busy.setdefault(tid, now)
    last_busy.move_to_end(tid)
    if len(last_busy) > LAST_BUSY_SIZE:
        last_busy.popitem(last=False)
    if agent_state == "ready" and end:
        return max(0, now - int(end))
    return now - last_busy[tid]


def _select_rate_limit(account):
    raw_limits = account.get("rate_limits")
    if not isinstance(raw_limits, list):
        return {}
    limits = [v for v in raw_limits if isinstance(v, dict)]
    return next(
        (v for v in limits if v.get("limit_id") == "codex"),
        limits[0] if limits else {},
    )


def render(state):
    state = _mapping(state)
    thread = _mapping(state.get("thread"))
    model = _mapping(thread.get("model"))
    parts = []
    account = _mapping(state.get("account"))
    tid = _nonempty_str(thread.get("id"))
    data = (
        session_cache.get(tid, lambda: session(tid), EMPTY_SESSION)
        if tid
        else EMPTY_SESSION
    )
    name = account_cache.get("account", account_name, "") if tid else ""
    if name := name or _mapping(account.get("workspace")).get("headline"):
        parts.extend([link("https://chatgpt.com/", text(str(name), "cyan")), "|"])
    cwd = _nonempty_str(_mapping(thread.get("workspace")).get("cwd"))
    show_repo = False
    if cwd:
        show_repo = not os.getenv("TMUX_PANE")
        git_info = git_cache.get(
            (cwd, show_repo),
            lambda: read_git(cwd, show_repo),
            {"root": Path(cwd), "url": None, "branch": ""},
        )
        root = git_info["root"]
        if tid:
            parts.extend(servers_cache.get((root, tid), lambda: servers(root, tid), []))
    label = _nonempty_str(model.get("display_name") or model.get("id")) or "Codex"
    match = re.fullmatch(
        r"GPT[- ](\d+(?:\.\d+)?)(?:[- ]([a-z]+))?", label, re.IGNORECASE
    )
    if match:
        version, family = match.groups()
        label = (family or "GPT")[0].upper() + version
    else:
        label = {
            "gpt-reserve": "R",
            "codex auto review": "CAR",
            "codex-auto-review": "CAR",
        }.get(label.lower(), label)
    parts.append(text(label, "blue"))
    effort = _nonempty_str(model.get("reasoning_level"))
    if effort:
        effort = effort.lower()
        suffix = {"xhigh": "e", "extreme": "e", "max": "x"}.get(effort, effort[0])
        parts.append(text(suffix, "magenta"))
    if data["speed"] is not None:
        parts.append(text(f"ϟ{data['speed']}", "#999999"))
    capacity, pct = _context_usage(thread)
    if pct is not None:
        parts.append("|")
        if capacity:
            parts.append(
                f"{capacity / 1e6:g}M:"
                if capacity >= 1e6
                else f"{capacity / 1000:.0f}k:"
            )
        parts.append(
            text(
                f"{pct:.0f}%",
                "red" if pct >= 80 else "yellow" if pct >= 65 else "green",
            )
        )
    if data["count"]:
        parts.extend(
            [":" if pct is not None else "|", text(f"⟳{data['count']}", "#999999")]
        )
    agent_state = _nonempty_str(_mapping(thread.get("agent")).get("state"))
    now = int(time.time())
    if tid and agent_state:
        idle = _idle_seconds(tid, agent_state, data["end"], now)
        parts.extend(
            ["|idle ", text(f"{idle}s" if idle < 60 else countdown(idle)[0], "cyan")]
        )
    if cwd and show_repo:
        project = text("HOME" if root == HOME else root.name, "green")
        url = git_info["url"]
        parts.extend(["|", link(url, project) if url else project])
        branch = git_info["branch"]
        if branch:
            host = urlsplit(url).hostname if url else None
            if host in ("github.com", "gitlab.com", "bitbucket.org"):
                route = {
                    "github.com": "tree",
                    "gitlab.com": "-/tree",
                    "bitbucket.org": "src",
                }[host]
                parts.extend(["#", link(f"{url}/{route}/{quote(branch)}", branch)])
            else:
                parts.extend(["#", branch])
    rows = [line(parts)]
    limit = _select_rate_limit(account)
    for field, default in (("primary_limit", 300), ("secondary_limit", 10080)):
        window = _mapping(limit.get(field))
        if _finite_number(window.get("used_percent")):
            bar = gauge(window, window.get("window_minutes") or default, now)
            rows.append(line([link(USAGE, *bar["children"])]))
    return {"type": "col", "props": {"gap": 0}, "children": rows}


last_busy = OrderedDict()
_cached_footer = {"updated": None, "text": None}


def respond(method, params):
    params = _mapping(params)
    if method == "initialize":
        return {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "claude-footer", "version": "1.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [TOOL]}
    if method == "tools/call":
        if params.get("name") != TOOL["name"]:
            raise ValueError("Unknown tool name")
        return {
            "content": [{"type": "text", "text": f"The statusline resource is {URI}."}]
        }
    if method == "resources/list":
        return {
            "resources": [
                {"name": "footer", "uri": URI, "mimeType": "application/json"}
            ]
        }
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError("Unknown resource URI")
        now = time.monotonic()
        updated = _cached_footer["updated"]
        if updated is None or now - updated >= UPDATE_INTERVAL_SECONDS:
            state = _mapping(params.get("_meta")).get(
                "com.openai/codex-statusline-state", {}
            )
            _cached_footer["text"] = json.dumps(render(state), ensure_ascii=False)
            _cached_footer["updated"] = now
        return {
            "contents": [
                {
                    "uri": URI,
                    "mimeType": "application/json",
                    "text": _cached_footer["text"],
                }
            ]
        }
    raise KeyError(method)


def main():
    for line in sys.stdin.buffer:
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            request = json.loads(line)
            if not isinstance(request, dict) or not isinstance(
                request.get("method"), str
            ):
                reply["error"] = {"code": -32600, "message": "Invalid request"}
            elif "id" not in request:
                continue
            else:
                reply["id"] = request["id"]
                reply["result"] = respond(request["method"], request.get("params", {}))
        except json.JSONDecodeError:
            reply["error"] = {"code": -32700, "message": "Parse error"}
        except KeyError:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        except (TypeError, ValueError, AttributeError):
            reply["error"] = {"code": -32602, "message": "Invalid parameters"}
        try:
            print(json.dumps(reply), flush=True)
        except BrokenPipeError:
            return


if __name__ == "__main__":
    main()
