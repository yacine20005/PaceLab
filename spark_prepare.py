#!/usr/bin/env python3
"""Prepare local OpenF1 laps without creating a prediction target."""

import argparse
import json
import os
from pathlib import Path
import sys

from pyspark.sql import SparkSession, Window, functions as F, types as T


ROOT = Path(__file__).resolve().parent
FIELDS = {
    "laps": ("session_key", "driver_number", "lap_number", "date_start", "lap_duration", "is_pit_out_lap"),
    "stints": ("session_key", "driver_number", "stint_number", "lap_start", "lap_end", "compound", "tyre_age_at_start"),
    "weather": ("session_key", "date", "air_temperature", "track_temperature", "humidity", "pressure", "rainfall", "wind_speed", "wind_direction"),
}
WEATHER_VALUES = FIELDS["weather"][2:]


def source_file(raw, session, endpoint, driver, required=True, source="auto"):
    """Select one raw endpoint file without combining overlapping sources.

    Args:
        raw: Root directory of raw session data.
        session: OpenF1 session key.
        endpoint: Endpoint directory name.
        driver: Optional driver number; None selects the all-driver file.
        required: Whether a missing file is an error.
        source: ``auto`` selects an unambiguous file; ``all`` selects all.json.

    Returns:
        The selected pathlib.Path, or None when an optional source is absent.

    Raises:
        ValueError: If the source mode is invalid or the choice is ambiguous.
        FileNotFoundError: If the selected required file is absent.
    """
    if source not in ("auto", "all"):
        raise ValueError(f"invalid source selection: {source}")
    directory = raw / f"session_{session}" / endpoint
    all_file = directory / "all.json"
    driver_file = directory / f"driver_{driver}.json" if driver is not None and endpoint != "weather" else None
    if source == "auto" and driver_file and all_file.exists() and driver_file.exists():
        raise ValueError(f"{endpoint}: ambiguous sources: {all_file} and {driver_file}")
    if source == "auto" and driver is None and endpoint != "weather" and all_file.exists() and list(directory.glob("driver_*.json")):
        raise ValueError(f"{endpoint}: all.json and driver files coexist; select a driver or resolve the ambiguity")
    selected = driver_file if source == "auto" and driver_file and driver_file.exists() else all_file
    if not selected.is_file():
        if required:
            raise FileNotFoundError(f"missing source: {selected}")
        return None
    return selected


def read_endpoint(spark, path, endpoint):
    """Validate an endpoint JSON array and read selected fields into Spark.

    Args:
        spark: Active SparkSession.
        path: JSON path, or None to create an empty DataFrame.
        endpoint: Key in FIELDS defining the selected schema.

    Returns:
        A Spark DataFrame whose selected fields are strings or null.

    Raises:
        ValueError: If the JSON is unreadable, invalid or not a list of objects.

    Side effects:
        Reads the file locally for validation and again through Spark.
    """
    schema = T.StructType([T.StructField(name, T.StringType()) for name in FIELDS[endpoint]])
    if path is None:
        return spark.createDataFrame([], schema)

    def reject_constant(value):
        """Raise ValueError for a non-standard JSON constant.

        Args:
            value: The constant supplied by the JSON parser.
        """
        raise ValueError(f"invalid JSON constant: {value}")

    try:
        with path.open(encoding="utf-8") as file:
            records = json.load(file, parse_constant=reject_constant)
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"{path}: unreadable or invalid JSON: {exc}") from exc
    if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
        raise ValueError(f"{path}: expected a list of objects")
    # Spark retains absent fields as null, including for an empty list.
    return spark.read.schema(schema).option("multiLine", True).json(str(path))


def positive_integer(name):
    """Build a Spark predicate for positive, 32-bit integer text.

    Args:
        name: Name of the column to validate.

    Returns:
        A Spark Column expression; null input produces a null predicate.
    """
    value = F.col(name)
    return value.rlike(r"^[0-9]+$") & value.cast("long").between(1, 2147483647)


def require_empty(frame, message):
    """Raise a validation error if a Spark DataFrame contains any rows.

    Args:
        frame: DataFrame containing records that would fail validation.
        message: Error message to use when at least one row exists.

    Raises:
        ValueError: If the DataFrame is not empty.

    Side effects:
        Runs a Spark action to check for a row.
    """
    if frame.limit(1).count():
        raise ValueError(message)


def timestamp(name):
    """Build an expression parsing timestamp text with an explicit timezone.

    Args:
        name: Name of the timestamp string column.

    Returns:
        A Spark Column containing the parsed timestamp or null when the
        timezone suffix is absent or parsing fails.
    """
    value = F.col(name)
    return F.when(value.rlike(r"(Z|[+-][0-9]{2}:[0-9]{2})$"), F.to_timestamp(value))


def number(name):
    """Build an expression casting a column to a finite double.

    Args:
        name: Name of the source column.

    Returns:
        A Spark Column with non-finite or invalid values replaced by null.
    """
    value = F.col(name).cast("double")
    return F.when((F.abs(value) < float("inf")) & ~F.isnan(value), value)


def load_inputs(spark, raw, session, driver, source="auto"):
    """Read and validate the selected raw endpoint files.

    Args:
        spark: Active SparkSession.
        raw: Root directory of raw session data.
        session: Expected OpenF1 session key.
        driver: Optional driver number used to filter laps and stints.
        source: Source selection mode passed to source_file.

    Returns:
        A pair of dictionaries mapping endpoint names to DataFrames and to
        source path strings; an absent optional weather path is None.

    Raises:
        ValueError: If sources are ambiguous or contain invalid identifiers.
        FileNotFoundError: If a required source is missing.

    Side effects:
        Reads local files and runs Spark validation actions.
    """
    result = {}
    paths = {}
    for endpoint in FIELDS:
        path = source_file(raw, session, endpoint, driver, required=endpoint != "weather", source=source)
        paths[endpoint] = str(path) if path else None
        frame = read_endpoint(spark, path, endpoint)
        keys = ["session_key"] + ([] if endpoint == "weather" else ["driver_number"])
        invalid = F.lit(False)
        for key in keys:
            invalid = invalid | ~F.coalesce(positive_integer(key), F.lit(False))
        require_empty(frame.filter(invalid | (F.col("session_key").cast("long") != session)),
                      f"{endpoint}: invalid session_key or driver_number, or incorrect session")
        if path and path.name.startswith("driver_"):
            require_empty(frame.filter(F.col("driver_number").cast("long") != driver),
                          f"{endpoint}: driver differs from the one indicated by the file")
        if driver is not None and endpoint != "weather":
            frame = frame.filter(F.col("driver_number").cast("long") == driver)
        result[endpoint] = frame
    return result, paths


def prepare(laps, stints, weather):
    """Validate and join laps, stints and the latest known weather.

    Args:
        laps: Raw laps DataFrame with fields defined in FIELDS.
        stints: Raw stints DataFrame, which may be empty.
        weather: Raw weather DataFrame, which may be empty.

    Returns:
        A tuple of the prepared DataFrame and a dictionary of quality counts.
        Stint boundaries are retrospective; weather is selected at or before
        the estimated end of each lap.

    Raises:
        ValueError: If required keys are invalid, duplicated or overlapping,
            or if there are no laps.

    Side effects:
        Runs Spark actions for validation and quality counts.
    """
    for key in ("lap_number",):
        require_empty(laps.filter(~F.coalesce(positive_integer(key), F.lit(False))),
                      f"laps: invalid {key}")
    lap_keys = ["session_key", "driver_number", "lap_number"]
    laps = laps.select(
        *(F.col(k).cast("int").alias(k) for k in lap_keys),
        timestamp("date_start").alias("date_start"),
        number("lap_duration").alias("lap_duration"),
        F.when(F.lower("is_pit_out_lap") == "true", F.lit(True))
         .when(F.lower("is_pit_out_lap") == "false", F.lit(False)).alias("is_pit_out_lap"),
    )
    require_empty(laps.groupBy(*lap_keys).count().filter("count > 1"), "laps: duplicate lap key")
    if not laps.limit(1).count():
        raise ValueError("laps: no laps for the selection")
    laps = laps.withColumn("lap_duration", F.when(F.col("lap_duration") > 0, F.col("lap_duration")))
    laps = laps.withColumn("observation_time", F.expr(
        "timestamp_micros(unix_micros(date_start) + cast(round(lap_duration * 1000000) as bigint))"))

    for key in ("stint_number", "lap_start"):
        require_empty(stints.filter(~F.coalesce(positive_integer(key), F.lit(False))),
                      f"stints: invalid or missing {key}")
    stints = stints.withColumn("session_key", F.col("session_key").cast("int")) \
                   .withColumn("driver_number", F.col("driver_number").cast("int"))
    stint_keys = ["session_key", "driver_number", "stint_number"]
    require_empty(stints.groupBy(*(F.col(key).cast("int") for key in stint_keys))
                  .count().filter("count > 1"),
                  "stints: duplicate stint number")
    empty_initial = (F.col("stint_number").cast("int") == 1) & (
        F.col("lap_start").cast("int") == 1) & F.coalesce(F.col("lap_end").rlike(r"^0+$"), F.lit(False))
    empty_stints = stints.filter(empty_initial)
    successors = stints.filter(
        (F.col("stint_number").cast("int") == 2) &
        (F.col("lap_start").cast("int") == 1) &
        F.coalesce(positive_integer("lap_end"), F.lit(False))
    ).select("session_key", "driver_number")
    require_empty(empty_stints.join(successors, ["session_key", "driver_number"], "left_anti"),
                  "stints: empty initial stint has no successor starting at lap 1")
    empty_stint_count = empty_stints.count()
    stints = stints.filter(~empty_initial)
    require_empty(stints.filter(~F.coalesce(positive_integer("lap_end"), F.lit(False))),
                  "stints: invalid or missing lap_end")
    stints = stints.select(
        *(F.col(k).cast("int").alias(k) for k in ("session_key", "driver_number", "stint_number", "lap_start", "lap_end")),
        "compound", number("tyre_age_at_start").alias("tyre_age_at_start"))
    require_empty(stints.filter(F.col("lap_end") < F.col("lap_start")), "stints: reversed interval")
    order = Window.partitionBy("session_key", "driver_number").orderBy("lap_start", "lap_end").rowsBetween(Window.unboundedPreceding, -1)
    require_empty(stints.withColumn("previous_end", F.max("lap_end").over(order))
                  .filter(F.col("lap_start") <= F.col("previous_end")), "stints: overlapping intervals")
    stints = stints.withColumn("tyre_age_at_start", F.when(F.col("tyre_age_at_start") >= 0, F.col("tyre_age_at_start")))
    joined = laps.alias("l").join(stints.alias("s"), (
        (F.col("l.session_key") == F.col("s.session_key")) &
        (F.col("l.driver_number") == F.col("s.driver_number")) &
        F.col("l.lap_number").between(F.col("s.lap_start"), F.col("s.lap_end"))
    ), "left").select(
        "l.*", F.col("s.stint_number"), F.col("s.compound"),
        (F.col("s.tyre_age_at_start") + F.col("l.lap_number") - F.col("s.lap_start")).alias("tyre_age_at_lap_start"))

    weather = weather.select(F.col("session_key").cast("int").alias("weather_session"),
                             timestamp("date").alias("weather_time"),
                             *(number(k).alias(k) for k in WEATHER_VALUES))
    invalid_weather = weather.filter(F.col("weather_time").isNull()).count()
    weather = weather.filter(F.col("weather_time").isNotNull())
    require_empty(weather.groupBy("weather_session", "weather_time").count().filter("count > 1"),
                  "weather: duplicate timestamp in the session")
    candidates = joined.alias("l").join(weather.alias("w"), (
        (F.col("l.session_key") == F.col("w.weather_session")) &
        (F.col("w.weather_time") <= F.col("l.observation_time"))
    ), "left").select("l.*", "w.weather_time", *(F.col(f"w.{k}") for k in WEATHER_VALUES))
    latest = Window.partitionBy(*lap_keys).orderBy(F.col("weather_time").desc_nulls_last())
    result = candidates.withColumn("_rank", F.row_number().over(latest)).filter("_rank = 1").drop("_rank")
    report = result.agg(
        F.count("*").alias("tours"),
        *(F.count(F.when(F.col(name).isNull(), 1)).alias(f"sans_{name}")
          for name in ("lap_duration", "date_start", "observation_time", "stint_number", "compound",
                       "tyre_age_at_lap_start", "weather_time", "is_pit_out_lap", *WEATHER_VALUES))
    ).first().asDict()
    report["empty_initial_stints"] = empty_stint_count
    report["weather_dates_invalides"] = invalid_weather
    return result, report


def run(spark, raw, output, session, driver, source="auto"):
    """Prepare selected inputs and write a new Parquet dataset.

    Args:
        spark: Active SparkSession.
        raw: Root directory of raw session data.
        output: New destination directory for the Parquet dataset.
        session: OpenF1 session key.
        driver: Optional driver number; None retains all drivers.
        source: Source selection mode passed to load_inputs.

    Returns:
        A dictionary containing selected paths, quality counts and output path.

    Raises:
        FileExistsError: If the output already exists.
        ValueError: If output overlaps raw data or input validation fails.

    Side effects:
        Reads input files, runs Spark jobs and writes the Parquet directory.
        An interrupted write can leave partial output.
    """
    raw, output = raw.resolve(), output.resolve()
    if output == raw or raw in output.parents or output in raw.parents:
        raise ValueError("output must not contain or be located inside the raw data directory")
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    inputs, paths = load_inputs(spark, raw, session, driver, source=source)
    result, report = prepare(**inputs)
    result.write.mode("errorifexists").parquet(str(output))
    return {"sources": paths, "qualite": report, "sortie": str(output)}


def positive_int(value):
    """Parse a strictly positive integer for an argparse option.

    Args:
        value: String supplied on the command line.

    Returns:
        The parsed positive integer.

    Raises:
        argparse.ArgumentTypeError: If the value is not a positive integer.
    """
    try:
        result = int(value)
        if result > 0:
            return result
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected a positive integer")


def main(argv=None):
    """Run the preparation command-line interface using local Spark.

    Args:
        argv: Argument strings without the program name, or None for sys.argv.

    Returns:
        Exit status 0 on success or 1 for a handled file or validation error.
        Argument parsing errors raise SystemExit.

    Side effects:
        Sets temporary-directory environment variables, creates a directory,
        starts and stops Spark, writes Parquet, and prints a report or error.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, type=positive_int)
    parser.add_argument("--driver", type=positive_int)
    parser.add_argument("--source", choices=("auto", "all"), default="auto",
                        help="all: read only all.json, even when driver files exist")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--output", type=Path, help="Parquet directory, which must not already exist")
    args = parser.parse_args(argv)
    output = args.output or ROOT / "data/processed" / f"session_{args.session}" / (f"driver_{args.driver}" if args.driver else "all")
    local = ROOT / ".local/spark-tmp"
    local.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(local)
    os.environ["JAVA_TOOL_OPTIONS"] = (os.environ.get("JAVA_TOOL_OPTIONS", "") + f" -Djava.io.tmpdir={local}").strip()
    spark = None
    try:
        spark = (SparkSession.builder.master("local[2]").appName("f1-pitwall-prepare")
                 .config("spark.local.dir", str(local)).config("spark.sql.session.timeZone", "UTC")
                 .config("spark.sql.shuffle.partitions", "4").getOrCreate())
        spark.sparkContext.setLogLevel("ERROR")
        print(json.dumps(run(spark, args.raw_dir, output, args.session, args.driver, source=args.source), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        if spark:
            spark.stop()


if __name__ == "__main__":
    sys.exit(main())
