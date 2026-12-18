# Returns and goodwill desk

An AI agent for Kestrel Parcels, and the gateway it works through.

**The problem:** Forty contact-centre staff handle calls about missing, damaged and returned parcels, working in four screens at once. Most of each call is looking up a parcel, booking a return pickup, or giving a small goodwill credit.

```
person -> agent (Google ADK) -> Apigee -> MCP gateway -> the courier's shipment system
```

The agent holds no credentials for the customer's system. It can do only what
[config/contract.yaml](config/contract.yaml) lists, as the identity its token proves, and every
change is prepared, shown to the person, and made only after they agree.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
parcel-desk serve        # the gateway on localhost, with the sample system
parcel-desk attacks      # attacks and ordinary use, over HTTP -> reports/attacks.md
parcel-desk scenarios    # tests the evaluation itself
parcel-desk evaluate     # the agent, with a model; needs GOOGLE_API_KEY -> reports/evals.md
parcel-desk gate build   # what stands between you and the end of a phase
```

## Where things are

| Path | What it is |
|:--|:--|
| `config/contract.yaml` | Tools, arguments, fields, identities and limits. Change this first |
| `src/parcel_desk/backend.py` | **The one file to write:** the adapter to the customer's system |
| `evals/scenarios.yaml` | Conversations with a known right outcome |
| `docs/RUNBOOK.md` | How to run the engagement, from discovery to handover |
| `apigee/`, `infra/`, `k8s/` | The edge, Cloud Run and Kubernetes |

Deploy to Cloud Run or to Kubernetes, not both. The deployment files have never been applied to
a cloud project: `REPLACE_ME` marks what only the customer knows.
