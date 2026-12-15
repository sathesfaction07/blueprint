# [[title]]

An AI agent for [[customer_plain]], and the gateway it works through.

**The problem:** [[problem]]

```
person -> agent (Google ADK) -> Apigee -> MCP gateway -> [[system_name]]
```

The agent holds no credentials for the customer's system. It can do only what
[config/contract.yaml](config/contract.yaml) lists, as the identity its token proves, and every
change is prepared, shown to the person, and made only after they agree.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
[[project]] serve        # the gateway on localhost, with the sample system
[[project]] attacks      # attacks and ordinary use, over HTTP -> reports/attacks.md
[[project]] scenarios    # tests the evaluation itself
[[project]] evaluate     # the agent, with a model; needs GOOGLE_API_KEY -> reports/evals.md
[[project]] gate build   # what stands between you and the end of a phase
```

## Where things are

| Path | What it is |
|:--|:--|
| `config/contract.yaml` | Tools, arguments, fields, identities and limits. Change this first |
| `src/[[pkg]]/backend.py` | **The one file to write:** the adapter to the customer's system |
| `evals/scenarios.yaml` | Conversations with a known right outcome |
| `docs/RUNBOOK.md` | How to run the engagement, from discovery to handover |
| `apigee/`, `infra/`, `k8s/` | The edge, Cloud Run and Kubernetes |

Deploy to Cloud Run or to Kubernetes, not both. The deployment files have never been applied to
a cloud project: `REPLACE_ME` marks what only the customer knows.
