import os

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import public
from .agent import run
from .tools import ROOT, inspect_data

app = FastAPI(title="InsightOps", version="1.0")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300, pattern=r"\S")


@app.middleware("http")
async def protect_demo(request: Request, call_next):
    if os.getenv("PUBLIC_AGENT") != "1":
        return await call_next(request)
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if not length.isdecimal() or len(length) > 5 or int(length) > 4096:
            return Response(status_code=413)
        if (
            request.headers.get("content-type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            return Response(status_code=415)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "insightops/index.html")


@app.get("/live")
def live():
    """Container health, independent of inference credentials."""
    return {"days": inspect_data()["days"]}


@app.get("/health")
def health(response: Response):
    if os.getenv("PUBLIC_AGENT") == "1":
        if not public.configured():
            response.status_code = 503
            return {"mode": "unavailable"}
        return dict(mode="LangGraph · Groq", model=public.MODEL, **inspect_data())
    return dict(mode=os.getenv("PROVIDER", "offline"), **inspect_data())


@app.post("/analyze")
def analyze(payload: Question, request: Request):
    if os.getenv("PUBLIC_AGENT") == "1":
        client = request.client.host if request.client else "unknown"
        planner = public.public_planner(payload.question, client)
        result = run(payload.question, planner)
        result["model"] = public.MODEL
        if result.get("error") and result["usage"].get("missing"):
            result["error"] = (
                "The AI provider is temporarily unavailable. Please try again later."
            )
        return result
    return run(payload.question)
