"""Opt-in public smoke test. Uses one question from the hosted quota."""

import httpx

URL = "https://insightops-aya.onrender.com"


def main():
    with httpx.Client(base_url=URL, timeout=100) as client:
        health = client.get("/health")
        if health.status_code == 503:
            raise SystemExit("Waiting for server configuration. No model call made.")
        health.raise_for_status()
        info = health.json()
        if info.get("model") != "openai/gpt-oss-20b" or info.get("days") != 731:
            raise SystemExit("Unexpected model or dataset.")
        response = client.post(
            "/analyze", json={"question": "Which month had the most rides?"}
        )
        response.raise_for_status()
        data = response.json()
        if data.get("error"):
            raise SystemExit(data["error"])
        if (
            data["model"] != info["model"]
            or data["usage"]["prompt_tokens"] <= 0
            or data["usage"]["completion_tokens"] <= 0
            or data["rows"] != [{"label": "2012-09", "value": 218573, "days": 30}]
            or "Verify against Pandas" not in data["trace"]
            or not data["references"]
        ):
            raise SystemExit("Inference or evidence check failed.")
        print(data["model"], data["report"]["headline"], data["usage"])
        print(" -> ".join(data["trace"]))


if __name__ == "__main__":
    main()
