# Operations: [[title]]

- **On call:** TODO
- **Owner of the customer's system, to call when it is down:** TODO
- **Where the logs are:** TODO. Each call is one JSON line: identity, tool, outcome, time. No
  argument values, because they can be personal.

## Turn it off

TODO: the exact command, and when it was last tried. Turning it off leaves the customer's system
as it is.

## What the codes mean

| `outcome` | Meaning | What to do |
|:--|:--|:--|
| `unavailable` | The customer's system failed or timed out. After 5 in a row it is left alone for 30 s | Check the system first, then the adapter |
| `busy` | It refused because of load | Look for something else using it. The gateway sends at most [[max_concurrency]] at once |
| `unconfirmed` | A write may or may not have happened | Look it up by its confirmation id. **Never repeat it by hand before looking** |
| `denied` | An identity used a tool outside its scopes | One: a confused model. Many: a leaked token. Replace it |
| `rate_limited` | More calls than the contract allows | A loop in an agent, or a limit set too low |
| HTTP 421 | The host name is not in `ALLOWED_HOSTS` | Add it. Usually a new load balancer or proxy name |

## Known limits

- **One instance.** Confirmations and limits are in memory. A restart forgets them: people are
  asked to confirm again, and any write that was `unconfirmed` has to be looked up by hand.
- **Agents can see the names of tools they may not use.** Calls to them are refused.

## Routine

- Read ten conversations a week, chosen at random.
- Run `[[project]] evaluate` before any change of model, prompt or contract.
- Replace tokens on this schedule: TODO
