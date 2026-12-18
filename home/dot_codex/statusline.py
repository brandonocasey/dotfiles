"""A Codex statusline provider using newline-delimited MCP over stdio."""

import json
import os
import re
import select
import sqlite3
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from functools import lru_cache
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


def text(value, color):
    return {"type": "text", "props": {"color": color}, "children": [value]}


def line(parts):
    return {"type": "text", "props": {"preserveWhitespace": True}, "children": parts}


def countdown(seconds):
    minutes, seconds = divmod(max(0, seconds), 60)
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


def gauge(window, minutes, now):
    used = window["used_percent"]
    reset = window.get("resets_at")
    if not reset:
        return line([f"{minutes // 60}h  {used:.0f}%"])
    duration = minutes * 60
    weekly = minutes > 1440
    clock = active if weekly else int
    start = reset - duration
    total = clock(reset) - clock(start)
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


def link(url, *children):
    return {"type": "link", "props": {"href": url}, "children": list(children)}


@lru_cache(maxsize=1)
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
                end = time.monotonic() + 1.5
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
                    for raw in lines:
                        reply = json.loads(raw)
                        if reply.get("id") == 2:
                            account = (reply.get("result") or {}).get("account") or {}
                            return (account.get("email") or "").partition("@")[0]
            finally:
                proc.stdin.close()
    except (OSError, ValueError):
        pass
    return ""


@lru_cache(maxsize=16)
def stats(thread_id):
    return {"offset": 0, "count": 0, "tokens": 0, "speed": None, "end": None}


def session(thread_id):
    data = stats(thread_id)
    if not thread_id:
        return data
    try:
        if "path" not in data:
            with closing(
                sqlite3.connect(
                    f"{CODEX.as_uri()}/state_5.sqlite?mode=ro", uri=True, timeout=0.1
                )
            ) as db:
                row = db.execute(
                    "SELECT rollout_path FROM threads WHERE id=?", (thread_id,)
                ).fetchone()
            if not row:
                return data
            path = Path(row[0]).resolve()
            if CODEX.resolve() not in path.parents or path.suffix != ".jsonl":
                return data
            data["path"] = path
        with data["path"].open("rb") as stream:
            stream.seek(data["offset"])
            for raw in stream:
                if not raw.endswith(b"\n"):
                    break
                data["offset"] += len(raw)
                if not any(
                    tag in raw[:160]
                    for tag in (
                        b'"compacted"',
                        b'"task_started"',
                        b'"task_complete"',
                        b'"token_usage_record"',
                        b'"turn_aborted"',
                    )
                ):
                    continue
                event = json.loads(raw)
                payload = event["payload"]
                if event["type"] == "compacted":
                    data["count"] += 1
                elif event["type"] == "token_usage_record":
                    data["tokens"] = (payload.get("turn_token_usage") or {}).get(
                        "output_tokens", 0
                    )
                elif event["type"] == "event_msg":
                    kind = payload.get("type")
                    if kind == "task_started":
                        data.update(tokens=0, end=None)
                    elif kind in ("task_complete", "turn_aborted"):
                        data["end"] = datetime.fromisoformat(
                            event["timestamp"]
                        ).timestamp()
                        ms = payload.get("duration_ms")
                        if ms and data["tokens"]:
                            data["speed"] = round(data["tokens"] * 1000 / ms)
    except (OSError, sqlite3.Error, ValueError, KeyError):
        pass
    return data


def command(*args, cwd=None):
    try:
        return subprocess.run(
            args, cwd=cwd, capture_output=True, text=True, check=False, timeout=0.45
        ).stdout.strip()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ""


@lru_cache(maxsize=8)
def servers(root, thread_id, tick):
    ip = command(str(HOME / ".local/bin/lan-ip"))
    listeners = {}
    pid = None
    for item in command("lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fpcn").splitlines():
        if item.startswith("p"):
            pid = item[1:]
        elif item in {"ccodex", "ceslint_d", "cprettierd", "cbiome"}:
            pid = None
        elif item.startswith("n") and pid:
            host, _, port = item[1:].rpartition(":")
            if port.isdecimal():
                listeners.setdefault(pid, []).append((host, port))
    ports = {}
    if listeners:
        for item in command(
            "lsof", "-a", "-d", "cwd", "-p", ",".join(listeners), "-Fpn"
        ).splitlines():
            if item.startswith("p"):
                pid = item[1:]
            elif item.startswith("n"):
                path = Path(item[1:])
                if not (
                    (thread_id and thread_id in path.parts)
                    or (
                        root != HOME
                        and root != Path("/")
                        and (path == root or root in path.parents)
                    )
                ):
                    continue
                for host, port in listeners.get(pid, []):
                    if host in ("*", "0.0.0.0", "[::]", ip) and ip:
                        ports[port] = ip
                    elif host in ("127.0.0.1", "[::1]"):
                        ports.setdefault(port, "localhost")
    if not ports:
        return [text(ip, "cyan"), "|"] if ip else []
    result = []
    for port, host in sorted(ports.items(), key=lambda pair: int(pair[0])):
        address = f"{host}:{port}"
        result.extend([link("http://" + address, text(address, "cyan")), "|"])
    return result


def repository(cwd):
    remote = command("git", "config", "--get", "remote.origin.url", cwd=cwd)
    match = re.fullmatch(
        r"(?:git@|https?://|ssh://git@)([\w.-]+)[:/]([\w./-]+)", remote
    )
    if match:
        return f"https://{match[1]}/{match[2].removesuffix('.git')}"
    return None


def render(state):
    thread = state.get("thread", {})
    model = thread.get("model", {})
    parts = []
    account = state.get("account", {})
    tid = thread.get("id")
    data = session(tid)
    name = ""
    if tid and (account_lookup is None or account_lookup.done()):
        name = account_name()
    if name := name or account.get("workspace", {}).get("headline"):
        parts.extend([link("https://chatgpt.com/", text(name, "cyan")), "|"])
    cwd = thread.get("workspace", {}).get("cwd")
    if cwd:
        root = Path(command("git", "rev-parse", "--show-toplevel", cwd=cwd) or cwd)
        if tid:
            parts.extend(servers(root, tid, int(time.time()) // 5))
    label = model.get("display_name") or model.get("id") or "Codex"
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
    if effort := model.get("reasoning_level"):
        effort = effort.lower()
        suffix = {"xhigh": "e", "extreme": "e", "max": "x"}.get(effort, effort[0])
        parts.append(text(suffix, "magenta"))
    if data["speed"] is not None:
        parts.append(text(f"ϟ{data['speed']}", "#999999"))
    ctx = thread.get("usage", {}).get("context", {})
    capacity = ctx.get("context_window_size")
    pct = ctx.get("used_percentage")
    if pct is None and capacity and "used_tokens" in ctx:
        pct = 100 * ctx["used_tokens"] / capacity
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
    key = thread.get("id"), thread.get("agent", {}).get("state")
    now = int(time.time())
    if key[0] and key[1]:
        if key[1] != "ready":
            last_busy[key[0]] = now
        idle = now - last_busy.setdefault(key[0], now)
        if key[1] == "ready" and data["end"]:
            idle = max(0, now - int(data["end"]))
        parts.extend(
            ["|idle ", text(f"{idle}s" if idle < 60 else countdown(idle)[0], "cyan")]
        )
    if cwd and not os.getenv("TMUX_PANE"):
        project = text("HOME" if root == HOME else root.name, "green")
        url = repository(cwd)
        parts.extend(["|", link(url, project) if url else project])
        branch = command("git", "branch", "--show-current", cwd=cwd)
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
    limits = account.get("rate_limits", [])
    limit = next(
        (v for v in limits if v.get("limit_id") == "codex"), limits[0] if limits else {}
    )
    for field, default in (("primary_limit", 300), ("secondary_limit", 10080)):
        window = limit.get(field)
        if window and window.get("used_percent") is not None:
            bar = gauge(window, window.get("window_minutes") or default, now)
            rows.append(line([link(USAGE, *bar["children"])]))
    return {"type": "col", "props": {"gap": 0}, "children": rows}


last_busy = {}


def respond(method, params):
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
        state = params.get("_meta", {}).get("com.openai/codex-statusline-state", {})
        return {
            "contents": [
                {
                    "uri": URI,
                    "mimeType": "application/json",
                    "text": json.dumps(render(state), ensure_ascii=False),
                }
            ]
        }
    raise KeyError(method)


account_lookup = None


def main():
    global account_lookup
    pool = ThreadPoolExecutor(max_workers=1)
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
                if request["method"] == "resources/read" and account_lookup is None:
                    account_lookup = pool.submit(account_name)
                reply["id"] = request["id"]
                reply["result"] = respond(request["method"], request.get("params", {}))
        except json.JSONDecodeError:
            reply["error"] = {"code": -32700, "message": "Parse error"}
        except KeyError:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        except (TypeError, ValueError, AttributeError):
            reply["error"] = {"code": -32602, "message": "Invalid parameters"}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
