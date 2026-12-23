import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import reel, reel_visual, storyboard


class TimelineEditorTests(unittest.TestCase):
    def test_graphic_does_not_replace_storyboard_media_and_captions_are_timed(self):
        board, clock = storyboard.build([dict(text="A",duration=2),dict(text="B",duration=1)], "")
        board["scenes"][0]["visualAsset"] = dict(id="background",node="generator")
        records = [dict(id="background",node="generator",filename="bg.png",type="image"),
                   dict(id="one",node="generator",filename="first.png",type="image"),
                   dict(id="two",node="generator",filename="second.png",type="image")]
        settings = reel.Settings(placements=[
            dict(scene=1,role="graphic",source="generator",filename="second.png",start=.5,end=1.5),
            dict(scene=1,role="caption",text="Napisy",start=.75,end=1.25),
            dict(scene=1,role="voice",source="muted-missing",muted=True),
        ], voice="pl-PL")
        with tempfile.TemporaryDirectory() as temporary, patch.object(reel,"local_asset",
                side_effect=lambda root, record: root/record["filename"]), patch.object(
                reel.narration,"synthesize",return_value=[]) as voice:
            root = Path(temporary)
            scenes = reel.compile_scenes(settings,reel.timeline(board,clock),
                [("image",record) for record in records],root,None,root,board["scenes"])
        self.assertEqual(voice.call_args.args[1],["B"])
        self.assertEqual([layer["path"].name for layer in scenes[0]["layers"] if layer["role"]=="image"],
                         ["bg.png","second.png"])
        self.assertEqual(scenes[0]["captions"],[dict(start=.75,end=1.25,text="Napisy",words=[])])
        staged = dict(scenes[0],layers=[dict(layer,file="asset.png") for layer in scenes[0]["layers"]])
        _, markup, _, media = reel_visual.composition(staged,360,640,reel_visual.PRESETS["cinematic"],
                                                      settings.captionStyle,react=True)
        self.assertIn("timeline-graphic",markup)
        self.assertTrue(media[-1]["graphic"])

    def test_timeline_edits_do_not_invalidate_other_scenes(self):
        board, clock = storyboard.build([dict(text="A",duration=2),dict(text="B",duration=2)],"")
        original = reel.Settings(placements=[dict(scene=1,role="caption",text="A",start=.5,end=1)])
        edited = reel.Settings(placements=[dict(scene=1,role="caption",text="A",start=1,end=1.5)])
        def keys(settings, root):
            scenes = reel.compile_scenes(settings,reel.timeline(board,clock),[],root,None,root)
            return [reel.scene_key(scene,settings,{}, {}) for scene in scenes]
        with tempfile.TemporaryDirectory() as temporary:
            base, changed = (keys(settings,Path(temporary)) for settings in (original,edited))
        self.assertNotEqual(base[0],changed[0])
        self.assertEqual(base[1],changed[1])
