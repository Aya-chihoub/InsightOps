"""Quota controls for the single-process, free public deployment."""

import os
from collections import deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException

from .planning import Compatible, Unsupported, guard

GROQ_URL = "https://api.groq.com/openai/v1"
MODEL = "openai/gpt-oss-20b"


def configured():
    return (
        os.getenv("PROVIDER") == "compatible"
        and os.getenv("LLM_BASE_URL") == GROQ_URL
        and os.getenv("LLM_MODEL") == MODEL
        and bool(os.getenv("LLM_API_KEY", "").strip())
    )


class Budget:
    """Each admission reserves both graph attempts, including failed requests."""

    def __init__(self):
        self.lock = Lock()
        self.admissions = deque()

    def admit(self, client):
        with self.lock:
            now = monotonic()
            while self.admissions and now - self.admissions[0][0] >= 86400:
                self.admissions.popleft()
            for seconds, cap, per_client in [
                (60, 2, False),
                (600, 5, True),
                (86400, 40, False),
            ]:
                recent = [
                    t
                    for t, peer in self.admissions
                    if now - t < seconds and (not per_client or client == peer)
                ]
                if len(recent) >= cap:
                    retry = int(seconds - (now - recent[0])) + 1
                    raise HTTPException(
                        429,
                        "Shared demo quota reached. Please try again later.",
                        headers={"Retry-After": str(retry)},
                    )
            self.admissions.append((now, client))


budget = Budget()


def public_planner(question, client):
    if not configured():
        raise HTTPException(503, "The AI agent is not configured.")
    try:
        guard(question)
    except Unsupported as exc:
        raise HTTPException(422, str(exc)) from exc
    budget.admit(client)
    return Compatible()
