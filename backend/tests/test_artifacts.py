import io
import json
import re
import shutil
import subprocess
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from test_workflow import TEMP, client, wait_for, wf
from backend import main, media, ports, storyboard

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")
ROOT = Path(TEMP.name).resolve()


def execute(data, mode="execute", timeout=60):
    response = client.post("/api/runs", json={"workflow": data, "mode": mode})
    if response.status_code != 202:
        raise AssertionError(response.text)
    return wait_for(response.json()["id"], ("done", "failed", "waiting"), timeout)


def upload(content, name, **headers):
    return client.post("/api/media", content=content,
                       headers={"Content-Type": "application/octet-stream", "X-Filename": name, **headers})


def sample(name, *args):
    path = ROOT / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(path)], check=True, timeout=30)
    return path.read_bytes()


def clip(name="klip.mp4"):
    return sample(name, "-f", "lavfi", "-i", "testsrc=s=64x64:r=10:d=1", "-f", "lavfi", "-i", "sine=d=1",
                  "-shortest", "-pix_fmt", "yuv420p")


def media_block(record):
    return {"kind": "media", "label": "Import", "asset": record["asset"], "assetType": record["type"]}


class PortTests(unittest.TestCase):
    def check(self, data):
        return client.post("/api/validate", json=data).status_code

    def test_every_block_has_known_ports(self):
        self.assertEqual(set(ports.BLOCKS), main.KINDS)
        self.assertEqual(ports.TYPES, ("text", "json", "image", "video", "audio", "subtitles", "timeline"))
        for block in ports.BLOCKS.values():
            self.assertLessEqual({*block["in"], *block["out"]}, {*ports.TYPES, "any"})

    def test_untyped_edges_keep_old_rules(self):
        """Every pair accepted before typed ports still validates, except fixed-arity blocks tested elsewhere."""
        old = sorted(main.KINDS - {"media", "storyboard", "scene_generator", "transcribe", "reel", "text_to_image",
                                  "image_to_video", "text_to_video", "voice"})
        for source in old:
            for target in old:
                if (source, target) == ("video", "edit"):
                    continue  # one clip was already rejected
                with self.subTest(source=source, target=target):
                    prefix = () if source in ("brief", "file") else ("brief",)
                    expected = 422 if target in ("brief", "file") else 200
                    self.assertEqual(self.check(wf(*prefix, source, target)), expected)

    def test_text_montage_behind_approval_stays_textual(self):
        data = wf("video", "approval", "edit")
        self.assertEqual(self.check(data), 200)

    def test_typed_edges(self):
        data = wf("brief", "image", "agent")
        for s, t, code in (("text", "text", 200), ("image", "text", 422), ("video", "text", 422),
                           ("text", "image", 422), ("nope", None, 422), (["text"], None, 422)):
            with self.subTest(s=s, t=t):
                data["edges"][1].update(sourceHandle=s, targetHandle=t)
                self.assertEqual(self.check(data), code)

    def test_pass_through_forwards_types(self):
        data = wf("brief", "audio", "approval", "transcribe")
        self.assertEqual(self.check(data), 200)
        data = wf("brief", "image", "approval", "transcribe")
        self.assertEqual(self.check(data), 422)
        data = wf("brief", "edit", "transcribe")
        data["edges"][1].update(sourceHandle="video", targetHandle="video")
        self.assertEqual(self.check(data), 422)

    def test_parallel_edges_need_different_ports(self):
        data = wf("brief", "storyboard", "output")
        data["edges"].append(dict(data["edges"][1], id="x", sourceHandle="timeline"))
        self.assertEqual(self.check(data), 200)
        data["edges"].append(dict(data["edges"][2], id="y"))
        self.assertEqual(self.check(data), 422)

    def test_gui_rules_match_backend(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node unavailable")
        root = Path(__file__).resolve().parents[2]
        cases = []
        kinds = sorted(main.KINDS)
        for a in kinds:
            for b in kinds:
                parent = {"transcribe": "audio", "reel": "storyboard", "scene_generator": "storyboard", "voice": "storyboard",
                          "image_to_video": "image"}.get(a, "brief")
                nodes = {"p": {"kind": parent}, "a": {"kind": a}, "b": {"kind": b}}
                if a == "media":
                    nodes["a"]["assetType"] = "video"
                edges = [{"source": "a", "target": "b"}]
                if ports.inputs(nodes["a"]):
                    edges.insert(0, {"source": "p", "target": "a"})
                for s in (None, "text", "video", "any", "timeline"):
                    for t in (None, "text", "json", "any"):
                        cases.append([nodes, [*edges[:-1], dict(edges[-1], sourceHandle=s, targetHandle=t)]])
        expected = []
        for nodes, edges in cases:
            try:
                incoming = ports.check(["p", "a", "b"], edges, nodes)
                expected.append(list(incoming["b"][0][1:]))
            except ValueError:
                expected.append(None)
        script = ("import {readFileSync} from 'node:fs';import {portRules} from './ports.js';"
                  "const r=portRules(JSON.parse(readFileSync('../../backend/ports.json','utf8')));"
                  "const cases=JSON.parse(readFileSync(0,'utf8'));"
                  "console.log(JSON.stringify(cases.map(([n,e])=>{"
                  "const nodes=Object.entries(n).map(([id,data])=>({id,data}));const last=e.at(-1);"
                  "return r.problem(nodes,e.slice(0,-1),last)?null:r.resolve(nodes,last)})))")
        result = subprocess.run([node, "--input-type=module", "-e", script], cwd=root / "frontend" / "src",
                                input=json.dumps(cases), capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        for case, mine, gui in zip(cases, expected, json.loads(result.stdout), strict=True):
            self.assertEqual(mine, gui, case)


class StoryboardTests(unittest.TestCase):
    def test_parse_and_timeline(self):
        scenes, timeline = storyboard.build(None, "Wstęp | 2,5\n\nDługie rozwinięcie tematu w kilku słowach\nKoniec | 1 s")
        self.assertEqual([s["duration"] for s in scenes["scenes"]], [2.5, 2.9, 1.0])
        self.assertEqual([c["start"] for c in timeline["tracks"][0]["clips"]], [0.0, 2.5, 5.4])
        self.assertEqual(scenes["duration"], timeline["duration"])
        scenes, _ = storyboard.build(None, '{"scenes":[{"text":"A","duration":3},{"text":"B"}]}')
        self.assertEqual([s["duration"] for s in scenes["scenes"]], [3, 2.0])

    def test_rejects_invalid_scenes(self):
        for board in ([{"text": "A", "duration": 0.1}], [{"text": " ", "duration": 2}], [{"duration": 2}], ["A"],
                      [{"text": "A", "duration": 60}] * 11, "tekst"):
            data = wf("brief", "storyboard")
            data["nodes"][1]["data"]["board"] = board
            self.assertEqual(client.post("/api/validate", json=data).status_code, 422, board)
        with self.assertRaises(ValueError):
            storyboard.build(None, "")

    def test_artifacts_flow_through_blocks(self):
        data = wf("storyboard", "condition", "output", "export")
        data["nodes"][0]["data"]["board"] = [{"text": "Otwarcie", "duration": 2}, {"text": "Finał", "duration": 3.5}]
        data["edges"][0].update(sourceHandle="timeline", targetHandle="any")
        data["edges"][1].update(sourceHandle="any", targetHandle="any")
        run = execute(data)
        self.assertEqual(run["status"], "done", run.get("error"))
        made = run["steps"]["n0"]["result"]["artifacts"]
        self.assertEqual([(a["type"], a["format"]) for a in made], [("json", "json"), ("timeline", "json")])
        for item in made:
            self.assertEqual(set(item), {"id", "type", "format", "metadata", "path", "node", "filename", "size", "created", "url"})
            self.assertFalse(Path(item["path"]).is_absolute())
        passed = run["steps"]["n2"]["result"]["artifacts"]
        self.assertEqual([a["type"] for a in passed], ["text", "timeline"])
        self.assertEqual(passed[1]["id"], made[1]["id"])
        timeline = client.get(passed[1]["url"])
        self.assertEqual(timeline.headers["content-type"], "application/json")
        self.assertEqual([c["duration"] for c in timeline.json()["tracks"][0]["clips"]], [2, 3.5])
        self.assertEqual(client.get(f"/api/runs/{run['id']}/artifacts/n0?artifact=nope").status_code, 404)
        archive = client.get("/api/archive?project=true&run_id=" + run["id"])
        with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
            self.assertIn(run["id"] + "/n0/timeline.json", z.namelist())
            exported = json.loads(z.read(run["id"] + "/workflow.json"))
        self.assertEqual(exported["edges"][0]["sourceHandle"], "timeline")
        self.assertEqual(client.post("/api/validate", json=exported).status_code, 200)

    def test_json_port_delivers_file_contents(self):
        data = wf("storyboard", "agent")
        data["nodes"][0]["data"]["board"] = [{"text": "Otwarcie", "duration": 2}]
        self.assertEqual(execute(data)["steps"]["n1"]["input"], "Otwarcie")
        data["edges"][0].update(sourceHandle="json", targetHandle="text")
        self.assertEqual(json.loads(execute(data)["steps"]["n1"]["input"])["scenes"][0]["duration"], 2)

    def test_preview_writes_no_files(self):
        run = execute(wf("brief", "storyboard"), mode="preview")
        result = run["steps"]["n1"]["result"]
        self.assertIn("Symulacja", result["note"])
        self.assertNotIn("artifacts", result)
        self.assertFalse((ROOT / "runs" / run["id"]).exists())

    def test_run_stored_before_artifacts(self):
        run = execute(wf("brief", "output"))
        del main.RUNS[run["id"]]["steps"]["n1"]["result"]["artifacts"]
        self.assertEqual(client.get(f"/api/runs/{run['id']}/artifacts/n1").text, "AI Studio")


class MediaTests(unittest.TestCase):
    def leftovers(self):
        return list((ROOT / "media").glob("*.part"))

    def test_rejects_unsafe_files(self):
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
        for name, content, code in (("a.svg", b"<svg/>", 415), ("a.exe", b"MZ", 415), ("", png, 415),
                                    ("a.m3u8", b"#EXTM3U", 415), ("a.mp4", b"#EXTM3U\nfile:///c:/x", 422),
                                    ("a.jpg", png, 422), ("a.png", b"", 422)):
            with self.subTest(name=name):
                self.assertEqual(upload(content, name).status_code, code)
        self.assertEqual(self.leftovers(), [])
        with patch.dict(media.LIMITS, image=16):
            self.assertEqual(upload(png, "a.png").status_code, 413)
            self.assertEqual(upload(iter([png[:10], png[10:]]), "a.png").status_code, 413)
        self.assertEqual(self.leftovers(), [])

    def test_upload_requires_local_origin_and_binary_body(self):
        self.assertEqual(upload(b"x", "a.png", Origin="https://example.com").status_code, 403)
        self.assertEqual(upload(b"x", "a.png", **{"Content-Type": "text/plain"}).status_code, 415)
        self.assertEqual(client.post("/api/workflows", content=b"{}",
                                     headers={"Content-Type": "application/octet-stream"}).status_code, 415)

    def test_unknown_asset(self):
        for asset in ("0" * 32, "..%5Cstudio"):
            self.assertEqual(client.get("/api/media/" + asset).status_code, 404)
        data = {"name": "x", "edges": [], "nodes": [{"id": "m", "data": {"kind": "media"}}]}
        run = execute(data)
        self.assertEqual(run["status"], "failed")
        self.assertIn("Zaimportuj plik", run["error"])
        data["nodes"][0]["data"].update(asset="../../x", assetType="image")
        self.assertEqual(client.post("/api/validate", json=data).status_code, 422)

    def test_reference_outside_data_is_refused(self):
        run = execute(wf("brief", "output"))
        item = main.RUNS[run["id"]]["steps"]["n1"]["result"]["artifacts"][0]
        for path in ("studio.sqlite", "../x.txt", "runs/../studio.sqlite", "C:/Windows/win.ini"):
            item["path"] = path
            self.assertEqual(client.get(item["url"]).status_code, 404, path)

    @unittest.skipUnless(FFMPEG, "FFmpeg unavailable")
    def test_corrupt_file(self):
        self.assertEqual(upload(b"\x89PNG\r\n\x1a\n" + b"0" * 64, "a.png").status_code, 422)
        self.assertEqual(self.leftovers(), [])

    @unittest.skipUnless(FFMPEG, "FFmpeg unavailable")
    def test_import_and_download(self):
        image = sample("i.png", "-f", "lavfi", "-i", "color=s=32x16", "-frames:v", "1")
        audio = sample("a.mp3", "-f", "lavfi", "-i", "sine=d=1")
        for name, content, kind in (("..%2F..%2FZdj%C4%99cie.PNG", image, "image"), ("a.mp3", audio, "audio"),
                                    ("k.mp4", clip(), "video")):
            with self.subTest(name=name):
                response = upload(content, name)
                self.assertEqual(response.status_code, 201, response.text)
                record = response.json()
                self.assertEqual(record["type"], kind)
                self.assertTrue(re.fullmatch("[0-9a-f]{32}", record["asset"]))
                self.assertNotIn("/", record["name"])
                self.assertEqual(client.get("/api/media/" + record["asset"]).content, content)
                run = execute({"name": "x", "edges": [], "nodes": [{"id": "m", "data": media_block(record)}]})
                self.assertEqual(run["status"], "done", run.get("error"))
                item = run["steps"]["m"]["result"]["artifacts"][0]
                self.assertEqual((item["type"], item["path"].split("/")[0]), (kind, "media"))
                self.assertEqual(client.get(item["url"]).content, content)
                mismatch = dict(media_block(record), assetType="audio" if kind != "audio" else "image")
                run = execute({"name": "x", "edges": [], "nodes": [{"id": "m", "data": mismatch}]})
                self.assertEqual(run["status"], "failed")

    @unittest.skipUnless(FFMPEG, "FFmpeg unavailable")
    def test_imported_clip_passes_approval_into_montage(self):
        record = upload(clip(), "k.mp4").json()
        data = wf("brief", "approval", "video", "edit")
        data["nodes"][0]["data"] = media_block(record)
        data["edges"] = [{"source": "n0", "target": "n1"}, {"source": "n2", "target": "n3"},
                         {"source": "n1", "target": "n3", "sourceHandle": "any", "targetHandle": "video"}]
        run = execute(data)
        self.assertEqual(run["status"], "waiting", run.get("error"))
        self.assertEqual(run["steps"]["n1"]["result"]["artifacts"][0]["type"], "video")
        client.post(f"/api/runs/{run['id']}/decision", json={"approve": True})
        run = wait_for(run["id"], timeout=60)
        self.assertEqual(run["status"], "done", run.get("error"))
        item = run["steps"]["n3"]["result"]["artifacts"][0]
        self.assertAlmostEqual(float(item["metadata"]["format"]["duration"]), 2, delta=0.2)

    @unittest.skipUnless(FFMPEG, "FFmpeg unavailable")
    def test_transcription_exposes_subtitles(self):
        """Whisper itself is mocked; only the artifact handling is exercised."""
        record = upload(sample("m.wav", "-f", "lavfi", "-i", "sine=d=1"), "m.wav").json()
        data = wf("brief", "transcribe")
        data["nodes"][0]["data"] = media_block(record)

        def whisper(args, folder, **_):
            stem = Path(args[1]).stem
            (folder / f"{stem}.txt").write_text("Dzień dobry", encoding="utf-8")
            (folder / f"{stem}.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nDzień dobry\n", encoding="utf-8")

        home = ROOT / "home"
        (home / ".cache/whisper").mkdir(parents=True)
        (home / ".cache/whisper/base.pt").touch()
        with (patch.object(main, "resolve_tool", return_value="whisper"), patch.object(main.Path, "home", return_value=home),
              patch.object(main, "subprocess_checked", side_effect=whisper)):
            run = execute(data)
        self.assertEqual(run["status"], "done", run.get("error"))
        items = run["steps"]["n1"]["result"]["artifacts"]
        self.assertEqual([a["type"] for a in items], ["text", "subtitles"])
        self.assertIn("-->", client.get(items[1]["url"]).text)


if __name__ == "__main__":
    unittest.main()
