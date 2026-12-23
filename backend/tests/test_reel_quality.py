import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import reel, reel_quality, reel_visual, storyboard


class QualityTests(unittest.TestCase):
    def test_metrics_map_to_scene_local_times(self):
        scenes = [dict(id="a",scene=1,duration=1,layers=[],captions=[]),
                  dict(id="b",scene=2,duration=1,layers=[{"role":"video"}],captions=[])]
        probe = {"streams":[{"codec_type":"video","duration":"2"},{"codec_type":"audio"}]}
        logs = [
            "black_start:0 black_end:0.6\nfreezedetect.freeze_start: 1.1",
            "frame:0 pts_time:1.2\nlavfi.astats.Overall.Peak_level=-0.01",
        ]
        with patch.object(reel_quality,"run_command",side_effect=logs):
            report = reel_quality.analyze(Path("video.mp4"),scenes,(360,640),reel.SubtitleStyle(),24,probe,"ffmpeg")
        first,second = report["scenes"]
        self.assertEqual([(n["code"],n["start"]) for n in first["findings"]],[("black_frames",0)])
        self.assertEqual([(n["code"],n["start"]) for n in second["findings"]],
                         [("frozen_frames",.1),("audio_clipping",.2)])

    def test_caption_fix_changes_only_selected_scene_key(self):
        scene = dict(id="test",scene=1,duration=1,camera="static",layers=[],
                     captions=[dict(start=0,end=1,text="Tekst "*64,words=[])])
        settings = reel.Settings(captionStyle={"size":12})
        fixed = dict(scene,qcCaptionFit=True)
        notes = list(reel_quality.text_findings(scene,(360,640),settings.captionStyle))
        self.assertEqual({n["code"] for n in notes},{"caption_overflow","unsafe_caption"})
        self.assertFalse(list(reel_quality.text_findings(fixed,(360,640),settings.captionStyle)))
        self.assertNotEqual(reel.scene_key(scene,settings,{},{}),reel.scene_key(fixed,settings,{},{}))
        markup = reel_visual.composition(fixed,360,640,reel_visual.PRESETS["cinematic"],settings.captionStyle)
        self.assertIn("left:13%;right:13%;bottom:22%",markup)

    def test_missing_media_and_invalid_timing_keep_scene_context(self):
        board, _ = storyboard.build([dict(text="A",duration=1),dict(id="b",text="B",duration=1)],"")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for layer,code in [(dict(role="video",source="absent"),"missing_media"),
                               (dict(role="text",text="B",end=2),"timing_error")]:
                settings = reel.Settings(placements=[dict(layer,scene=2)])
                with self.assertRaises(reel_quality.SceneIssue) as exc:
                    reel.compile_scenes(settings,reel.timeline(board),[],root,None,root)
                row, = exc.exception.quality_report["scenes"]
                self.assertEqual((row["scene"],row["index"],row["findings"][0]["code"]),("b",2,code))
