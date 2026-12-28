"""FastAPI entry point for the local synthetic-data workspace."""
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.engine import DEFAULT_RULES, FIELDS, MAX_FINDINGS, VERSION, Rule, validate
from app.ingest import MAX_BYTES, InputError, read_table
from app.reports import export
from app.store import Store, compare, public_finding, timestamp

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = {
    "seeded": "visits_seeded.csv", "one_fix": "visits_one_fix.csv",
    "clean": "visits_clean.csv", "excel": "visits_seeded.xlsx",
}
MAX_CONFIG = 48 * 1024
MAX_BODY = MAX_BYTES + MAX_CONFIG + 8192


class RunOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mapping: dict[str, str] | None = Field(None, max_length=64)
    rules: list[Rule] | None = Field(None, min_length=1, max_length=40)

    @model_validator(mode="after")
    def unique_rules(self):
        if self.rules and len({rule.id for rule in self.rules}) != len(self.rules):
            raise ValueError("Rule IDs must be unique.")
        return self


class DemoOptions(RunOptions):
    sample: Literal["seeded", "one_fix", "clean", "excel"]


class RequestLimits:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])

        async def send_protected(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + [
                    (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"),
                    (b"content-security-policy", b"default-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"),
                    (b"cache-control", b"no-store"),
                ]
            await send(message)

        if scope["path"].startswith("/api/"):
            origin = headers.get(b"origin")
            expected = scope["scheme"].encode() + b"://" + headers.get(b"host", b"")
            if headers.get(b"sec-fetch-site") == b"cross-site" or (origin and origin != expected):
                return await JSONResponse({"detail": "Cross-origin API requests are disabled."}, 403)(
                    scope, receive, send_protected
                )
        if scope["method"] == "POST":
            limit = MAX_BODY if scope["path"] in {"/api/inspect", "/api/runs"} else MAX_CONFIG
            content_length = headers.get(b"content-length")
            if content_length and (not content_length.isdigit() or len(content_length) > 10 or int(content_length) > limit):
                return await JSONResponse({"detail": "Request exceeds the upload limit."}, 413)(
                    scope, receive, send_protected
                )
            body = bytearray()
            while True:
                part = await receive()
                if part["type"] == "http.disconnect":
                    return
                body.extend(part.get("body", b""))
                if len(body) > limit:
                    return await JSONResponse({"detail": "Request exceeds the upload limit."}, 413)(
                        scope, receive, send_protected
                    )
                if not part.get("more_body"):
                    break

            pending = True

            async def replay():
                nonlocal pending
                if pending:
                    pending = False
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            return await self.app(scope, replay, send_protected)
        return await self.app(scope, receive, send_protected)


async def parsed_upload(request, allow_config=False):
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        raise HTTPException(415, "Send the file as multipart form data.")
    async with request.form(max_files=1, max_fields=int(allow_config), max_part_size=MAX_CONFIG) as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(422, "Include a file field.")
        raw = await upload.read(MAX_BYTES + 1)
        name = upload.filename or ""
        config = form.get("config", "{}")
        if set(form) - ({"file", "config"} if allow_config else {"file"}):
            raise HTTPException(422, "Unexpected upload fields.")
    try:
        options = RunOptions.model_validate_json(config)
    except (ValidationError, TypeError) as exc:
        raise HTTPException(422, "Invalid configuration. Check rule parameters, severities and IDs.") from exc
    try:
        frame = await run_in_threadpool(read_table, raw, name)
    except InputError as exc:
        raise HTTPException(422, str(exc)) from exc
    source = "xlsx" if name.lower().endswith(".xlsx") else "csv"
    return frame, source, options


def suggest_mapping(columns, targets=FIELDS):
    return {target: target for target in targets if target in columns}


def build_run(frame, source, options, store, key):
    rules = options.rules or DEFAULT_RULES
    targets = set(FIELDS) | {field for rule in rules for field in (rule.field, rule.other) if field}
    mapping = options.mapping if options.mapping is not None else suggest_mapping(frame.columns, sorted(targets))
    if (set(mapping) - targets or set(mapping.values()) - set(frame.columns)
            or len(set(mapping.values())) != len(mapping)):
        raise HTTPException(422, "Map each target to a different existing source column.")
    mapped = frame[list(mapping.values())].rename(columns={value: target for target, value in mapping.items()})
    try:
        findings, summary = validate(mapped, rules, key)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    run = {
        "id": str(uuid4()), "created_at": timestamp(), "source": source,
        "config": {"engine": VERSION, "mapped_fields": sorted(mapping),
                   "rules": [rule.model_dump(exclude_none=True) for rule in sorted(rules, key=lambda rule: rule.id)]},
        "summary": summary, "findings": findings,
    }
    store.save(run)
    return run


def create_app(db_path=None):
    store = Store(db_path or os.environ.get("DATAGUARD_DB", ROOT / "instance" / "dataguard.sqlite3"))

    @asynccontextmanager
    async def lifespan(application):
        application.state.key = store.initialize()
        yield

    api = FastAPI(title="DataGuard Clinical", version="1.0.0", lifespan=lifespan, docs_url=None, redoc_url=None)
    api.add_middleware(RequestLimits)
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
    api.mount("/assets", StaticFiles(directory=ROOT / "app" / "static"), name="assets")

    @api.exception_handler(RequestValidationError)
    async def invalid_config(_request, exc):
        issues = [".".join(str(part) for part in error["loc"]) + ": " + error["msg"]
                  for error in exc.errors()[:5]]
        return JSONResponse({"detail": " ".join(issues)}, status_code=422)

    @api.get("/", include_in_schema=False)
    def home():
        return FileResponse(ROOT / "app" / "static" / "index.html")

    @api.get("/health")
    def health():
        return {"status": "ok"}

    @api.get("/api/schema")
    def schema():
        return {"fields": FIELDS, "rules": [rule.model_dump(exclude_none=True) for rule in DEFAULT_RULES]}

    @api.post("/api/rules/check")
    def check_rules(options: RunOptions):
        return {"rules": [rule.model_dump(exclude_none=True) for rule in (options.rules or DEFAULT_RULES)]}

    @api.get("/api/examples/{sample}")
    def sample_file(sample: Literal["seeded", "one_fix", "clean", "excel"]):
        name = EXAMPLES[sample]
        return FileResponse(ROOT / "data" / name, filename=name)

    @api.post("/api/inspect")
    async def inspect(request: Request):
        frame, source, _ = await parsed_upload(request)
        return {"columns": list(frame.columns), "rows": len(frame), "source": source,
                "mapping": suggest_mapping(frame.columns)}

    @api.post("/api/runs", status_code=201)
    async def submit(request: Request):
        frame, source, options = await parsed_upload(request, allow_config=True)
        run = await run_in_threadpool(build_run, frame, source, options, store, request.app.state.key)
        return {field: value for field, value in run.items() if field != "findings"}

    @api.post("/api/demo", status_code=201)
    def demo(options: DemoOptions):
        name = EXAMPLES[options.sample]
        frame = read_table((ROOT / "data" / name).read_bytes(), name)
        run = build_run(frame, name.rsplit(".", 1)[1], options, store, api.state.key)
        return {field: value for field, value in run.items() if field != "findings"}

    def require_run(run_id):
        run = store.get(str(run_id))
        if run is None:
            raise HTTPException(404, "Run not found.")
        return run

    @api.get("/api/runs")
    def history(limit: Annotated[int, Query(ge=1, le=100)] = 30, offset: Annotated[int, Query(ge=0)] = 0):
        return store.history(limit, offset)

    @api.get("/api/runs/{run_id}")
    def detail(run_id: UUID, severity: Literal["critical", "high", "medium", "low"] | None = None,
               rule: Annotated[str | None, Query(max_length=40)] = None,
               limit: Annotated[int, Query(ge=1, le=200)] = 50,
               offset: Annotated[int, Query(ge=0, le=MAX_FINDINGS)] = 0):
        run = require_run(run_id)
        filtered = [item for item in run["findings"]
                    if (severity is None or item["severity"] == severity) and (rule is None or item["rule_id"] == rule)]
        run["findings"] = [public_finding(item) for item in filtered[offset:offset + limit]]
        run["matched"] = len(filtered)
        return run

    @api.get("/api/compare")
    def comparison(before: UUID, after: UUID):
        if before == after:
            raise HTTPException(422, "Choose two different runs.")
        try:
            result = compare(require_run(before), require_run(after))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        store.event("validation.compared", str(after), {"before": str(before)})
        return result

    @api.get("/api/audit")
    def audit(limit: Annotated[int, Query(ge=1, le=100)] = 30, offset: Annotated[int, Query(ge=0)] = 0):
        return store.audit(limit, offset)

    @api.get("/api/runs/{run_id}/report/{format_name}")
    def report(run_id: UUID, format_name: Literal["csv", "json", "pdf"]):
        run = require_run(run_id)
        payload, media = export(run, format_name)
        store.event("report.generated", str(run_id), {"format": format_name})
        return Response(payload, media_type=media, headers={
            "Content-Disposition": f'attachment; filename="dataguard-{run_id}.{format_name}"'
        })

    return api


app = create_app()
