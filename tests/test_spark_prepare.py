import json
import io
from contextlib import redirect_stderr
import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch
from uuid import uuid4

from pyspark.sql import SparkSession

from spark_prepare import load_inputs, main, prepare, run, source_file
from train_model import metrics as model_metrics, paths_overlap


ROOT = Path(__file__).resolve().parents[1]


class SparkPreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Start a local Spark session in a dedicated temporary directory."""
        cls.local = ROOT / ".local" / f"spark-test-{uuid4().hex}"
        cls.local.mkdir(parents=True)
        os.environ["TMPDIR"] = str(cls.local)
        os.environ["JAVA_TOOL_OPTIONS"] = (os.environ.get("JAVA_TOOL_OPTIONS", "") +
                                          f" -Djava.io.tmpdir={cls.local}").strip()
        cls.spark = (SparkSession.builder.master("local[2]").appName("f1-pitwall-tests")
                     .config("spark.local.dir", str(cls.local))
                     .config("spark.sql.session.timeZone", "UTC")
                     .config("spark.sql.shuffle.partitions", "2").getOrCreate())
        cls.spark.sparkContext.setLogLevel("ERROR")

    @classmethod
    def tearDownClass(cls):
        """Stop Spark and remove this test class's temporary directory."""
        cls.spark.stop()
        shutil.rmtree(cls.local)

    def setUp(self):
        """Create a small set of raw lap, stint and weather records."""
        self.root = self.local / uuid4().hex
        self.root.mkdir()
        self.raw = self.root / "raw"
        self.write("laps", [
            {"session_key": 10, "driver_number": 1, "lap_number": 1,
             "date_start": "2026-03-29T05:00:00Z", "lap_duration": 60},
            {"session_key": 10, "driver_number": 1, "lap_number": 2,
             "date_start": "2026-03-29T05:01:00Z", "lap_duration": 60},
            {"session_key": 10, "driver_number": 1, "lap_number": 3,
             "date_start": None, "lap_duration": None},
            {"session_key": 10, "driver_number": 1, "lap_number": 4,
             "date_start": "2026-03-29T04:58:00Z", "lap_duration": 60},
        ])
        self.write("stints", [{"session_key": 10, "driver_number": 1,
                               "stint_number": 1, "lap_start": 1, "lap_end": 2,
                               "compound": "MEDIUM", "tyre_age_at_start": 3}])
        self.write("weather", [
            {"session_key": 10, "date": "2026-03-29T05:01:00Z", "track_temperature": 30},
            {"session_key": 10, "date": "2026-03-29T05:01:30Z", "track_temperature": 31},
            {"session_key": 10, "date": "2026-03-29T05:03:00Z", "track_temperature": 99},
            {"session_key": 10, "date": None, "track_temperature": 100},
        ], "all.json")

    def tearDown(self):
        """Remove the current test's input and output files."""
        shutil.rmtree(self.root)

    def write(self, endpoint, records, name="driver_1.json"):
        """Write raw fixture records for one endpoint.

        Args:
            endpoint: Endpoint directory under the test session.
            records: JSON-serializable fixture records.
            name: Destination filename within the endpoint directory.

        Returns:
            The pathlib.Path of the written fixture file.

        Side effects:
            Creates the endpoint directory and writes the JSON file.
        """
        path = self.raw / "session_10" / endpoint / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(records), encoding="utf-8")
        return path

    def test_pipeline_causal_missing_and_parquet(self):
        """Check causal weather selection, missing data and Parquet output."""
        output = self.root / "output"
        report = run(self.spark, self.raw, output, 10, 1)
        rows = {r.lap_number: r.asDict() for r in self.spark.read.parquet(str(output)).collect()}
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1]["track_temperature"], 30)
        self.assertEqual(rows[2]["track_temperature"], 31)
        self.assertIsNone(rows[3]["weather_time"])
        self.assertIsNone(rows[3]["stint_number"])
        self.assertIsNone(rows[4]["weather_time"])
        self.assertEqual(rows[1]["tyre_age_at_lap_start"], 3)
        self.assertEqual(rows[2]["tyre_age_at_lap_start"], 4)
        self.assertNotIn("lap_end", rows[1])
        self.assertNotIn("lap_start", rows[1])
        self.assertEqual(report["qualite"]["sans_observation_time"], 1)
        self.assertEqual(report["qualite"]["sans_stint_number"], 2)
        self.assertEqual(report["qualite"]["sans_weather_time"], 2)
        self.assertEqual(report["qualite"]["weather_dates_invalides"], 1)
        with self.assertRaises(FileExistsError):
            run(self.spark, self.raw, output, 10, 1)

    def test_empty_initial_stint_is_counted_and_does_not_match_laps(self):
        """Accept a zero-lap initial stint only when a later stint starts at lap one."""
        self.write("stints", [
            {"session_key": 10, "driver_number": "01", "stint_number": 1,
             "lap_start": 1, "lap_end": 0, "compound": "INTERMEDIATE", "tyre_age_at_start": 0},
            {"session_key": 10, "driver_number": 1, "stint_number": 2,
             "lap_start": 1, "lap_end": 2, "compound": "MEDIUM", "tyre_age_at_start": 0},
        ])
        output = self.root / "output"
        report = run(self.spark, self.raw, output, 10, 1)
        rows = {r.lap_number: r.asDict() for r in self.spark.read.parquet(str(output)).collect()}
        self.assertEqual(report["qualite"]["empty_initial_stints"], 1)
        self.assertEqual(rows[1]["stint_number"], 2)
        self.assertEqual(rows[1]["compound"], "MEDIUM")

    def test_empty_initial_stint_without_successor_is_rejected(self):
        """Do not interpret an unsupported zero endpoint as an empty stint."""
        self.write("stints", [
            {"session_key": 10, "driver_number": 1, "stint_number": 1,
             "lap_start": 1, "lap_end": 0, "compound": "INTERMEDIATE", "tyre_age_at_start": 0},
        ])
        with self.assertRaisesRegex(ValueError, "empty initial stint"):
            run(self.spark, self.raw, self.root / "output", 10, 1)

    def test_model_metrics_report_mae_rmse_and_count(self):
        """Check model error metrics against known prediction errors."""
        frame = self.spark.createDataFrame(
            [(100.0, 101.0), (102.0, 100.0)],
            ["target_lap_duration", "prediction"],
        )
        result = model_metrics(frame, "prediction")
        self.assertEqual(result["n"], 2)
        self.assertAlmostEqual(result["mae_seconds"], 1.5)
        self.assertAlmostEqual(result["rmse_seconds"], (2.5) ** 0.5)

    def test_model_output_paths_cannot_overlap(self):
        """Detect nested paths while accepting separate output paths."""
        self.assertTrue(paths_overlap(self.root, self.root / "metrics.json"))
        self.assertFalse(paths_overlap(self.root / "data", self.root / "models"))

    def test_ambiguity_and_all_selection(self):
        """Reject ambiguous sources and select a unique available input."""
        lap_path = self.raw / "session_10/laps/driver_1.json"
        all_path = self.write("laps", json.loads(lap_path.read_text()), "all.json")
        with self.assertRaisesRegex(ValueError, "ambiguous sources"):
            source_file(self.raw, 10, "laps", 1)
        with self.assertRaisesRegex(ValueError, "coexist"):
            source_file(self.raw, 10, "laps", None)
        lap_path.unlink()
        self.assertEqual(source_file(self.raw, 10, "laps", 1), all_path)
        self.assertEqual(load_inputs(self.spark, self.raw, 10, 1)[0]["laps"].count(), 4)

    def test_duplicates_and_overlaps_rejected(self):
        """Reject duplicate laps, overlapping stints and duplicate weather dates."""
        lap_path = self.raw / "session_10/laps/driver_1.json"
        laps = json.loads(lap_path.read_text())
        self.write("laps", laps + [laps[0]])
        inputs, _ = load_inputs(self.spark, self.raw, 10, 1)
        with self.assertRaisesRegex(ValueError, "duplicate lap key"):
            prepare(**inputs)
        self.write("laps", laps)
        self.write("stints", [
            {"session_key": 10, "driver_number": 1, "stint_number": 1, "lap_start": 1, "lap_end": 2},
            {"session_key": 10, "driver_number": 1, "stint_number": 2, "lap_start": 2, "lap_end": 4},
        ])
        inputs, _ = load_inputs(self.spark, self.raw, 10, 1)
        with self.assertRaisesRegex(ValueError, "overlapping intervals"):
            prepare(**inputs)
        self.write("stints", [
            {"session_key": 10, "driver_number": 1, "stint_number": "1", "lap_start": 1, "lap_end": 2},
            {"session_key": 10, "driver_number": 1, "stint_number": "01", "lap_start": 3, "lap_end": 4},
        ])
        inputs, _ = load_inputs(self.spark, self.raw, 10, 1)
        with self.assertRaisesRegex(ValueError, "duplicate stint number"):
            prepare(**inputs)
        self.write("stints", [])
        self.write("weather", [{"session_key": 10, "date": "2026-03-29T05:00:00Z"}] * 2, "all.json")
        inputs, _ = load_inputs(self.spark, self.raw, 10, 1)
        with self.assertRaisesRegex(ValueError, "duplicate timestamp"):
            prepare(**inputs)

    def test_explicit_all_ignores_driver_files_without_combining(self):
        """Read only all-driver files when the all source is selected."""
        lap_path = self.raw / "session_10/laps/driver_1.json"
        selected = json.loads(lap_path.read_text())[:1]
        self.write("laps", selected + [{**selected[0], "driver_number": 2}], "all.json")
        self.write("stints", [], "all.json")
        self.assertEqual(source_file(self.raw, 10, "laps", None, source="all").name, "all.json")
        output = self.root / "all-selected"
        report = run(self.spark, self.raw, output, 10, 1, source="all")
        self.assertEqual(report["qualite"]["tours"], 1)
        self.assertTrue(all(path.endswith("all.json") for path in report["sources"].values()))
        self.assertEqual(self.spark.read.parquet(str(output)).count(), 1)
        self.assertTrue(lap_path.exists())
        (self.raw / "session_10/laps/all.json").unlink()
        with self.assertRaises(FileNotFoundError):
            source_file(self.raw, 10, "laps", 1, source="all")

    def test_invalid_key_and_optional_weather(self):
        """Reject invalid lap keys and accept absent weather as missing data."""
        self.write("laps", [{"session_key": 10, "driver_number": 1, "lap_number": None}])
        inputs, _ = load_inputs(self.spark, self.raw, 10, 1)
        with self.assertRaisesRegex(ValueError, "invalid lap_number"):
            prepare(**inputs)
        self.write("laps", [{"session_key": 11, "driver_number": 1, "lap_number": 1}])
        with self.assertRaisesRegex(ValueError, "incorrect session"):
            load_inputs(self.spark, self.raw, 10, 1)
        self.write("laps", [{"session_key": 10, "driver_number": 1, "lap_number": 1,
                             "date_start": "2026-03-29T05:00:00Z", "lap_duration": -1}])
        (self.raw / "session_10/weather/all.json").unlink()
        inputs, _ = load_inputs(self.spark, self.raw, 10, 1)
        frame, report = prepare(**inputs)
        row = frame.first()
        self.assertIsNone(row.lap_duration)
        self.assertIsNone(row.observation_time)
        self.assertIsNone(row.weather_time)
        self.assertEqual(report["sans_lap_duration"], 1)


class CliErrorTests(unittest.TestCase):
    def test_expected_error_is_reported_but_programming_error_propagates(self):
        """Report expected CLI errors without swallowing programming errors."""
        for error in (ValueError("ambiguous source"), FileNotFoundError("missing source")):
            with self.subTest(error=error), patch("spark_prepare.SparkSession") as session:
                session.builder.master.return_value.appName.return_value.config.return_value.config.return_value.config.return_value.getOrCreate.side_effect = error
                with redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(main(["--session", "10", "--source", "all"]), 1)
                self.assertIn(f"Error: {error}", stderr.getvalue())
        with patch("spark_prepare.SparkSession") as session:
            session.builder.master.side_effect = TypeError("bug")
            with self.assertRaisesRegex(TypeError, "bug"):
                main(["--session", "10"])


if __name__ == "__main__":
    unittest.main()
