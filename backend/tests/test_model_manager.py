import json
import unittest
from unittest.mock import Mock, patch

from backend import comfyui, model_manager
from test_comfyui import MockAPI
from test_workflow import client

BASE = "sd_xl_base_1.0.safetensors"
TURBO = "sd_xl_turbo_1.0_fp16.safetensors"
GIB = model_manager.GIB


def status(models=(), *, memory=12):
    return dict(connected=True, models=list(models), samplers=["euler"], devices=[
        dict(type="cpu", freeBytes=64*GIB),
        dict(type="cuda", freeBytes=memory*GIB),
        dict(type="cuda", freeBytes=4*GIB),
    ])


class ModelManagerTests(unittest.TestCase):
    def test_inventory_all_folders_and_legacy_alias(self):
        class InventoryAPI(MockAPI):
            def request(self, method, path, body=None, **options):
                if path.startswith("/models/"):
                    if path=="/models/diffusion_models":
                        raise comfyui.ComfyError("Old server",404)
                    names = {
                        "checkpoints":[BASE],
                        "unet":["wan2.1_t2v_1.3B_fp16.safetensors"],
                        "vae":["wan_2.1_vae.safetensors"],
                        "text_encoders":["umt5_xxl_fp8_e4m3fn_scaled.safetensors"],
                        "loras":["style.safetensors"],
                        "clip_vision":[],
                    }
                    self.calls.append((method,path,body))
                    return json.dumps(names[path.split("/")[-1]]).encode()
                if path=="/object_info/CheckpointLoaderSimple":
                    return json.dumps({"CheckpointLoaderSimple":{"input":{"required":{"ckpt_name":[[BASE],{}]}}}}).encode()
                return super().request(method,path,body,**options)

        api = InventoryAPI()
        with patch.object(comfyui.Client,"request",side_effect=api.request):
            response = client.get("/api/model-manager")
        self.assertEqual(response.status_code,200)
        report = response.json()
        self.assertEqual(report["inventory"]["loras"],["style.safetensors"])
        self.assertEqual(set(report["inventory"]),set(model_manager.FOLDERS))
        self.assertIn(("GET","/models/unet",None),api.calls)
        self.assertTrue(all(method=="GET" for method,_,_ in api.calls))
        video = next(row for row in report["registry"] if row["task"]=="text_to_video")
        self.assertEqual(video["presence"],"installed")
        self.assertEqual(video["compatibility"],"incompatible")
        self.assertTrue(all(item["presence"]=="installed" for item in video["dependencies"]))
        self.assertIsNone(video["recommendation"])

    def test_recommendations_use_free_vram_and_preserve_unverified_options(self):
        data = status(("custom.safetensors",BASE,TURBO),memory=9)
        self.assertEqual(model_manager.available_vram(data),9*GIB)
        options = model_manager.checkpoint_options(data)
        self.assertEqual(options[0]["value"],TURBO)
        self.assertEqual(options[0]["profile"]["cfg"],1)
        self.assertFalse(next(option for option in options if option["value"]==BASE)["recommended"])
        self.assertEqual(next(option for option in options if option["value"]=="custom.safetensors")["compatibility"],"unverified")
        self.assertEqual(model_manager.available_vram({"devices":[{"type":"cpu","freeBytes":128*GIB}]}),None)

    def test_missing_and_incompatible_are_separate(self):
        data = status(memory=12)
        server = Mock()
        server.model_files.side_effect = lambda folder: [BASE] if folder=="checkpoints" else []
        report = model_manager.report(data,server)
        models = {row["filename"]:row for row in report["registry"]}
        self.assertEqual(models[BASE]["presence"],"installed")
        self.assertEqual(models[BASE]["compatibility"],"incompatible")
        self.assertEqual(models[TURBO]["presence"],"missing")
        self.assertEqual(models[TURBO]["recommendation"],"missing")

    def test_offline_inventory_is_unknown_and_no_recommendations(self):
        server = Mock()
        report = model_manager.report({"connected":False,"models":[],"devices":[]},server)
        server.model_files.assert_not_called()
        self.assertTrue(all(files is None for files in report["inventory"].values()))
        self.assertTrue(all(model["presence"]=="unverified" and model["recommendation"] is None
                            for model in report["registry"]))

    def test_missing_folder_endpoint_keeps_older_checkpoint_loader_choices(self):
        server = Mock()
        server.model_files.side_effect = comfyui.ComfyError("Unavailable",404)
        report = model_manager.report(status(("nested/"+BASE,),memory=10),server)
        self.assertEqual(report["inventory"]["checkpoints"],["nested/"+BASE])
        self.assertIsNone(report["inventory"]["text_encoders"])
        self.assertEqual(report["registry"][0]["recommendation"],"installed")
