---
name: LangGraph
provider: LangChain
provider_url: 'https://www.langchain.com/langgraph'
integration_type: tool
additional_types: []
status: community
date_submitted: '2026-12-06'
tags:
  - agent-framework
  - workflow-engine
  - python
  - llm-client
---

# LangGraph

This recipe connects Python LangGraph workflows and agents to Aperture.

## Summary

Route LangGraph LLM calls through Aperture so agent nodes authenticate with Tailscale identity, inherit centralized model grants, and appear in Aperture Logs without storing provider API keys in local `.env` files or worker containers.

## Prerequisites

Before you configure LangGraph, confirm that you have the following:

- You have a running Aperture instance that the machine running LangGraph can reach over your tailnet.
- You have at least one provider and model configured in Aperture (for example, OpenAI or Anthropic).
- You have Python 3.10 or later installed with `langgraph` and either `langchain-openai` or `langchain-anthropic`.
- You have permission to edit your Aperture configuration and reload Aperture.

## Setup and configuration

Follow these steps to route LangGraph traffic through Aperture:

1. Add a grant in Aperture that gives your user or tagged workload access to the target model pattern, as shown in [Grant access to the tool's models](#grant-access-to-the-tools-models).
1. Install the LangGraph and provider client packages in your Python virtual environment:

   ```bash
   pip install langgraph langchain-openai
   ```

   If your graph targets Anthropic Messages models directly through `ChatAnthropic`, install `langchain-anthropic` instead:

   ```bash
   pip install langgraph langchain-anthropic
   ```

1. Configure your chat model client to point at your Aperture instance using a placeholder API key, as shown in [Tool configuration](#tool-configuration).
1. Run the verification script in [Verify the integration](#verify-the-integration) and confirm the requests appear in Aperture Logs.

## Tool configuration

LangGraph delegates model calls to LangChain chat model clients. Point the client base URL to Aperture and pass a non secret placeholder string for the API key so client validation succeeds while Aperture injects the real upstream credential on the server side.

### OpenAI compatible models (`ChatOpenAI`)

Export `OPENAI_BASE_URL` with Aperture's `/v1` path and a placeholder `OPENAI_API_KEY`, or pass `base_url` and `api_key` directly to `ChatOpenAI`:

```bash
export OPENAI_BASE_URL="http://<aperture-hostname>/v1"
export OPENAI_API_KEY="aperture-placeholder"
```

```python
import os
from typing import TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph


class GraphState(TypedDict):
    prompt: str
    answer: str


llm = ChatOpenAI(
    model="openai/gpt-4o-mini",
    base_url=os.environ["OPENAI_BASE_URL"],
    api_key=os.environ.get("OPENAI_API_KEY", "aperture-placeholder"),
)


def call_model(state: GraphState) -> dict[str, str]:
    response = llm.invoke(state["prompt"])
    return {"answer": str(response.content)}


builder = StateGraph(GraphState)
builder.add_node("call_model", call_model)
builder.add_edge(START, "call_model")
builder.add_edge("call_model", END)
graph = builder.compile()
```

Use `http://` for `<aperture-hostname>` unless your Aperture deployment terminates HTTPS. Always include the `/v1` suffix in `OPENAI_BASE_URL` and `base_url` for `ChatOpenAI`, and address the model using Aperture's `provider/model` identifier (such as `openai/gpt-4o-mini`).

### Anthropic Messages models (`ChatAnthropic`)

If your graph uses `ChatAnthropic`, point `ANTHROPIC_BASE_URL` (or `base_url`) to the Aperture host root without `/v1`, because the Anthropic SDK appends `/v1/messages`:

```bash
export ANTHROPIC_BASE_URL="http://<aperture-hostname>"
export ANTHROPIC_API_KEY="aperture-placeholder"
```

```python
import os
from langchain_anthropic import ChatAnthropic

llm = ChatAnthropic(
    model="anthropic/claude-sonnet-4-5",
    base_url=os.environ["ANTHROPIC_BASE_URL"],
    api_key=os.environ.get("ANTHROPIC_API_KEY", "aperture-placeholder"),
)
```

For a complete runnable two node LangGraph workflow that reads `APERTURE_URL`, `APERTURE_MODEL`, and `APERTURE_PROVIDER_SDK` from the environment with an explicit `recursion_limit`, see [`example_graph.py`](example_graph.py).

## Grant access to the tool's models

The following grant belongs in the Aperture config file. It assigns the `user` role and grants access to configured `openai` models for members of `group:developers`. Replace `"openai/**"` with `"anthropic/**"` (or your configured provider prefix) if your graph calls another provider.

```json
{
  "grants": [
    {
      "src": ["group:developers"],
      "app": {
        "tailscale.com/cap/aperture": [
          {
            "role": "user",
            "models": "openai/**"
          }
        ]
      }
    }
  ]
}
```

Restart or reload Aperture after updating the configuration.

> [!WARNING]
> If you place grants in your [tailnet policy file](https://tailscale.com/kb/1337/acl-syntax#grants) rather than the Aperture config file, they require an explicit `dst` key (for example, `"dst": ["tag:aperture"]`). Omitting `dst` causes the grant to silently apply to nothing. Config-file grants do not use `dst`; omit it there. Refer to the [Aperture configuration reference](https://tailscale.com/docs/aperture/configuration) for grant syntax details.

## Verify the integration

These checks send new requests through LangGraph to your configured Aperture instance. They describe how to test your deployment and do not claim a live test against your Aperture instance.

1. Set your Aperture endpoint and configured model, then run [`example_graph.py`](example_graph.py) from a device on your tailnet:

   ```bash
   APERTURE_URL="http://<aperture-hostname>" \
   APERTURE_MODEL="openai/gpt-4o-mini" \
   python3 integrations/tools/langgraph/example_graph.py
   ```

   **Pass:** The script exits with status `0` and prints `APERTURE_OK` along with a confirmed verification status from the second graph node. **Fail:** Python raises a connection, authentication, or model access error, or the output does not contain `APERTURE_OK`.

1. Open the Aperture dashboard and navigate to **Logs**.

   **Pass:** Aperture Logs records the completed chat requests from the script under the expected Tailscale user or tagged node identity, provider, and model. **Fail:** No matching request appears, or the log entry shows an access denial or upstream provider failure.

## Troubleshooting

Use this table to diagnose common LangGraph and Aperture setup issues:

| Symptom | Likely cause | Resolution |
| --- | --- | --- |
| `ChatOpenAI` returns HTTP 404 | `OPENAI_BASE_URL` or `base_url` is missing the `/v1` suffix | Set `OPENAI_BASE_URL="http://<aperture-hostname>/v1"` so requests hit `/v1/chat/completions`. |
| `ChatAnthropic` returns HTTP 404 | `ANTHROPIC_BASE_URL` includes a trailing `/v1` that duplicates the SDK path | Set `ANTHROPIC_BASE_URL="http://<aperture-hostname>"` without `/v1`. |
| `ChatOpenAI` raises a missing API key error at startup | The OpenAI Python SDK requires a non empty key string even when Aperture handles auth | Pass a placeholder string such as `OPENAI_API_KEY="aperture-placeholder"`. Do not use a real provider key. |
| Aperture returns HTTP 403 or denies the model | The model name omits the `provider/` prefix or does not match the grant's `models` pattern | Use Aperture's `provider/model` format and verify the caller matches a grant containing both `role: user` and the target `models` glob. |
| Requests time out or bypass the tailnet | Local `HTTP_PROXY` or `HTTPS_PROXY` variables intercept tailnet traffic, or MagicDNS cannot resolve the host | Confirm `tailscale status` shows the node connected, test `curl` against `http://<aperture-hostname>`, and add your tailnet domain to `NO_PROXY`. |

## Security considerations

- **Placeholder credentials only:** `aperture-placeholder` is intentionally non secret and exists solely to satisfy client SDK validation. Keep real upstream provider API keys strictly inside Aperture's server side configuration and never commit real credentials to `.env` files or source control.
- **Identity scoped grants:** For automated LangGraph workers running on servers or containers, assign a dedicated Tailscale tag (for example, `tag:langgraph-worker`) and scope Aperture grants to only the models that workflow requires.
- **Agent loop cost controls:** Multi step and cyclic LangGraph workflows can send many LLM requests per user prompt. Set `recursion_limit` in LangGraph's `config` dictionary and configure Aperture quotas on the workload's grant to cap unexpected usage. Remember that Aperture cost tracking is an estimate.

## Maintenance and support

- **Maintainer**: Harshit Kumar Uppala (`@harshituppala`)
- **Contact**: File an issue in the [Aperture recipes issue tracker](https://github.com/tailscale/aperture-recipes/issues) or tag `@harshituppala`.
- **Issue reporting**: Include your Python, `langgraph`, and `langchain-openai` (or `langchain-anthropic`) versions along with the failing client configuration, removing any sensitive request content.

## Reference

- [Tailscale Aperture documentation](https://tailscale.com/docs/aperture)
- [Aperture configuration reference](https://tailscale.com/docs/aperture/configuration)
- [LangGraph documentation](https://langchain-ai.github.io/langgraph/)
- [LangChain OpenAI integration guide](https://python.langchain.com/docs/integrations/chat/openai/)
- [LangChain Anthropic integration guide](https://python.langchain.com/docs/integrations/chat/anthropic/)
