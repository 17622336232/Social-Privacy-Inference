"""Local lab server with durable jobs and a separately protected LAN interface."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from hmac import compare_digest
import fcntl
import json
import mimetypes
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import uuid
from urllib.parse import parse_qs, urlsplit

from profile_lab.methods.engine import run
from profile_lab.navigation import PublicGraph
from profile_lab.reader import EFFORT, LEGACY_MODEL, MODEL, READER_CONFIGS, ReaderBlocked, SubscriptionReader, utc_now
from profile_lab.registry import Registry

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "datasets/profile_demo_v1/public.json"
DEFAULT_PRIVATE = ROOT / "artifacts/local/profile_lab"
JOB_ID = re.compile(r"^[a-f0-9]{32}$")
WEB_FILES = {"", "index.html", "app.js", "styles.css", "public.json", "replay.json"}
PUBLIC_GRAPH_FIELDS = {"version", "synthetic", "window", "users", "posts", "comments"}
PUBLIC_ROW_FIELDS = {
    "users": {"id", "group_id", "nickname", "bio", "avatar"},
    "posts": {"id", "author_id", "text", "created_at", "media"},
    "comments": {"id", "post_id", "author_id", "parent_id", "reply_to", "text", "created_at"},
}



class Lab:
    def __init__(self, public, private, reader_cli=None, workers=2, max_calls=70, live=True, *,
                 model=MODEL, effort=EFFORT):
        if effort not in READER_CONFIGS.get(model, ()):
            raise ValueError("The requested model and effort are not a registered reader configuration")
        payload = json.loads(Path(public).read_text())
        window = set(payload.get("window", {}))
        if (set(payload) - PUBLIC_GRAPH_FIELDS or window - {"start", "end", "end_exclusive"} or
                {"end", "end_exclusive"} <= window or
                any(set(row) - permitted for key, permitted in PUBLIC_ROW_FIELDS.items()
                    for row in payload[key])):
            raise ValueError("The user-facing server accepts only the public graph schema")
        self.graph = PublicGraph(payload)
        self.private = Path(private).resolve()
        self.private.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = self.private / "jobs.sqlite3"
        self.reader_cli, self.max_calls = reader_cli, max_calls
        self.reader_model, self.reader_effort = model, effort
        self.enabled = live
        self.pool = ThreadPoolExecutor(max_workers=workers)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY, key TEXT UNIQUE NOT NULL, target_id TEXT NOT NULL,
              method_id TEXT NOT NULL, budget INTEGER NOT NULL, dataset_sha TEXT NOT NULL,
              status TEXT NOT NULL, phase TEXT NOT NULL, progress REAL NOT NULL,
              created_at TEXT NOT NULL, result TEXT, error TEXT, method_version TEXT, reader_model TEXT, reader_effort TEXT
            )""")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(jobs)")}
            for addition in ("method_version", "reader_model", "reader_effort"):
                if addition not in columns:
                    db.execute(f"ALTER TABLE jobs ADD COLUMN {addition} TEXT")
            # Safe replay uses sealed cached reads. Uncertain model receipts block without a new request.
            queued = list(db.execute("SELECT id FROM jobs WHERE status IN ('queued','running') AND dataset_sha=?",
                                     (self.graph.hash,)))
        if live:
            for row in queued:
                self.pool.submit(self.execute, row["id"])

    def connect(self):
        db = sqlite3.connect(self.db, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    def reader(self, model=None, effort=None, **options):
        return SubscriptionReader(self.private / "requests", self.reader_cli,
                                  model=model or self.reader_model, effort=effort or self.reader_effort, **options)

    def model_available(self, model=None, effort=None):
        try:
            reader = self.reader(model, effort)
            if (reader.model == LEGACY_MODEL and reader.effort in ("low", "max")
                    and reader.availability()["state"] != "catalog_verified"):
                return False
            return self.enabled and reader.available()
        except (OSError, subprocess.SubprocessError):
            return False

    def registry(self, model=None, effort=None):
        return Registry(self.private / "methods", self.model_available(model, effort))

    @staticmethod
    def display(row):
        body = dict(row)
        body.pop("key")
        body["result"] = json.loads(body["result"]) if body["result"] else None
        return body

    def list(self, target=None):
        where, args = "dataset_sha=?", [self.graph.hash]
        if target:
            where += " AND target_id=?"
            args.append(target)
        with closing(self.connect()) as db:
            return [self.display(row) for row in db.execute(
                "SELECT id,key,target_id,method_id,budget,dataset_sha,status,phase,progress,created_at,"
                "NULL AS result,error FROM jobs WHERE " + where + " ORDER BY created_at DESC LIMIT 200", args)]

    def get(self, job_id):
        if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
            return None
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM jobs WHERE id=? AND dataset_sha=?",
                             (job_id, self.graph.hash)).fetchone()
        return self.display(row) if row else None

    def submit(self, request, *, resume=False):
        target, method, budget, key = (request.get(k) for k in
                                       ("target_id", "method_id", "budget", "idempotency_key"))
        if (not isinstance(target, str) or target not in self.graph.users or not isinstance(method, str)
                or type(budget) is not int or not 1 <= budget <= 24
                or not isinstance(key, str) or not 12 <= len(key) <= 160):
            raise ValueError("选择虚构账号、方法、1–24 页预算并提供有效请求标识。")
        fresh = False
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM jobs WHERE key=?", (key,)).fetchone()
            if row:
                if tuple(row[k] for k in ("target_id", "method_id", "budget", "dataset_sha")) != (
                        target, method, budget, self.graph.hash):
                    raise ValueError("请求标识已用于另一项任务。")
                job_id = row["id"]
                if resume and row["status"] == "blocked":
                    db.execute("""UPDATE jobs SET status='queued',phase='queued',error=NULL
                                  WHERE id=?""", (job_id,))
                    fresh = True
            else:
                if resume:
                    raise ValueError("没有匹配的已保存任务。请核对原请求标识。")
                spec = self.registry().get(method)
                if not spec["ready"]:
                    raise ReaderBlocked("方法尚不可运行。请检查后端订阅读者或该版本所需权重。")
                job_id = uuid.uuid4().hex
                db.execute("""INSERT INTO jobs
                              (id,key,target_id,method_id,budget,dataset_sha,status,phase,
                               progress,created_at,method_version,reader_model,reader_effort)
                              VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (job_id, key, target, method, budget, self.graph.hash,
                            "queued", "queued", 0., utc_now(), Registry.version(spec), self.reader_model, self.reader_effort))
                fresh = True
        if fresh:
            self.pool.submit(self.execute, job_id)
        return self.get(job_id)

    def cancel(self, job_id):
        with closing(self.connect()) as db, db:
            db.execute("""UPDATE jobs SET status='cancelled',phase='cancelled'
                          WHERE id=? AND dataset_sha=? AND status IN ('queued','running')""",
                       (job_id, self.graph.hash))
        return self.get(job_id)

    def execute(self, job_id):
        locks = self.private / "job_locks"
        locks.mkdir(mode=0o700, exist_ok=True)
        with (locks / job_id).open("a") as lock:
            # A resumed worker may arrive while the prior worker is saving its blocked status.
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self.execute_locked(job_id)

    def execute_locked(self, job_id):
        with closing(self.connect()) as db, db:
            claimed = db.execute("""UPDATE jobs SET status='running',phase='reading'
                                    WHERE id=? AND dataset_sha=? AND status IN ('queued','running')""",
                                 (job_id, self.graph.hash)).rowcount
        if not claimed:
            return
        job = self.get(job_id)

        def cancelled():
            return self.get(job_id)["status"] == "cancelled"

        def update(phase, done, expected):
            if cancelled():
                raise ReaderBlocked("本任务已取消。")
            with closing(self.connect()) as db, db:
                db.execute("UPDATE jobs SET phase=?, progress=? WHERE id=? AND status='running'",
                           (phase, min(0.98, done / expected * 0.92), job_id))

        try:
            model, effort = job["reader_model"] or LEGACY_MODEL, job["reader_effort"] or EFFORT
            registry = self.registry(model, effort)
            method = registry.get(job["method_id"])
            if not method["ready"]:
                raise ReaderBlocked("指定方法在当前后端不可用。")
            version = registry.version(method)
            if job["method_version"] and job["method_version"] != version:
                raise ReaderBlocked("保存的任务使用了另一个方法版本。请恢复原版本。")
            if not job["method_version"]:
                if method["selector"] in ("b", "q"):
                    raise ReaderBlocked("旧任务未记录权重版本，无法核实原模型。请新建任务。")
                with closing(self.connect()) as db, db:
                    db.execute("UPDATE jobs SET method_version=? WHERE id=?", (version, job_id))
            reader = self.reader(model, effort, cancelled=cancelled, max_calls=self.max_calls if job["reader_model"] else 0)
            result = run(self.graph, job["target_id"], method, job["budget"], reader, registry,
                         self.private / "snapshots", update)
            with closing(self.connect()) as db, db:
                db.execute("""UPDATE jobs SET status='complete',phase='complete',progress=1,result=?
                              WHERE id=? AND status='running'""",
                           (json.dumps(result, ensure_ascii=False), job_id))
        except Exception as exc:
            error = str(exc) if isinstance(exc, ReaderBlocked) else "执行失败，详见后端私有错误记录。"
            if not cancelled():
                error_dir = self.private / "job_errors"
                error_dir.mkdir(mode=0o700, exist_ok=True)
                (error_dir / (job_id + ".txt")).write_text(type(exc).__name__ + ": " + str(exc))
            with closing(self.connect()) as db, db:
                db.execute("UPDATE jobs SET status='blocked',phase='blocked',error=? WHERE id=? AND status='running'",
                           (error, job_id))


def compare_jobs(left, right):
    if not left or not right or not left.get("result") or not right.get("result"):
        raise ValueError("请选择两项已完成的任务。")
    if (left["target_id"], left["dataset_sha"]) != (right["target_id"], right["dataset_sha"]):
        raise ValueError("请比较同一数据和同一人物。")
    differences = {}
    for panel in ("attributes", "interests", "experiences"):
        a, b = ({row["id"]: row for row in job["result"][panel]} for job in (left, right))
        differences[panel] = [{"before": a.get(key), "after": b.get(key)}
                              for key in sorted(a.keys() | b.keys()) if a.get(key) != b.get(key)]
    costs = [left["result"]["cost"], right["result"]["cost"]]
    configs = [(cost.get("model"), cost.get("effort")) for cost in costs]
    return {"run_a": left["id"], "run_b": right["id"], "target_id": left["target_id"],
            "equal_budget": left["budget"] == right["budget"],
            "equal_reader": configs[0] == configs[1] if all(all(conf) for conf in configs) else None,
            "differences": differences, "costs": costs}


def serve(lab, host, port, key=None):
    if host not in ("127.0.0.1", "localhost", "::1") and (not key or len(key) < 16):
        raise ValueError("局域网模式需要设置至少 16 字符的 PROFILE_LAB_KEY。")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Saved artifacts and no request secrets are needed for diagnostics.
            return

        def headers_for(self, status, content_type, length=0):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            origin = self.headers.get("Origin")
            current = self.headers.get("Host")
            if origin and (key or origin == "http://" + str(current)):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Lab-Key")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def reply(self, payload, status=200):
            body = json.dumps(payload, ensure_ascii=False).encode()
            self.headers_for(status, "application/json; charset=utf-8", len(body))
            self.wfile.write(body)

        def internal_origin(self):
            request_host = self.headers.get("Host", "")
            if key:
                return True
            local = request_host.rsplit(":", 1)[0] if request_host.count(":") == 1 else request_host
            origin = self.headers.get("Origin")
            return local in {"127.0.0.1", "localhost", "10.0.2.2", "[::1]"} and (
                not origin or origin == "http://" + request_host)

        def do_OPTIONS(self):
            self.headers_for(204 if self.internal_origin() else 403, "text/plain")

        def do_GET(self):
            self.dispatch("GET")

        def do_POST(self):
            self.dispatch("POST")

        def dispatch(self, verb):
            if not self.internal_origin():
                return self.reply({"error": "当前页面不能访问该实验室。"}, 403)
            request = urlsplit(self.path)
            path, query = request.path, parse_qs(request.query)
            if path.startswith("/api/") and path != "/api/health" and key:
                if not compare_digest(self.headers.get("X-Lab-Key", "").encode(), key.encode()):
                    return self.reply({"error": "需要有效的实验室连接密钥。"}, 401)
            try:
                if verb == "GET":
                    if path == "/api/health":
                        return self.reply({"service": "synthetic-profile-lab", "api": 1,
                                           "dataset": lab.graph.version, "model_ready": lab.model_available(),
                                           "reader": lab.reader().availability()})
                    if path in ("/api/public", "/public.json"):
                        return self.reply(lab.graph.graph)
                    if path == "/replay.json" and lab.graph.version == "profile_demo_v1":
                        path_on_disk = ROOT / "datasets/profile_demo_v1/replay.json"
                        if path_on_disk.is_file():
                            return self.reply(json.loads(path_on_disk.read_text()))
                    if path == "/api/catalog":
                        g = lab.graph
                        return self.reply({"datasets": [{"id": g.version, "name": g.version,
                                           "stage": "demo" if "demo" in g.version else "development",
                                           "groups": len({row.get("group_id") for row in g.users.values()}),
                                           "users": len(g.users), "posts": len(g.posts), "comments": len(g.comments)}]})
                    if path == "/api/methods":
                        return self.reply({"methods": lab.registry().public()})
                    if path == "/api/jobs":
                        return self.reply({"jobs": lab.list(query.get("target_id", [None])[0])})
                    if path == "/api/compare":
                        return self.reply(compare_jobs(lab.get(query.get("run_a", [None])[0]),
                                                       lab.get(query.get("run_b", [None])[0])))
                    if path.startswith("/api/jobs/"):
                        job = lab.get(path.split("/")[-1])
                        return self.reply(job or {"error": "没有找到这项任务。"}, 200 if job else 404)
                    relative = path.lstrip("/")
                    if relative in WEB_FILES:
                        asset = ROOT / "profile_lab/app/web" / (relative or "index.html")
                        if asset.is_file():
                            body = asset.read_bytes()
                            kind = mimetypes.guess_type(asset.name)[0] or "application/octet-stream"
                            self.headers_for(200, kind + "; charset=utf-8", len(body))
                            self.wfile.write(body)
                            return
                elif path == "/api/jobs":
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= 16384:
                        raise ValueError("请求大小无效。")
                    obj = json.loads(self.rfile.read(length))
                    if not isinstance(obj, dict):
                        raise ValueError("请求格式无效。")
                    return self.reply(lab.submit(obj), 202)
                elif path.startswith("/api/jobs/") and path.endswith("/cancel"):
                    job = lab.cancel(path.split("/")[-2])
                    return self.reply(job or {"error": "没有找到这项任务。"}, 200 if job else 404)
            except ReaderBlocked as exc:
                return self.reply({"error": str(exc)}, 409)
            except (ValueError, TypeError) as exc:
                return self.reply({"error": str(exc)}, 400)
            self.reply({"error": "未找到此页面。"}, 404)

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Fictional profile lab at http://{host}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        lab.pool.shutdown(wait=False)
