#!/usr/bin/env bash
# Calls the gateway from two pods. The first is labelled as an agent and must list the tools;
# the second is not, and must not be able to connect. A new Service can refuse connections for a few
# seconds, so the agent keeps trying; the stranger tries three times, once the agent has got through.
set -euo pipefail
token="$1"
ns=repairs-line
code='
import json, sys, time, urllib.error, urllib.request
body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode()
request = urllib.request.Request("http://repairs-line:8080/mcp", body, {
    "Authorization": "Bearer " + sys.argv[1], "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream"})
for left in reversed(range(int(sys.argv[2]))):
    try:
        print(urllib.request.urlopen(request, timeout=8).read().decode()[:3000])
        break
    except urllib.error.HTTPError:
        raise  # it connected, so trying again would hide a real answer
    except OSError:
        if not left:
            raise
        time.sleep(2)'

run() { # name, labels, tries
  local spec
  spec=$(python3 - "$code" "$token" "$3" <<'PY'
import json, sys
print(json.dumps({"spec": {"automountServiceAccountToken": False, "containers": [{
    "name": "probe", "image": "repairs-line:dev", "imagePullPolicy": "Never",
    "command": ["python", "-c", sys.argv[1], sys.argv[2], sys.argv[3]],
    "securityContext": {"allowPrivilegeEscalation": False, "runAsNonRoot": True,
                        "runAsUser": 10001, "capabilities": {"drop": ["ALL"]},
                        "seccompProfile": {"type": "RuntimeDefault"}}}]}}))
PY
)
  kubectl -n "$ns" run "$1" --image="repairs-line:dev" --restart=Never --labels="$2" --overrides="$spec"
  for _ in $(seq 120); do
    phase=$(kubectl -n "$ns" get pod "$1" -o jsonpath='{.status.phase}')
    case "$phase" in Succeeded | Failed) break ;; esac
    sleep 1
  done
  kubectl -n "$ns" logs "$1" | tail -5
}

run agent "repairs-line-agent=true" 10
test "$phase" = Succeeded
kubectl -n "$ns" logs agent | grep -q '"tools"'
run stranger "role=other" 3
test "$phase" = Failed
kubectl -n "$ns" logs stranger | grep -qE 'timed out|refused' # and not, say, a name that is not found
echo "the agent was served and the stranger was not"
