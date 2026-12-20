import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ml.train_rescueready import PAWPULARITY_FLAGS, run_pipeline


class TestRescueReadyPipeline(unittest.TestCase):
    def test_synthetic_smoke_pipeline_and_exports(self):
        with tempfile.TemporaryDirectory() as td:
            export_dir = Path(td)
            report = run_pipeline(data_dir=None, export_dir=export_dir, synthetic_smoke=True, skip_onnx=True)
            self.assertEqual(report["mode"], "synthetic_smoke")
            self.assertEqual(report["estimated_cost_per_1k_active_users_usd"]["server_inference"], 0.0)
            self.assertIn("ridge_rmse", report["pawpularity"])
            self.assertIn("lightgbm_tfidf", report["adoption_speed"])
            self.assertGreater(report["pawpularity"]["rmse_improvement_vs_baseline"], 0.0)

            heads = json.loads((export_dir / "pawpularity_heads.json").read_text(encoding="utf-8"))
            self.assertEqual(len(heads["pawpularity_ridge"]["coef"]), 576)
            self.assertGreaterEqual(len(heads["composition_heads"]), len(PAWPULARITY_FLAGS) - 2)

            adopt = json.loads((export_dir / "adoption_model.json").read_text(encoding="utf-8"))
            self.assertEqual(adopt["classes"], [0, 1, 2, 3, 4])
            self.assertEqual(len(adopt["coef"]), 5)

    def test_single_file_onnx_export_and_parity(self):
        with tempfile.TemporaryDirectory() as td:
            export_dir = Path(td)
            report = run_pipeline(data_dir=None, export_dir=export_dir, synthetic_smoke=True, skip_onnx=False)
            enc = report["onnx_encoder"]
            self.assertTrue(enc["single_file"])
            self.assertTrue((export_dir / "mobilenetv3_embed.onnx").exists())
            self.assertFalse((export_dir / "mobilenetv3_embed.onnx.data").exists())
            self.assertLess(enc["parity_max_abs_diff"], 1e-4)


if __name__ == "__main__":
    unittest.main()
