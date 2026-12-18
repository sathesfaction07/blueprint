#!/usr/bin/env bash
# Calls the gateway from two pods. The first is labelled as an agent and must list the tools;
# the second is not, and must not be able to connect.
set -euo pipefail
token="$1"
ns=repairs-line
code='
import json, sys, urllib.request
body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode()
request = urllib.request.Request("http://repairs-line:8080/mcp", body, {
    "Authorization": "Bearer " + sys.argv[1], "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream"})
print(urllib.request.urlopen(request, timeout=8).read().decode()[:3000])'

run() { # name, labels
  local spec
  spec=$(python3 - "$code" "$token" <<'PY'
import json, sys
print(json.dumps({"spec": {"automountServiceAccountToken": False, "containers": [{
    "name": "probe", "image": "repairs-line:dev", "imagePullPolicy": "Never",
    "command": ["python", "-c", sys.argv[1], sys.argv[2]],
    "securityContext": {"allowPrivilegeEscalation": False, "runAsNonRoot": True,
                        "runAsUser": 10001, "capabilities": {"drop": ["ALL"]},
                        "seccompProfile": {"type": "RuntimeDefault"}}}]}}))
PY
)
  kubectl -n "$ns" run "$1" --image="repairs-line:dev" --restart=Never --labels="$2" --overrides="$spec"
  for _ in $(seq 60); do
    phase=$(kubectl -n "$ns" get pod "$1" -o jsonpath='{.status.phase}')
    case "$phase" in Succeeded | Failed) break ;; esac
    sleep 1
  done
  kubectl -n "$ns" logs "$1" | tail -5
}

run agent "repairs-line-agent=true"
test "$phase" = Succeeded
kubectl -n "$ns" logs agent | grep -q '"tools"'
run stranger "role=other"
test "$phase" = Failed
echo "the agent was served and the stranger was not"
