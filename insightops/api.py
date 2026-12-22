import os

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .agent import run
from .tools import ROOT, inspect_data

app = FastAPI(title="InsightOps", version="1.0")


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300, pattern=r"\S")


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "insightops/index.html")


@app.get("/health")
def health():
    return dict(mode=os.getenv("PROVIDER", "offline"), **inspect_data())


@app.post("/analyze")
def analyze(payload: Question):
    return run(payload.question)
