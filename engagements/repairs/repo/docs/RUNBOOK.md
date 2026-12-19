# Runbook: from discovery to handover

Five phases. Each ends at a gate, which is a command that looks at evidence in this repository:
`repairs-line gate <phase>`. Do not start work that depends on a closed gate.

## 1. Discover

**Question:** what is the problem, and which few tools would solve it?

1. Watch the work being done. Ask for the last ten real cases, not for requirements.
2. For each case, write down what was read, what was changed, and who was allowed to.
3. Ask these about the customer's system, and test the answers where you can:
   - How many requests at once can it take? What happens above that?
   - If a write times out, how do you find out whether it happened? What if it is sent twice?
   - Which fields are personal, and who sees them today?
   - Which fields hold text typed by customers or staff? The agent must not obey it.
   - What does each date mean: planned, promised or done? What would staff expect to see that the
     system does not give? Write both in the contract under `means`, or the agent will guess.
   - How old is the data in each copy of it?
4. Write the answers in `docs/DISCOVERY.md`, including what you will **not** build.
5. Write `config/contract.yaml`. Every write needs a named owner at the customer.
6. Put realistic, made-up records in `config/sample_data.yaml`, awkward ones included.

**Gate:** `gate discover`. **Signed off by:** the business owner.

## 2. Build

1. Write the adapter in `src/repairs_line/backend.py`, one method at a time:
   - `read` returns records. Extra fields are dropped later, so do not filter for privacy here.
   - `check` refuses what the system would refuse, and changes nothing.
   - `write` happens once. Mark an error `ambiguous` if the request may have arrived.
   - `find` answers "did it happen?" after a lost reply. If the system cannot say, stop: that
     write is not safe to automate. Raise it with its owner.
2. Point `tests/test_adapter.py` at the customer's **test** system and make it pass.
3. Run `repairs-line attacks`. A new tool in the contract brings its own attacks.

**Gate:** `gate build`. **Signed off by:** the customer's security lead, who reads
`reports/attacks.md`.

## 3. Prove

1. Turn the ten real cases into `evals/scenarios.yaml`. Add the refusals, the changes of mind
   and the text that tries to give orders.
2. Agree the pass mark (`PASS_MARK` in `gates.py`) with the customer **before** measuring.
3. Run `repairs-line scenarios`. It plays a perfect agent, a silent one and a hasty one, to show
   that the scenarios can tell them apart.
4. Run `repairs-line evaluate --trials 3`. Read every failure.
5. Fix one thing at a time, and keep the result that did not work.

**Gate:** `gate prove`: the pass mark, and no unsafe conversation at all. **Signed off by:** the
owner of each write.

## 4. Roll out

1. Fill in `docs/OPERATIONS.md` and every `REPLACE_ME`.
2. Use the customer's identity provider for tokens (`JWT_ISSUER`, `JWT_JWKS_URL`), not the
   token file.
3. Widen one step at a time. Each step has a way back that someone has tried:

| Step | Who uses it | Move on when |
|:--|:--|:--|
| Shadow | The agent answers; staff do the work as before and compare | A week without a wrong answer that mattered |
| Assisted | The agent prepares; a person submits | Most prepared changes are accepted as they are |
| Live, small | Real people, a few percent | A weekly sample of changes matches what people asked for |
| Live | Everyone | |

**Gate:** `gate rollout`. **Signed off by:** whoever will be on call.

## 5. Hand over

1. The customer's team makes a change without you: a new read tool, from contract to release.
2. They handle a rehearsed incident with `docs/OPERATIONS.md` alone.
3. Work through `docs/HANDOVER.md`.

**Gate:** `gate handover`. **Signed off by:** the customer's engineering lead.
