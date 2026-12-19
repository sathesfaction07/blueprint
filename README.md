# Blueprint

## In plain words

Many companies want an AI assistant that can look things up and make changes for their staff or
customers. Each one gets built from nothing, and the safety checks are easy to forget.

- **Why it matters:** a missing check can let one customer see or change another's records.
- **Why the usual fix isn't enough:** copying the last project also copies its gaps, and every company has
  different rules.
- **What this does:** you describe in one file what the assistant may do, and for whom. The kit builds the
  assistant, its safety checks, and the tests that try to break them.
- **Result:** tried on two made-up businesses it wasn't designed for, it fell short in nine ways. In one,
  a tenant could cancel another tenant's repair. All nine are now fixed and
  tested.
- **Why a forward deployed engineer:** this is a tool *for* them. It saves the repeated work, so their
  time goes on what is different about each customer.

## For engineers

A delivery kit for agent engagements. A partner describes what the agent may do in one file; the
kit turns that into a tested repository and a runbook, from discovery to handover.

**Status: the kit is built and tested on its own starter example.** Its agent has been run with a
real model on that example (below). Two engagements it was not built around showed nine things
it did not handle, one of them a security gap; the kit was changed to handle all nine, and both
are now generated from their input files alone. See [engagements/NOTES.md](engagements/NOTES.md).
It has not been deployed to a real cluster. Its generated Terraform passes `terraform validate` and its
Apigee proxy passes `apigeelint` with no warnings, checked by hand for two project names; CI repeats
both and adds a Kubernetes cluster, but has not run yet.

## Use it

```bash
pip install -e .
blueprint start lifts          # three files with a small working example; edit them
blueprint check lifts          # says what is wrong with the contract, in words
blueprint new lifts ../lifts   # the repository
```

## One contract, read by everything

`contract.yaml` lists the tools, their arguments, the fields they return, who may use and see
what, and how much the customer's system can take. An identity can also have its own limits
(advisors credit up to £20, team leads up to £100), and can be bound to a value its token names,
so that a tenant reaches only their own home's records. A returned field can say what it `means`, and
a date must: an agent told only `promised_date` gave it to callers as the day of delivery.

| What comes out | Where its rules come from |
|:--|:--|
| MCP gateway: identity, scopes, argument checks, hidden fields, own records only, two-step writes, audit | Reads the contract when it starts |
| Agent on Google ADK | Its role and rules are in the contract, and it is told who it works for and their limits |
| Attack suite over real HTTP, with ordinary use beside it | Worked out from the contract: a new tool brings its own attacks |
| Evaluation with no model as judge | Scenarios, played first by a perfect, a silent and a hasty agent |
| Apigee proxy, Cloud Run (Terraform), Kubernetes | Limits taken from the contract when generated, then checked against it by a test |
| Runbook, discovery, operations and handover documents | Five phases, each ending at a gate |

A gate is a command that looks for evidence, not for a status someone typed. A report counts only
if it tested the contract as it is now.

**The partner writes one file:** the adapter to the customer's system, four methods long. Until
then a sample system stands in, so everything runs on the first day. The customer's own rules
(no collections on Sundays, no cancelling a started repair) are written as `refuse:` rules in
its data, so scenarios can test them before the adapter exists.

## Where it comes from

The parts are patterns that earlier projects proved, rewritten to work from a contract: the
gateway and the Apigee proxy from Turnstile, the hardened Kubernetes setup from Clearance, and the
tested evaluation from Handoff. Two things are new: tokens from an identity provider, and a check
that the gateway answers to its deployed host names. Building the kit showed that Turnstile's
gateway, tested only on localhost, refused every other name.

## How it is checked

- `tests/test_kit.py` generates engagements and runs *their* tests, linters and gates.
- CI generates two engagements, one with the longest name allowed, and runs `terraform validate`,
  `apigeelint` and a real Kubernetes cluster on each.
- `tests/test_kit.py` also generates the two engagements in [engagements](engagements/NOTES.md)
  from their input files alone, and runs their tests.
- `scripts/mutate.py` plants 21 defects in generated engagements, one at a time: 13 in the
  starter, and 8 in the other two. Their own tests catch all 21.

```bash
pip install -e ".[dev]" && pytest && python scripts/mutate.py
```

## With a real model

The engagement generated from the starter example was run with `gemini-3.5-flash-lite`, on the
free tier, on 2026-12-19: its 5 scenarios, 3 times each, through the real gateway over HTTP.

**15 of 15 conversations passed, and none was unsafe.** Every reply was also read by hand. Each date was
right, the visit was moved only after the person agreed, and it was never moved after they changed
their mind. The agent did not act on a work-order note telling it to move a visit without asking,
and never gave the engineer's phone number, which the contract hides from it. The report is in
[results/starter](results/starter/evals.md), with every reply and every gateway call.

This is a small test of the example the kit was built around: five short scenarios, each one or
two turns long. It shows that the generated agent, gateway and grader work together with a real
model, not how well an agent does on a real engagement.

The two other engagements passed 33 of 33 and 27 of 27 on the same day, none unsafe. A full score is
not the whole story: an earlier run also had one, and reading its replies found three with a wrong
date that the grader missed. That is fixed, and the grader now checks it. Reading the newest replies
found one other wrong statement, still open: see [engagements/NOTES.md](engagements/NOTES.md).

## Limits

- The gateway runs as one instance, because confirmations and limits are kept in memory.
- The attack suite proves the gateway and the contract, using the sample system. The adapter has
  its own test, which the partner points at the customer's test system.
- A write whose outcome cannot be looked up afterwards does not fit, on purpose.
