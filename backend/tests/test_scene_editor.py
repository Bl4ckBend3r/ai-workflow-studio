import unittest
from unittest.mock import patch

from test_artifacts import execute
from test_workflow import client, wait_for
from backend import main, reel, reel_visual, storyboard


class SceneEditorTests(unittest.TestCase):
    def test_selected_job_reuses_source_and_runs_only_reel(self):
        workflow = dict(name="Sceny",nodes=[
            dict(id="board",data=dict(kind="storyboard",board=[
                dict(id="first",text="A",duration=1),dict(id="second",text="B",duration=2)])),
            dict(id="reel",data=dict(kind="reel")),
        ],edges=[dict(source="board",target="reel",sourceHandle="timeline",targetHandle="timeline")])

        def fake_render(settings, received, root, folder, *, selected=None):
            self.assertEqual(len(received),1)
            self.assertEqual(received[0][1]["filename"],"timeline.json")
            (folder/"video.mp4").write_bytes(b"fixture")
            return dict(scenes=1 if selected else 2,cacheHits=0),[]

        with patch.object(reel,"render",side_effect=fake_render) as render, patch.object(main,"run_agent") as agent:
            original = execute(workflow)
            self.assertEqual(original["status"],"done",original)
            response = client.post(f"/api/runs/{original['id']}/scenes/reel/render",json={
                "index":2,"scene":{"id":"second","text":"B","narration":"Lektor","duration":1.5},
                "settings":{},
            })
            self.assertEqual(response.status_code,202,response.text)
            result = wait_for(response.json()["id"])
            self.assertEqual(result["status"],"done",result)
            self.assertEqual(list(result["steps"]),["reel"])
            index, scene = render.call_args.kwargs["selected"]
            self.assertEqual((index,scene.narration,scene.duration),(2,"Lektor",1.5))
            agent.assert_not_called()

    def test_storyboard_and_composition_keep_scene_edits(self):
        board, _ = storyboard.build([dict(text="A",duration=1,narration="Głos",variation=2)],"")
        self.assertEqual((board["scenes"][0]["narration"],board["scenes"][0]["variation"]),("Głos",2))
        layer = reel.Placement(scene=1,role="text",text="T",end=1,
                               transform={"rotation":90},motion={"keyframes":[{"at":0},{"at":1,"opacity":.2}]})
        scene = dict(duration=1,camera="static",captions=[],layers=[layer.model_dump()])
        html = reel_visual.composition(scene,360,640,reel_visual.PRESETS["cinematic"],reel.SubtitleStyle())
        self.assertIn('data-placement="0"',html)
        self.assertIn('"rotation": 90',html)
        self.assertIn("seekPlacements(t)",html)
        with self.assertRaises(ValueError):
            reel.Placement(scene=1,role="image",transform={"rotation":900})
