import unittest
from pathlib import Path

from pydantic import ValidationError

from backend import director, reel, storyboard, scene_generator, visual_engine


class DirectorTests(unittest.TestCase):
    def setUp(self):
        self.board = storyboard.build([dict(text="Powrót do portu", duration=3,
            direction=dict(profile="cool",shots=[dict(size="wide",reference="port",renderer="remotion"),
                dict(size="macro",reference="rope",foreground="hand",transition="match",weight=2)]))],"")[0]
        self.scenes = storyboard.scenes_of(self.board["scenes"])
        self.parent = dict(id="scene-01",frames=73,duration=73/24,scene=1,visual=visual_engine.resolve(
            visual_engine.Options(renderer="hyperframes-2"),"Port"),layers=[],camera="static",
            captions=[dict(start=0,end=3,text="Port")])
        self.assets = dict(port=dict(role="video",offset=0,length=5),rope=dict(role="image"),hand=dict(role="image"))

    def test_roundtrip_timing_and_continuity(self):
        shots = director.expand([self.parent],self.scenes,24,self.assets)
        self.assertEqual([s["frames"] for s in shots],[25,48])
        self.assertEqual([s["visual"]["renderer"] for s in shots],["remotion","hyperframes-2"])
        self.assertEqual(shots[1]["direction"]["phase"],25/73)
        self.assertTrue(shots[1]["layers"][1]["graphic"])
        self.assertEqual(shots[1]["direction"]["keys"][0]["x"],0)
        self.assertEqual(shots[0]["captions"],[])
        self.assertEqual(len(self.parent["captions"]),1)
        self.assertEqual(storyboard.build(self.board["scenes"],"")[0],self.board)

    def test_invalid_input_and_short_video(self):
        with self.assertRaises(ValidationError):
            director.Shot(renderer="python")
        with self.assertRaises(ValidationError):
            director.Shot(reference="../asset")
        self.assets["port"]["length"]=.5
        with self.assertRaisesRegex(ValueError,"za krótki"):
            director.expand([self.parent],self.scenes,24,self.assets)

    def test_short_generated_motion_returns_to_still(self):
        self.parent["layers"] = [dict(role="image"),dict(role="video",length=1.5,offset=0)]
        for shot in self.scenes[0].direction.shots:
            shot.reference = shot.foreground = None
        shots = director.expand([self.parent],self.scenes,24,{})
        self.assertEqual([s["layers"][0]["role"] for s in shots],["video","image"])

    def test_no_filler_for_unknown_subject(self):
        scene = dict(productionMode="hybrid",index=2,visualPrompt="Antique violin",direction={"shots":[{}]})
        self.assertEqual(visual_engine.production_mode(scene),"hybrid")

    def test_reference_only_without_inference(self):
        inputs=[dict(type=item["role"],node=name,id=name) for name,item in self.assets.items()]
        _,_,bound=scene_generator.populate(Path("."),"run","generator",self.board,inputs,None,"",lambda *a:None)
        self.assertEqual(bound,inputs)

    def test_cache_is_local_to_the_edited_shot(self):
        def keys():
            return [reel.scene_key(s,reel.Settings(),{}, {}) for s in
                    director.expand([self.parent],self.scenes,24,self.assets)]
        original=keys()
        self.scenes[0].direction.shots[1].size="close"
        changed=keys()
        self.assertEqual(original[0],changed[0])
        self.assertNotEqual(original[1],changed[1])
