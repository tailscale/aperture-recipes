"""Minimal LangGraph workflow routed through Tailscale Aperture.

Usage:
    APERTURE_URL="http://<aperture-hostname>" \
    APERTURE_MODEL="openai/gpt-4o-mini" \
    python3 example_graph.py

Optional environment variables:
    APERTURE_PROVIDER_SDK: "openai" (default) or "anthropic"
    APERTURE_RECURSION_LIMIT: integer graph step cap (default: 10)
"""

from __future__ import annotations

import os
import sys
from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class SmokeTestState(TypedDict):
    prompt: str
    draft_response: str
    verified: bool


def build_chat_model():
    """Create a LangChain chat model pointed at a Tailscale Aperture gateway."""
    aperture_url = os.environ.get("APERTURE_URL", "").strip().rstrip("/")
    if not aperture_url:
        raise ValueError(
            "Set APERTURE_URL to your Aperture gateway URL, "
            "for example http://aperture.example.ts.net"
        )

    model_name = os.environ.get("APERTURE_MODEL", "openai/gpt-4o-mini").strip()
    provider_sdk = os.environ.get("APERTURE_PROVIDER_SDK", "openai").strip().lower()

    if provider_sdk == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model_name,
            base_url=f"{aperture_url}/v1",
            api_key="aperture-placeholder",
            temperature=0,
        )

    if provider_sdk == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=model_name,
            base_url=aperture_url,
            api_key="aperture-placeholder",
            temperature=0,
        )

    raise ValueError(
        f"Unsupported APERTURE_PROVIDER_SDK={provider_sdk!r}. "
        "Use 'openai' or 'anthropic'."
    )


def build_graph(llm):
    """Build a two node StateGraph that queries Aperture and validates the token."""

    def generate_node(state: SmokeTestState) -> dict[str, str]:
        response = llm.invoke(state["prompt"])
        return {"draft_response": str(response.content).strip()}

    def verify_node(state: SmokeTestState) -> dict[str, bool]:
        return {"verified": "APERTURE_OK" in state["draft_response"]}

    builder = StateGraph(SmokeTestState)
    builder.add_node("generate", generate_node)
    builder.add_node("verify", verify_node)
    builder.add_edge(START, "generate")
    builder.add_edge("generate", "verify")
    builder.add_edge("verify", END)
    return builder.compile()


def main() -> int:
    llm = build_chat_model()
    graph = build_graph(llm)
    recursion_limit = int(os.environ.get("APERTURE_RECURSION_LIMIT", "10"))

    result = graph.invoke(
        {
            "prompt": "Reply with the exact token APERTURE_OK and nothing else.",
            "draft_response": "",
            "verified": False,
        },
        config={"recursion_limit": recursion_limit},
    )

    print(f"Model response: {result['draft_response']}")
    print(f"Verified: {result['verified']}")
    return 0 if result["verified"] else 1


if __name__ == "__main__":
    sys.exit(main())
