import json
import unittest
from unittest.mock import Mock, patch

from test_workflow import client
from backend import comfyui, local_llm, main


class LocalPlannerTests(unittest.TestCase):
    def test_idle_release_only_on_cache_miss(self):
        body = dict(provider="local",brief="Światło",scenes=1,local={"model":"demo","releaseComfy":True})
        plan = dict(style="Świt",scenes=[dict(text="Słońce",visualPrompt="Sun")])
        responses = [{"data":[{"id":"demo"}]},{"choices":[{"message":{"content":json.dumps(plan)}}]}]
        with (patch.object(local_llm.Endpoint,"request",side_effect=responses),
              patch.object(comfyui,"release_idle") as release,patch.object(comfyui.time,"sleep")):
            for _ in range(2):
                self.assertEqual(client.post("/api/reel/plan",json=body).status_code,200)
            release.assert_called_once()

    def test_loopback_only(self):
        for endpoint in ("https://localhost:1234/v1","http://127.0.0.1:1234@evil.net/v1",
                         "http://192.168.1.1:8080","http://localhost:1234/v1?x=5","http://localhost:0"):
            self.assertEqual(client.post("/api/reel/local-models",json={"endpoint":endpoint}).status_code,422)
        self.assertEqual(local_llm.Endpoint(endpoint="http://localhost:8080").endpoint,"http://127.0.0.1:8080/v1")

    def test_discovery_validated_plan_and_cache(self):
        body = dict(provider="local",brief="Wiosna nad Wisłą",scenes=1,
                    local=dict(model="local",endpoint="http://127.0.0.1:8080/v1",maxTokens=800))
        plan = dict(style="Świt",scenes=[dict(text="Wisła",narration="Rzeka budzi się.",visualPrompt="River")])
        responses = [{"data":[{"id":"local"}]}]*2+[{"choices":[{"message":{"content":json.dumps(plan)}}]}]
        with patch.object(local_llm.Endpoint,"request",side_effect=responses) as http, patch.object(main,"run_agent") as cli:
            response = client.post("/api/reel/local-models",json={"endpoint":body["local"]["endpoint"]})
            self.assertEqual(response.json()["models"],["local"])
            for _ in range(2):
                result = client.post("/api/reel/plan",json=body)
                self.assertEqual(result.status_code,200,result.text)
                self.assertEqual(result.json()["scenes"][0]["narration"],"Rzeka budzi się.")
            self.assertEqual(http.call_count,3)
            self.assertEqual(http.call_args.args[1]["max_tokens"],800)
            cli.assert_not_called()

    def test_invalid_result_never_falls_back_or_caches(self):
        body = dict(provider="local",brief="Test",scenes=2,local={"model":"demo"})
        with patch.object(local_llm.Endpoint,"request",side_effect=lambda path,*a,**kw:
                {"data":[{"id":"demo"}]} if path=="/v1/models" else {"choices":[{"message":{"content":"{}"}}]}) as http, patch.object(main,"run_agent") as cli:
            for _ in range(2):
                self.assertEqual(client.post("/api/reel/plan",json=body).status_code,422)
            self.assertEqual(http.call_count,4)
            cli.assert_not_called()

    def test_gpu_release_only_for_matching_instance(self):
        settings = local_llm.Settings(model="local",release=True)
        for responses, route in [
            ([{"models":[{"loaded_instances":[{"id":"local"},{"id":"other"}]}]},{}],"/api/v1/models/unload"),
            ([RuntimeError(),{"data":[{"id":"local","status":{"value":"loaded"}}]},{}],"/models/unload?wait=1"),
        ]:
            with (patch.object(local_llm,"pending",(settings,local_llm.time.monotonic())),
                  patch.object(local_llm.Endpoint,"request",side_effect=responses) as http):
                with comfyui.gpu_job(Mock(),"sdxl",lambda *_:None):
                    self.assertEqual(http.call_args.args[0],route)
                    self.assertIsNone(local_llm.pending)
