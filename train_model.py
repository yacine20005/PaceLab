#!/usr/bin/env python3
"""Fit a first PySpark regressor on training races; never read the test split."""

import argparse
import json
import os
from pathlib import Path
import sys

from pyspark.ml import Pipeline
from pyspark.ml.feature import Imputer, VectorAssembler
from pyspark.ml.regression import GBTRegressor
from pyspark.sql import SparkSession, functions as F


ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "data/processed/supervised_expanded"
MODEL_OUTPUT = ROOT / "models/next_lap_delta_gbt_expanded"
METRICS_OUTPUT = ROOT / "models/next_lap_delta_gbt_expanded_metrics.json"
INPUT_FEATURES = [
    "feature_lap_number",
    "feature_last_lap_duration",
    "feature_air_temperature",
    "feature_track_temperature",
    "feature_rainfall",
    "feature_humidity",
    "feature_wind_speed",
    "feature_weather_age_seconds",
]
IMPUTED_FEATURES = [f"{name}_imputed" for name in INPUT_FEATURES]
LABEL = "target_lap_duration"
DELTA_LABEL = "_target_lap_delta"


def metrics(frame, prediction):
    """Compute validation error metrics for a prediction column.

    Args:
        frame: Spark DataFrame containing the target and prediction columns.
        prediction: Name of the column holding predicted lap times in seconds.

    Returns:
        A dictionary containing the row count, MAE and RMSE in seconds.
        Spark averages ignore null errors, while the count includes every row.

    Side effects:
        Runs a Spark aggregation to collect the metrics.
    """
    scored = frame.withColumn("_absolute_error", F.abs(F.col(LABEL) - F.col(prediction)))
    row = scored.agg(
        F.count("*").alias("n"),
        F.avg("_absolute_error").alias("mae_seconds"),
        F.sqrt(F.avg(F.pow(F.col(LABEL) - F.col(prediction), 2))).alias("rmse_seconds"),
    ).first()
    return {key: row[key] for key in ("n", "mae_seconds", "rmse_seconds")}


def paths_overlap(first, second):
    """Check whether two resolved paths are equal or nested.

    Args:
        first: First resolved pathlib.Path.
        second: Second resolved pathlib.Path.

    Returns:
        True when either path is the other path or its ancestor.
    """
    return first == second or first in second.parents or second in first.parents


def run(spark, dataset_path, model_path, metrics_path):
    """Train on eligible laps and evaluate against the last-lap baseline.

    Only the train and validation partitions are read. The model predicts the
    change from the previous lap time, not the next lap time directly.

    Args:
        spark: Active SparkSession.
        dataset_path: Root of the partitioned supervised Parquet dataset.
        model_path: Destination directory for the fitted Spark pipeline.
        metrics_path: Destination JSON file for the evaluation report.

    Returns:
        A dictionary describing the data, model and validation metrics.

    Raises:
        FileExistsError: If either output already exists.
        FileNotFoundError: If a required partition is missing.
        ValueError: If paths overlap, columns are missing or a split is empty.

    Side effects:
        Runs Spark jobs and writes the model and metrics; an interrupted write
        can leave partial output that must be removed before retrying.
    """
    dataset_path, model_path, metrics_path = (
        dataset_path.resolve(), model_path.resolve(), metrics_path.resolve()
    )
    if model_path.exists() or metrics_path.exists():
        raise FileExistsError("model output or metrics report already exists")
    if paths_overlap(dataset_path, model_path) or paths_overlap(dataset_path, metrics_path):
        raise ValueError("outputs must not overlap the dataset")
    if paths_overlap(model_path, metrics_path):
        raise ValueError("model output and metrics report must be separate")

    splits = {}
    for split in ("train", "validation"):
        partition = dataset_path / f"split={split}"
        if not partition.is_dir():
            raise FileNotFoundError(f"missing partition: {partition}")
        frame = spark.read.parquet(str(partition)).filter(F.col("eligible"))
        missing = (set(INPUT_FEATURES) | {LABEL, "eligible", "session_key"}) - set(frame.columns)
        if missing:
            raise ValueError(f"{partition}: missing columns {sorted(missing)}")
        splits[split] = frame

    train, validation = splits["train"], splits["validation"]
    if not train.limit(1).count() or not validation.limit(1).count():
        raise ValueError("train and validation partitions must not be empty")

    imputer = Imputer(
        inputCols=INPUT_FEATURES,
        outputCols=IMPUTED_FEATURES,
        strategy="median",
    )
    assembler = VectorAssembler(inputCols=IMPUTED_FEATURES, outputCol="features")
    train = train.withColumn(
        DELTA_LABEL, F.col(LABEL) - F.col("feature_last_lap_duration")
    )
    regressor = GBTRegressor(
        featuresCol="features",
        labelCol=DELTA_LABEL,
        predictionCol="_predicted_delta",
        maxDepth=3,
        maxIter=40,
        stepSize=0.05,
        seed=42,
    )
    pipeline = Pipeline(stages=[imputer, assembler, regressor])
    model = pipeline.fit(train)
    predictions = (model.transform(validation)
                   .withColumn("prediction", F.col("feature_last_lap_duration") +
                               F.col("_predicted_delta"))
                   .withColumn("_last_lap_prediction",
                               F.col("feature_last_lap_duration")))

    validation_metrics = {
        "gbt": metrics(predictions, "prediction"),
        "last_lap_baseline": metrics(predictions, "_last_lap_prediction"),
        "per_race": {},
    }
    for row in predictions.groupBy("session_key").count().orderBy("session_key").collect():
        race = predictions.filter(F.col("session_key") == row.session_key)
        validation_metrics["per_race"][str(row.session_key)] = {
            "gbt": metrics(race, "prediction"),
            "last_lap_baseline": metrics(race, "_last_lap_prediction"),
        }

    result = {
        "data": {
            "train_sessions": sorted(row.session_key for row in
                                     train.select("session_key").distinct().collect()),
            "validation_sessions": sorted(row.session_key for row in
                                          validation.select("session_key").distinct().collect()),
            "test_partition_loaded": False,
            "train_rows": train.count(),
            "validation_rows": validation.count(),
        },
        "features": INPUT_FEATURES,
        "model": {
            "type": "PySpark GBTRegressor",
            "maxDepth": 3,
            "maxIter": 40,
            "stepSize": 0.05,
            "seed": 42,
            "label": "next_lap_duration - last_lap_duration",
        },
        "validation": validation_metrics,
        "interpretation": (
            "Validation uses Monza, a circuit absent from training. "
            "Do not evaluate the test split until the model is fixed."
        ),
    }
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model.write().save(str(model_path))
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
    return result


def main(argv=None):
    """Run model training from the command line using local Spark.

    Args:
        argv: Argument strings without the program name, or None for sys.argv.

    Returns:
        Exit status 0 on success or 1 for a handled file or validation error.
        Argument parsing errors raise SystemExit.

    Side effects:
        Sets TMPDIR, creates a temporary directory, starts and stops Spark, writes
        model outputs, and prints the report or an error.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--model-output", type=Path, default=MODEL_OUTPUT)
    parser.add_argument("--metrics-output", type=Path, default=METRICS_OUTPUT)
    args = parser.parse_args(argv)
    local = ROOT / ".local/spark-tmp"
    local.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(local)
    spark = None
    try:
        spark = (SparkSession.builder.master("local[2]").appName("f1-pitwall-baseline")
                 .config("spark.local.dir", str(local))
                 .config("spark.sql.session.timeZone", "UTC")
                 .config("spark.sql.shuffle.partitions", "4").getOrCreate())
        spark.sparkContext.setLogLevel("ERROR")
        result = run(spark, args.dataset, args.model_output, args.metrics_output)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        if spark:
            spark.stop()


if __name__ == "__main__":
    sys.exit(main())
