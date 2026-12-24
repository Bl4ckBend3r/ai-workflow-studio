import json
import unittest
from unittest.mock import patch

from test_workflow import client,wait_for,wf
from backend import main, resource_manager as resources


class ResourceTests(unittest.TestCase):
    def test_claude_counts_cache_creation_and_reads(self):
        raw = json.dumps(dict(result="OK",usage=dict(input_tokens=2,cache_creation_input_tokens=6857,
                                                      cache_read_input_tokens=649,output_tokens=701)))
        _, usage = resources.cli_result("claude",raw)
        self.assertEqual((usage["input_tokens"],usage["output_tokens"]),(7508,701))

    def test_exact_and_estimated_tokens(self):
        usage = resources.ledger()
        token = resources.active.set(usage)
        try:
            call = resources.start("local","Test")
            resources.finish(call,"Wynik",{"prompt_tokens":12,"completion_tokens":9})
            self.assertEqual((call["inputType"],call["outputType"]),("exact","exact"))
            call = resources.start("claude","Test")
            self.assertEqual(call["outputType"],"unavailable")
            resources.finish(call,"Wynik")
            self.assertEqual(call["outputType"],"estimated")
            self.assertEqual(call["inputType"],"estimated")
            self.assertEqual(resources.cli_result("codex",json.dumps(
                {"type":"item.completed","item":{"type":"agent_message","text":"OK"}})+"\n"+
                json.dumps({"type":"turn.completed","usage":{"input_tokens":11,"output_tokens":2}})),
                ("OK",{"input_tokens":11,"output_tokens":2}))
        finally:
            resources.active.reset(token)

    def test_budget_and_cached_planner(self):
        body = dict(provider="claude",brief="Jesień",scenes=1,consent=True,resourceId="autumn")
        raw = json.dumps(dict(result=json.dumps(dict(style="Warm",scenes=[dict(text="Las",visualPrompt="Forest")])),
                              usage={"input_tokens":102,"output_tokens":22}))
        with patch.object(main,"resolve_tool",return_value="cli"),patch.object(
            main,"subprocess_checked",return_value=raw) as execute:
            for budget in ({"maxRequests":0},{"maxTokens":1}):
                self.assertEqual(client.post("/api/reel/plan",json=dict(body,budget=budget)).status_code,429)
            self.assertEqual(client.post("/api/reel/plan",json=body).status_code,200)
            self.assertEqual(client.post("/api/reel/plan",json=dict(body,budget={"maxRequests":0})).status_code,200)
            self.assertEqual(client.post("/api/reel/plan",json=dict(body,consent=False)).status_code,403)
            execute.assert_called_once()
        rows = [item["resources"] for item in client.get("/api/resources/plans").json()
                if item["resourceId"]=="autumn"]
        self.assertEqual(rows[0]["cache"],{"planner":1})
        self.assertEqual(rows[1]["calls"][0]["input"],102)

    def test_retry_after_agent_only_repeats_failed_step(self):
        graph = wf("brief","agent","output")
        graph["nodes"][1]["data"]["provider"] = "codex"
        graph["budget"] = {"maxRequests":1}
        raw = json.dumps({"type":"item.completed","item":{"type":"agent_message","text":"OK"}})
        original = main.input_text
        def fail_once(run,nid):
            if nid=="n2" and not run.get("attempt"):
                run["attempt"] = 1
                raise ValueError("test")
            return original(run,nid)
        with patch.object(main,"resolve_tool",return_value="cli"),patch.object(
            main,"subprocess_checked",return_value=raw) as execute,patch.object(main,"input_text",side_effect=fail_once):
            rid = client.post("/api/runs",json=dict(workflow=graph,mode="execute",allow_external_ai=True)).json()["id"]
            self.assertEqual(wait_for(rid)["status"],"failed")
            self.assertEqual(client.post(f"/api/runs/{rid}/retry",json={}).status_code,200)
            result = wait_for(rid)
            self.assertEqual(result["status"],"done",result)
            self.assertEqual(len(result["resources"]["calls"]),1)
            execute.assert_called_once()

    def test_project_export_accepts_numeric_budget(self):
        graph = wf("brief","output")
        graph["budget"] = {"maxTokens":500,"maxRequests":0}
        rid = client.post("/api/runs",json=dict(workflow=graph,mode="execute")).json()["id"]
        self.assertEqual(wait_for(rid)["status"],"done")
        self.assertEqual(client.get(f"/api/archive?project=true&run_id={rid}").status_code,200)
