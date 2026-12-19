"""The parts of this repository agree with the contract and with each other."""

import json
import xml.etree.ElementTree as ET

import yaml

from repairs_line import attacks, evals


def test_attacks_are_stopped_and_ordinary_use_works(agreed, root):
    results = attacks.run(agreed, root / "config")
    assert {r["kind"] for r in results} == {"attack", "ordinary"}
    assert not [r for r in results if not r["ok"]]


def test_the_scenarios_can_be_trusted(agreed, root):
    scenarios = evals.load(root / "evals" / "scenarios.yaml", agreed)
    assert evals.validate(agreed, root / "config", scenarios) == []


def test_the_edge_lets_every_allowed_request_through(agreed, root):
    policies = root / "apigee" / "apiproxy" / "policies"
    threat = ET.parse(policies / "JTP-JSONThreatProtection.xml").getroot()
    assert int(threat.findtext("StringValueLength")) >= agreed.longest_string
    spike = ET.parse(policies / "SA-SpikeArrest.xml").getroot().findtext("Rate")
    quickest = max(i.requests_per_minute for i in agreed.identities.values())
    assert int(spike.removesuffix("ps")) * 60 >= quickest
    quota = ET.parse(policies / "Q-DailyQuota.xml").getroot().find("Allow")
    assert int(quota.get("count")) >= quickest


def test_the_edge_lets_through_no_more_than_the_system_takes(agreed, root):
    policies = root / "apigee" / "apiproxy" / "policies"
    spike = ET.parse(policies / "SA-SpikeArrest.xml").getroot().findtext("Rate")
    quota = ET.parse(policies / "Q-DailyQuota.xml").getroot().find("Allow")
    if agreed.system.requests_per_second:
        assert int(spike.removesuffix("ps")) <= agreed.system.requests_per_second
    if agreed.system.requests_per_day:
        assert int(quota.get("count")) <= agreed.system.requests_per_day


def test_every_edge_step_is_a_policy_that_exists(root):
    proxy = root / "apigee" / "apiproxy"
    policies = {p.stem for p in (proxy / "policies").glob("*.xml")}
    endpoint = ET.parse(proxy / "proxies" / "default.xml").getroot()
    steps = [n.text for n in endpoint.find("PreFlow").iter("Name")]
    assert set(steps) <= policies
    assert steps.index("VA-VerifyAPIKey") < steps.index("SA-SpikeArrest")
    assert "AM-StripAPIKey" in steps


def test_one_instance_everywhere(root):
    """Confirmations, rate limits and the concurrency cap live in one process's memory."""
    terraform = (root / "infra" / "main.tf").read_text("utf-8")
    assert "max_instance_count = 1" in terraform and "min_instance_count = 1" in terraform
    deployment = yaml.safe_load((root / "k8s/base/deployment.yaml").read_text("utf-8"))
    assert deployment["spec"]["replicas"] == 1
    assert deployment["spec"]["strategy"]["type"] == "Recreate"


def test_the_edge_and_the_service_use_the_same_names(root):
    target = ET.parse(root / "apigee/apiproxy/targets/default.xml").getroot()
    name = target.find(".//LoadBalancer/Server").get("name")
    for env in ("test", "prod"):
        path = root / "apigee" / "environments" / env / "targetservers.json"
        (server,) = json.loads(path.read_text("utf-8"))
        assert server["name"] == name and server["sSLInfo"]["enforce"] is True
