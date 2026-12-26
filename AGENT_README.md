# Calling GuardianOS as an agent

Use the [local setup](README.md#run-the-operator-console) and a synthetic agent. Keep credentials on the trusted caller side. Never place an API key in a prompt, a URL, a browser bundle or a source file.

1. Run `uv run --no-sync python -m app.cli seed-demo` to get the existing demo agent UUID or create it.
2. As an administrator, choose **Developer Keys**, select that active agent and create a scoped key. Keep the one-time value private. Revoke it after testing.
3. Save this example as a temporary local script outside the checkout and run it with the project's Python environment. Supply the UUID and key at the prompts. It requests only a mock read.

```python
from getpass import getpass
from uuid import UUID

import httpx

agent = str(UUID(input("Demo agent UUID: ")))
key = getpass("Scoped demo key: ")
with httpx.Client(base_url="http://127.0.0.1:8765", trust_env=False, timeout=10,
                  headers={"Authorization": "Bearer " + key}) as client:
    inspection = client.post("/v1/inspect", json={
        "agent_id": agent,
        "context_type": "user_message",
        "prompt": "Read the synthetic project note.",
        "action": {"tool": "mock_notes", "operation": "read", "target": "demo-note"},
    })
    inspection.raise_for_status()
    receipt = inspection.json()
    print(receipt["decision"], receipt["risk_score"], receipt["reasons"])
    if receipt["decision"] in ("ALLOW", "FLAG") and receipt["executable"] is True:
        request_id = UUID(receipt["request_id"])
        response = client.post(f"/v1/execute/{request_id}")
        response.raise_for_status()
        print(response.json()["result"]["found"])
```

A missing note returns `found=false`. Create it first through the simulator to get `true`. The key can inspect and execute its own requests for this agent only. A replacement key, a different agent or the administrator who issued the key cannot consume that key's receipt.

## Request contract

`POST /v1/inspect` accepts a registered `agent_id` UUID, one of `prompt` or `raw_text` (up to 16,000 characters), optional `context_type` and optional `action`. Supply nonblank text or an action. Context labels are `user_message`, `retrieved_document` and `tool_output`. Each is untrusted. Unknown fields are rejected.

An action consists of `tool`, `operation`, `target` (default `demo-note`, 1-80 ASCII letters, digits, underscores or hyphens) and optional `content` (up to 2,000 characters). Only `mock_notes` with `read`, `create` or `delete` is registered. Send content only when creating a note. Notes are scoped by agent and target.

| Response | Caller behavior |
| --- | --- |
| ALLOW or FLAG with `executable=true` | Make a separate, bodyless `POST /v1/execute/{request_id}` using the original credential. |
| HUMAN_APPROVAL with an `approval_id` | Wait for an administrator to review the stored payload in the console. The same caller can then execute once before expiry. |
| BLOCK or no executable action and no approval ID | Stop. Prompt-only responses never authorize execution. |
| Invalid response, timeout, unavailable service or any non-success HTTP status | Stop. Never run a fallback tool locally. Reconcile uncertain results through the administrator's audit view. |

The administrator can list `GET /v1/approvals/` and post `{}` to `/v1/approvals/{approval_id}/approve` or `/reject` under that same request path. The authenticated administrator determines reviewer identity. There is no client-supplied score, decision or replacement action in execution.

Typical execution errors include 401 for expired or invalid credentials, 403 for missing approval or an inactive agent, 404 for absent or differently owned requests, 409 for expired or consumed requests and 422 for a supplied body. After a successful execution, a repeated request cannot run again. With real external tools, transaction and delivery guarantees would need a separate design.

For a credential-free demonstration, run `uv run --no-sync python -m scripts.demo`. The [HTTP check](scripts/verify_local.py) starts a private local instance with fresh credentials and removes the disposable database on exit.
