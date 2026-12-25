import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from test_artifacts import ROOT, execute, media_block, sample, upload
from test_workflow import client
from backend import artifacts, reel, reel_audio, reel_visual, storyboard


def workflow(settings, media_records=()):
    nodes = [
        {"id":"board","data":{"kind":"storyboard","board":[{"text":"Kadr z obrazem","duration":1.5},
                                                        {"text":"Kadr z nagraniem","duration":2.5}]}},
        {"id":"film","data":{"kind":"reel","label":"Rolka","reel":settings}},
    ]
    edges = [dict(source="board",target="film",sourceHandle="timeline",targetHandle="timeline")]
    for name, record in media_records:
        nodes.append(dict(id=name,data=media_block(record)))
        edges.append(dict(source=name,target="film",sourceHandle=record["type"],targetHandle=record["type"]))
    return dict(name="Test produkcji rolki", nodes=nodes, edges=edges)


class ReelTests(unittest.TestCase):
    def test_editorial_voice_and_captions(self):
        import tempfile
        from unittest.mock import patch
        from backend import narration
        from test_workflow import client
        voice = narration.Voice(pronunciation={"AI":"ej aj"},speed=1.1,pause=.25)
        self.assertEqual(voice.spoken("Ai, Aids i AI."),"ej aj, Aids i ej aj.")
        with patch.object(narration,"piper_runtime",return_value=None):
            self.assertEqual(narration.provider(voice,"pl-PL"),"windows")
            with self.assertRaises(ValueError):
                narration.provider(narration.Voice(provider="piper"),"pl-PL")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"voice.wav"
            path.write_bytes(b"RIFF")
            with patch.object(narration,"synthesize",return_value=[path]):
                response = client.post("/api/reel/voice-preview",json=dict(
                    language="pl-PL",text="Próba",speech=voice.model_dump()))
                self.assertEqual(response.headers["content-type"],"audio/wav")
            cue = dict(start=0,end=3,text="Liście zmieniają kolor na czerwony")
            words = [dict(start=1.2,end=1.6,text="kolor")]
            cues = reel_audio.aligned_cues(cue,words)
            self.assertEqual(cues[1]["start"],1.2)
            self.assertEqual(" ".join(c["text"] for c in cues),cue["text"])
            path = Path(tmp)/"captions.ass"
            self.assertTrue(reel_audio.write_ass([dict(duration=3,captions=cues)],path,(720,1280)))
            self.assertIn("0:00:01.20",path.read_text(encoding="utf-8"))

    def test_editorial_compositions_follow_subject(self):
        from backend import visual_engine
        options = visual_engine.Options(renderer="auto",transition="fade",template="parallax")
        leaf = visual_engine.direct(options,"Chlorofil zanika","Forest",1)
        self.assertEqual(leaf.blender.template,"leaf")
        self.assertEqual(leaf.overlay,"none")
        self.assertEqual(leaf.transition,"cut")
        self.assertEqual(visual_engine.direct(options,"Zima","Close-up",2).renderer,"hyperframes-2")
        self.assertIsNone(options.overlay)

    def test_sizes_and_settings(self):
        for short in (360,720,1080):
            for format_, width, height in (("9:16",short,short*16//9),("16:9",short*16//9,short),("1:1",short,short)):
                with self.subTest(format=format_,size=short):
                    self.assertEqual(reel.dimensions(reel.Settings(format=format_,resolution=short)),(width,height))
        for bad in (dict(resolution=4),dict(captionStyle={"color":"red"}),dict(placements=[
                {"scene":1,"role":"video","start":-1}]), dict(placements=[
                {"scene":1,"role":"video","start":2,"end":1}])):
            with self.assertRaises(ValueError):
                reel.Settings.model_validate(bad)

    def test_unequal_times_and_bounds(self):
        board, clock = storyboard.build([dict(text="A",duration=1.5),dict(text="B",duration=2.75)],"")
        scenes = reel.timeline(board,clock)
        self.assertEqual([s.duration for s in scenes],[1.5,2.75])
        clock["tracks"][0]["clips"][1]["start"] = 1
        with self.assertRaisesRegex(ValueError,"różne"):
            reel.timeline(board,clock)
        settings = reel.Settings(placements=[dict(scene=2,role="text",text="Napisy",start=1.2,end=4)])
        with self.assertRaisesRegex(ValueError,"wykracza"):
            reel.compile_scenes(settings,scenes,[],ROOT,None,ROOT)
        settings = reel.Settings(placements=[dict(scene=1,role="video",source="outside")])
        with self.assertRaisesRegex(ValueError,"podłącz"):
            reel.compile_scenes(settings,scenes,[],ROOT,None,ROOT)

    def test_presets_escape_text_and_highlight_words(self):
        cue = {"start":0,"end":1,"text":"<script>","words":[{"start":0,"end":0.5,"text":"<script>"}]}
        scene = dict(duration=1,camera="pan",captions=[cue],layers=[
            dict(role="text",text="<img onerror=alert(1)>",start=0,end=1),
            dict(role="video",file="visual-00.mp4",start=0,end=1)])
        outputs = [reel_visual.composition(scene,360,640,preset,reel.SubtitleStyle())
                   for preset in reel_visual.PRESETS.values()]
        self.assertEqual(len(set(outputs)), 5)
        for output in outputs:
            self.assertIn("&lt;img onerror=alert(1)&gt;",output)
            self.assertIn("&lt;script&gt;",output)
            self.assertIn('data-word-start="0"',output)
            self.assertIn('data-track-index="1"',output)
            self.assertIn('data-width="360" data-height="640"',output)

    def test_srt_validation_and_time_conversion(self):
        srt = "1\n00:00:00,800 --> 00:00:02,200\nTekst\n"
        cue, = reel_audio.parse_srt(srt)
        self.assertEqual(reel_audio.parse_srt((srt+"\n"+srt).replace("\n","\r\n")),[cue,cue])
        self.assertEqual(list(reel_audio.local_cues([cue],.5,1.5,1)),
                         [dict(start=.5,end=1.5,text="Tekst")])
        with self.assertRaises(ValueError):
            reel_audio.parse_srt(srt.replace("02,200","00,000"))
        self.assertEqual(reel_audio.fmt_time(59.9998),"00:01:00,000")

    def test_narration_extends_scene_and_drives_captions(self):
        from unittest.mock import patch
        item = dict(id="voice", node="voice", type="audio", filename="voice.wav")
        settings = reel.Settings(placements=[dict(scene=1,role="voice",source="voice",start=.5)])
        scenes = storyboard.scenes_of([dict(text="Lektor",duration=1),dict(text="Koniec",duration=2)])
        with patch("backend.reel.local_asset", return_value=ROOT/"voice.wav"), patch("backend.reel.media.probe",
                return_value=dict(streams=[dict(codec_type="audio")],format=dict(duration="2.1"))):
            output = reel.compile_scenes(settings,scenes,[("audio",item)],ROOT,None,ROOT)
        self.assertAlmostEqual(output[0]["duration"],2.6)
        self.assertAlmostEqual(output[0]["captions"][0]["end"],2.6)
        self.assertEqual(output[0]["captions"][0]["start"],.5)
        self.assertEqual(output[1]["duration"],2)

    def test_smart_captions_avoid_duplicate_titles_and_fit_safe_area(self):
        scenes = storyboard.scenes_of([dict(text="Niebo",duration=5),
                                       dict(text="Tytuł",duration=5,narration="Wyjaśnienie")])
        settings = reel.Settings(smartCaptions=True,placements=[
            dict(scene=1,role="caption",text="Niebo",end=4),
            dict(scene=2,role="caption",text="Wyjaśnienie",end=3)])
        first, second = reel.compile_scenes(settings,scenes,[],ROOT,None,ROOT)
        self.assertEqual(first["layers"],[])
        self.assertEqual(second["layers"][0]["text"],"Tytuł")
        self.assertTrue(first["qcCaptionFit"])
        self.assertFalse(list(reel.reel_quality.text_findings(first,(720,1280),settings.captionStyle)))
        legacy = settings.model_copy(update={"smartCaptions":False})
        original = reel.compile_scenes(legacy,scenes,[],ROOT,None,ROOT)[0]
        self.assertEqual(original["layers"][0]["text"],"Niebo")

    def test_smart_captions_avoid_title_inside_narration(self):
        scenes = storyboard.scenes_of([dict(text="Dlaczego niebo jest niebieskie?",duration=5),
                                       dict(text="Niebo",duration=5)])
        settings = reel.Settings(smartCaptions=True,placements=[
            dict(scene=1,role="caption",text="Czy wiesz, dlaczego niebo jest niebieskie?",end=3.174),
            dict(scene=2,role="caption",text="Niebosklon",end=3)])
        first, second = reel.compile_scenes(settings,scenes,[],ROOT,None,ROOT)
        self.assertEqual(first["layers"],[])
        self.assertEqual(first["captions"][0]["text"],settings.placements[0].text)
        self.assertEqual(second["layers"][0]["text"],"Niebo")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Brak FFmpeg lub FFprobe")
    def test_mixed_renderer_cut_normalizes_time_bases(self):
        import tempfile
        ffmpeg,ffprobe = shutil.which("ffmpeg"),shutil.which("ffprobe")
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            folder = Path(temp)
            settings = reel.Settings(format="1:1",resolution=360,fps=24,editorial=True,transition="cut")
            scenes = [dict(duration=1,frames=24,renderer=name,captions=[]) for name in ("classic","remotion")]
            clips = []
            for i,base in enumerate((12288,90000)):
                clip = folder/f"test-{i}.mp4"
                subprocess.run([ffmpeg,"-v","error","-y","-f","lavfi","-i","color=blue:s=360x360:r=24:d=1",
                                "-video_track_timescale",str(base),str(clip)],check=True,timeout=30)
                clips.append(clip)
            reel.assemble(folder,clips,scenes,settings,None,ffmpeg)
            reel.verify_video(folder/"video.mp4",ffprobe,settings,2,False)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Brak FFmpeg lub FFprobe")
    def test_all_transitions_keep_duration(self):
        import tempfile
        ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            folder = Path(temp)
            settings = reel.Settings(format="1:1",resolution=360,fps=24)
            scenes = [dict(duration=1,frames=24),dict(duration=1.5,frames=36)]
            clips = []
            for i, (color, scene) in enumerate(zip(("red","blue"),scenes)):
                clip = folder/f"test-{i}.mp4"
                subprocess.run([ffmpeg,"-v","error","-y","-f","lavfi","-i",
                                f"color={color}:s=360x360:r=24:d={scene['duration']}","-pix_fmt","yuv420p",
                                str(clip)],check=True,timeout=30)
                clips.append(clip)
            for transition in ("cut","fade","slide","zoom","crossfade"):
                with self.subTest(transition=transition):
                    options = settings.model_copy(update={"transition":transition})
                    reel.assemble(folder,clips,scenes,options,None,ffmpeg)
                    reel.verify_video(folder/"video.mp4",ffprobe,options,2.5,False)

    @unittest.skipUnless(os.getenv("TEST_REEL")=="1" and os.name=="nt" and all(shutil.which(x) for x in
                           ("ffmpeg","ffprobe","hyperframes")) and Path(os.getenv("HYPERFRAMES_BROWSER_PATH","")).is_file(),
                           "Test wymaga TEST_REEL=1, HyperFrames, Chrome, FFmpeg i głosu polskiego Windows")
    def test_real_vertical_reel_and_cache(self):
        image = sample("source.png","-f","lavfi","-i","color=c=red:s=256x256","-frames:v","1")
        video = sample("source.mp4","-f","lavfi","-i","testsrc2=s=320x480:r=24:d=2.5","-pix_fmt","yuv420p")
        music = sample("source.wav","-f","lavfi","-i","sine=frequency=220:duration=2.5")
        srt = b"1\n00:00:00,000 --> 00:00:02,300\nPrzykladowy napis\n"
        words = json.dumps({"words":[dict(word="Przykladowy",start=0,end=.8),dict(word="napis",start=.8,end=1.6)]}).encode()
        sources = []
        for origin, name, payload in (("picture","a.png",image),("clip","b.mp4",video),("song","c.wav",music),
                                       ("cue","d.srt",srt),("words","e.json",words)):
            response = upload(payload,name)
            self.assertEqual(response.status_code,201,response.text)
            sources.append((origin,response.json()))
        settings = dict(format="9:16",resolution=1080,fps=24,voice="pl-PL",transition="crossfade",
                        camera="ken-burns",placements=[
            dict(scene=1,role="image",source="picture"),
            dict(scene=2,role="video",source="clip"),
            dict(scene=2,role="music",source="song",gain=.35,fadeIn=.25,fadeOut=.35),
            dict(scene=2,role="subtitles",source="cue"),
            dict(scene=2,role="words",source="words")])
        data = workflow(settings,sources)
        run = execute(data,timeout=500)
        self.assertEqual(run["status"],"done",run.get("error"))
        result = run["steps"]["film"]["result"]
        meta = result["metadata"]
        self.assertEqual([(i["codec_name"],i["codec_type"]) for i in meta["streams"]],[("h264","video"),("aac","audio")])
        self.assertEqual((meta["streams"][0]["width"],meta["streams"][0]["height"]),(1080,1920))
        self.assertEqual(meta["streams"][0]["r_frame_rate"],"24/1")
        self.assertEqual(meta["cacheHits"],0)
        files = {f["filename"]:f for f in result["artifacts"]}
        chart = client.get(files["reel-timeline.json"]["url"]).json()
        a,b = chart["tracks"][0]["clips"]
        self.assertNotEqual(a["duration"],b["duration"])
        self.assertEqual(a["end"],b["start"])
        self.assertAlmostEqual(float(meta["format"]["duration"]),chart["duration"],delta=.05)
        self.assertIn("Przykladowy napis",client.get(files["captions.srt"]["url"]).text)
        source = artifacts.locate(ROOT,files["video.mp4"])
        samples = []
        for index, pt in enumerate((.9,b["start"]+.9,b["start"]+1.65)):
            frames = subprocess.check_output(["ffmpeg","-v","error","-ss",str(pt),"-i",str(source),"-vf",
                                              "scale=32:56","-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","-"],timeout=20)
            self.assertEqual(len(frames),32*56*3)
            samples.append(frames)
        self.assertGreater(sum(abs(x-y) for x,y in zip(*samples[:2])),30_000)
        self.assertGreater(sum(abs(x-y) for x,y in zip(*samples[1:])),8_000)
        data["nodes"][0]["data"]["board"][0]["text"] = "Nowy obraz"
        run2 = execute(data,timeout=420)
        self.assertEqual(run2["status"],"done",run2.get("error"))
        self.assertEqual(run2["steps"]["film"]["result"]["metadata"]["cacheHits"],1)
        preview = workflow(dict(format="9:16",resolution=360,fps=24,transition="cut"))
        preview["nodes"][0]["data"]["board"] = [dict(text="Szybki podgląd",duration=0.75)]
        low = execute(preview,timeout=420)
        self.assertEqual(low["status"],"done",low.get("error"))
        low_meta = low["steps"]["film"]["result"]["metadata"]
        self.assertEqual(low_meta["quality"],"preview")
        self.assertEqual((low_meta["streams"][0]["width"],low_meta["streams"][0]["height"]),(360,640))
        if evidence := os.getenv("STUDIO_REEL_EVIDENCE"):
            directory = Path(evidence)
            directory.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,directory/"reel.mp4")
            for i, t in enumerate((.9,b["start"]+.9),1):
                subprocess.run(["ffmpeg","-v","error","-y","-ss",str(t),"-i",str(source),
                                "-vf","scale=270:480","-frames:v","1",str(directory/f"frame-{i}.png")],
                               check=True,timeout=20)
