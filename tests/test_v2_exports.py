import json
import math
import unittest
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parent.parent / "web" / "models"


class TestV2Exports(unittest.TestCase):
    def test_v2_exports_integrity(self):
        report_path = MODELS_DIR / "metrics_report.json"
        if not report_path.exists():
            self.skipTest("metrics_report.json not found")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("pipeline_version") != "v2.1_multimodal":
            self.skipTest("v2.1_multimodal report not generated yet")

        # 1. Single-file ONNX encoder (< 6 MB, parity < 1e-4, no external .data sidecar)
        enc = report["onnx_encoder"]
        self.assertTrue(enc["single_file"])
        self.assertLess(enc["size_mb"], 6.0)
        self.assertLess(enc["parity_max_abs_diff"], 1e-4)
        self.assertTrue((MODELS_DIR / "mobilenetv3_embed.onnx").exists())
        self.assertFalse((MODELS_DIR / "mobilenetv3_embed.onnx.data").exists())

        # 2. Pawpularity heads + exact monotonic 101-point OOF quantiles
        heads = json.loads((MODELS_DIR / "pawpularity_heads.json").read_text(encoding="utf-8"))
        q = heads["reference_distribution"]["oof_quantiles"]
        self.assertEqual(len(q), 101)
        for a, b in zip(q, q[1:]):
            self.assertLessEqual(a, b)
            self.assertTrue(math.isfinite(a) and math.isfinite(b))

        # 3. Multimodal AdoptionSpeed ablations + browser slow_risk_model
        ablations = report["adoption_speed"]["ablations"]
        for key in ("baseline", "tab_text_lr", "tab_text_lgb", "image_only_lr", "image_only_lgb", "multimodal_lr", "multimodal_lgb"):
            self.assertIn(key, ablations)
            for metric_val in ablations[key].values():
                self.assertTrue(math.isfinite(metric_val))

        adopt = json.loads((MODELS_DIR / "adoption_model.json").read_text(encoding="utf-8"))
        mm = adopt["slow_risk_model"]
        self.assertEqual(len(mm["visual_cols"]), 8)
        self.assertEqual(len(mm["visual_mean"]), 8)
        self.assertEqual(len(mm["visual_scale"]), 8)
        expected_len = len(adopt["num_cols"]) + sum(len(c) for c in adopt["cat_categories"]) + 8
        self.assertEqual(len(mm["coef"]), expected_len)


if __name__ == "__main__":
    unittest.main()
