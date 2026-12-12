#!/usr/bin/env python3
"""Build leak-aware next-lap prediction samples from the local race data."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

from pyspark.sql import SparkSession, Window, functions as F, types as T


ROOT = Path(__file__).resolve().parent
SPLITS = {
    "train": (11234, 11245, 11253, 11280, 11291, 11299,
              11307, 11315, 11326, 11334, 11342, 11353),
    "validation": (11361,),
    "test": (11369, 11377, 11388, 11396, 11404,
             11412, 11420, 11428, 11436),
}


def parse_date(value):
    """Parse an ISO timestamp with an explicit timezone.

    Args:
        value: Timestamp string, possibly ending in Z, or None.

    Returns:
        A timezone-aware datetime, or None for a missing, invalid or naive string.
    """
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo is not None else None


def epoch_to_utc(microseconds):
    """Convert Unix microseconds to a timezone-aware UTC datetime.

    Args:
        microseconds: Microseconds since the Unix epoch, or None.

    Returns:
        A UTC datetime, or None when the input is None.
    """
    if microseconds is None:
        return None
    return datetime.fromtimestamp(microseconds / 1_000_000, timezone.utc)


def race_conditions(events):
    """Extract neutralization intervals and event instants from race control.

    Args:
        events: Race-control records containing categories, messages and dates.

    Returns:
        A tuple of interval triples (start, end, reason) and instant pairs
        (time, reason). An unclosed interval has None as its end.

    Raises:
        ValueError: If a relevant event has no valid timezone-aware date.
    """
    timed = []
    for row in events:
        message = (row.get("message") or "").upper()
        category = row.get("category")
        scope = row.get("scope")
        flag = (row.get("flag") or "").upper()
        relevant = (
            category == "SafetyCar"
            or (category == "Flag" and scope in ("Track", "Sector")
                and flag in ("YELLOW", "DOUBLE YELLOW", "CLEAR", "GREEN"))
            or (category == "Other" and
                ("RED FLAG" in message or "FORMATION LAP" in message or "STANDING START" in message))
            or (category == "SessionStatus" and "SESSION STARTED" in message)
        )
        if not relevant:
            continue
        moment = parse_date(row.get("date"))
        if moment is None:
            raise ValueError(f"relevant race-control message has no valid date: {row}")
        timed.append((moment, row))
    timed.sort(key=lambda item: item[0])

    active = {}
    intervals = []
    instants = []

    def close(key, moment):
        """Close an active interval if the corresponding event was seen.

        Args:
            key: Tuple identifying the condition and, when applicable, sector.
            moment: Time at which the condition ends.

        Side effects:
            Removes the active entry and appends its interval when present.
        """
        start = active.pop(key, None)
        if start is not None:
            intervals.append((start, moment, key[0]))

    for moment, row in timed:
        message = (row.get("message") or "").upper()
        category = row.get("category")
        scope = row.get("scope")
        flag = (row.get("flag") or "").upper()
        if category == "SafetyCar" and "DEPLOYED" in message:
            active.setdefault(("SafetyCar",), moment)
        elif category == "Other" and "RED FLAG" in message:
            active.setdefault(("red_flag",), moment)
        elif category == "SessionStatus" and "SESSION STARTED" in message:
            close(("red_flag",), moment)

        if category == "Flag" and scope in ("Track", "Sector"):
            key = (f"yellow_{scope.lower()}", row.get("sector") if scope == "Sector" else None)
            if flag in ("YELLOW", "DOUBLE YELLOW"):
                active.setdefault(key, moment)
            elif flag in ("CLEAR", "GREEN"):
                close(key, moment)
                if scope == "Track":
                    for active_key in list(active):
                        if active_key[0] in ("SafetyCar", "yellow_sector"):
                            close(active_key, moment)

        if category == "Other" and any(term in message for term in
                                       ("FORMATION LAP", "STANDING START")):
            instants.append((moment, "formation_or_restart"))

    for key, start in active.items():
        intervals.append((start, None, key[0]))
    return intervals, instants


def condition_reasons(start, end, intervals, instants):
    """Find exclusion reasons for events overlapping a lap's time interval.

    Args:
        start: Timezone-aware lap start, or None.
        end: Timezone-aware lap end, or None.
        intervals: Event interval triples returned by race_conditions.
        instants: Event instant pairs returned by race_conditions.

    Returns:
        A set of overlapping reason strings, or ``missing_lap_time`` when
        either lap endpoint is missing. Interval boundaries are inclusive.
    """
    if start is None or end is None:
        return {"missing_lap_time"}
    reasons = {
        kind for interval_start, interval_end, kind in intervals
        if interval_start <= end and (interval_end is None or interval_end >= start)
    }
    reasons.update(
        kind for moment, kind in instants if start <= moment <= end
    )
    return reasons


def large_time_jump(previous, target):
    """Flag consecutive positive lap times differing by more than 30 seconds.

    Args:
        previous: Current lap duration in seconds, or None.
        target: Next lap duration in seconds, or None.

    Returns:
        True if both durations are positive and their absolute difference
        exceeds 30 seconds; False otherwise.
    """
    return (
        previous is not None
        and target is not None
        and previous > 0
        and target > 0
        and abs(target - previous) > 30.0
    )


def load_json(path):
    """Read and validate a JSON list of objects.

    Args:
        path: Path to the local JSON file.

    Returns:
        A list of decoded objects.

    Raises:
        ValueError: If the file cannot be read, decoded or validated.

    Side effects:
        Reads the file from disk.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: unreadable or invalid JSON: {exc}") from exc
    if not isinstance(payload, list) or any(not isinstance(row, dict) for row in payload):
        raise ValueError(f"{path}: expected a list of objects")
    return payload


def find_parquet(session, processed):
    """Find the unique completed all-driver Parquet output for a session.

    Args:
        session: OpenF1 session key.
        processed: Root directory of prepared session data.

    Returns:
        The pathlib.Path of the unique completed output directory.

    Raises:
        ValueError: If neither or both supported output locations are complete.
    """
    candidates = [
        processed / f"session_{session}" / "all",
        processed / f"session_{session}" / "all_source_all",
    ]
    found = [path for path in candidates if (path / "_SUCCESS").is_file()]
    if len(found) != 1:
        raise ValueError(f"session {session}: expected one Parquet output, found {found}")
    return found[0]


def pit_laps(rows, session):
    """Extract pit-stop keys for one session.

    Args:
        rows: Pit-stop records with session, driver and lap identifiers.
        session: Expected OpenF1 session key.

    Returns:
        A set of (driver number, lap number) integer pairs.

    Raises:
        ValueError: If a record has a mismatched session or invalid identifiers.
    """
    result = set()
    for row in rows:
        if row.get("session_key") != session:
            raise ValueError(f"pit stop has a mismatched session: {row}")
        driver, lap = row.get("driver_number"), row.get("lap_number")
        if driver is None or lap is None:
            raise ValueError(f"pit stop has no usable driver or lap: {row}")
        try:
            result.add((int(driver), int(lap)))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"pit stop has an invalid driver or lap: {row}") from exc
    return result


def record_schema():
    """Define the schema of a supervised next-lap record.

    Returns:
        A Spark StructType containing identifiers, features, the target and
        eligibility metadata.
    """
    fields = [
        T.StructField("split", T.StringType(), False),
        T.StructField("session_key", T.IntegerType(), False),
        T.StructField("driver_number", T.IntegerType(), False),
        T.StructField("feature_lap_number", T.IntegerType(), False),
        T.StructField("target_lap_number", T.IntegerType(), False),
        T.StructField("feature_last_lap_duration", T.DoubleType(), True),
        T.StructField("feature_air_temperature", T.DoubleType(), True),
        T.StructField("feature_track_temperature", T.DoubleType(), True),
        T.StructField("feature_rainfall", T.DoubleType(), True),
        T.StructField("feature_humidity", T.DoubleType(), True),
        T.StructField("feature_wind_speed", T.DoubleType(), True),
        T.StructField("feature_weather_age_seconds", T.DoubleType(), True),
        T.StructField("target_lap_duration", T.DoubleType(), True),
        T.StructField("eligible", T.BooleanType(), False),
        T.StructField("exclusion_reasons", T.StringType(), False),
    ]
    return T.StructType(fields)


def session_samples(spark, session, split, processed, raw):
    """Build consecutive-lap samples and exclusion counts for one session.

    Args:
        spark: Active SparkSession.
        session: OpenF1 session key.
        split: Split label written into each record.
        processed: Root directory of prepared session Parquet files.
        raw: Root directory containing race-control and pit JSON files.

    Returns:
        A tuple containing a list of sample dictionaries and a Counter. A pair
        can have several exclusion reasons, so their counts can overlap.

    Raises:
        ValueError: If required files, columns or race events are invalid.

    Side effects:
        Reads Parquet and JSON files, runs a Spark job, and collects lap pairs
        into driver memory.
    """
    parquet = find_parquet(session, processed)
    laps = spark.read.parquet(str(parquet))
    required = {
        "session_key", "driver_number", "lap_number", "date_start", "observation_time",
        "lap_duration", "is_pit_out_lap", "weather_time", "air_temperature",
        "track_temperature", "rainfall", "humidity", "wind_speed",
    }
    missing = required - set(laps.columns)
    if missing:
        raise ValueError(f"{parquet}: missing columns {sorted(missing)}")
    base = laps.select(
        "session_key", "driver_number", "lap_number",
        F.unix_micros("date_start").alias("_start_us"),
        F.unix_micros("observation_time").alias("_end_us"),
        F.unix_micros("weather_time").alias("_weather_us"),
        "lap_duration", "is_pit_out_lap", "air_temperature",
        "track_temperature", "rainfall", "humidity", "wind_speed",
    )
    order = Window.partitionBy("session_key", "driver_number").orderBy("lap_number")
    pairs = base.select(
        "*",
        F.lead("lap_number").over(order).alias("target_lap_number"),
        F.lead("_start_us").over(order).alias("target_start_us"),
        F.lead("_end_us").over(order).alias("target_end_us"),
        F.lead("lap_duration").over(order).alias("target_lap_duration"),
        F.lead("is_pit_out_lap").over(order).alias("target_is_pit_out_lap"),
    ).filter(F.col("target_lap_number") == F.col("lap_number") + 1)

    race_file = raw / f"session_{session}" / "race_control" / "all.json"
    pit_file = raw / f"session_{session}" / "pit" / "all.json"
    race_events = load_json(race_file)
    pit_events = load_json(pit_file)
    intervals, instants = race_conditions(race_events)
    stops = pit_laps(pit_events, session)
    rows = []
    counts = Counter()
    for item in pairs.collect():
        row = item.asDict()
        driver = int(row["driver_number"])
        source_lap = int(row["lap_number"])
        target_lap = int(row["target_lap_number"])
        start, end = epoch_to_utc(row["_start_us"]), epoch_to_utc(row["_end_us"])
        target_start = epoch_to_utc(row["target_start_us"])
        target_end = epoch_to_utc(row["target_end_us"])
        reasons = set()
        if not row["lap_duration"] or row["lap_duration"] <= 0:
            reasons.add("missing_source_duration")
        if not row["target_lap_duration"] or row["target_lap_duration"] <= 0:
            reasons.add("missing_target_duration")
        elif large_time_jump(row["lap_duration"], row["target_lap_duration"]):
            reasons.add("gross_time_jump")
        if row["is_pit_out_lap"] is True:
            reasons.add("source_pit_out")
        if row["target_is_pit_out_lap"] is True:
            reasons.add("target_pit_out")
        if (driver, source_lap) in stops:
            reasons.add("source_pit_stop")
        if (driver, target_lap) in stops:
            reasons.add("target_pit_stop")

        source_conditions = condition_reasons(start, end, intervals, instants)
        target_conditions = condition_reasons(target_start, target_end, intervals, instants)
        reasons.update(f"source_{reason}" for reason in source_conditions)
        reasons.update(f"target_{reason}" for reason in target_conditions)

        weather_age = ((row["_end_us"] - row["_weather_us"]) / 1_000_000
                       if row["_end_us"] is not None and row["_weather_us"] is not None else None)
        record = {
            "split": split,
            "session_key": int(row["session_key"]),
            "driver_number": driver,
            "feature_lap_number": source_lap,
            "target_lap_number": target_lap,
            "feature_last_lap_duration": row["lap_duration"],
            "feature_air_temperature": row["air_temperature"],
            "feature_track_temperature": row["track_temperature"],
            "feature_rainfall": row["rainfall"],
            "feature_humidity": row["humidity"],
            "feature_wind_speed": row["wind_speed"],
            "feature_weather_age_seconds": weather_age,
            "target_lap_duration": row["target_lap_duration"],
            "eligible": not reasons,
            "exclusion_reasons": ",".join(sorted(reasons)),
        }
        counts["adjacent_pairs"] += 1
        counts["eligible"] += int(record["eligible"])
        for reason in reasons:
            counts[f"excluded_{reason}"] += 1
        rows.append(record)
    return rows, counts


def build(spark, processed, raw, output):
    """Build the configured race splits and an adjacent quality summary.

    Args:
        spark: Active SparkSession.
        processed: Root directory of prepared session Parquet files.
        raw: Root directory containing race-control and pit JSON files.
        output: New destination directory for the partitioned Parquet dataset.

    Returns:
        A dictionary of per-session and per-split quality counts.

    Raises:
        FileExistsError: If the output or adjacent summary already exists.
        ValueError: If paths overlap inputs or no consecutive lap pairs are found.

    Side effects:
        Reads input files, runs Spark jobs, writes the Parquet directory and a
        sibling JSON report. An interrupted write can leave partial output.
    """
    processed, raw, output = processed.resolve(), raw.resolve(), output.resolve()
    if output.exists():
        raise FileExistsError(f"output already exists: {output}")
    summary_path = output.with_name(f"{output.name}_quality_summary.json")
    if summary_path.exists():
        raise FileExistsError(f"report already exists: {summary_path}")
    if output == raw or raw in output.parents or output in raw.parents:
        raise ValueError("output must not overlap raw data")
    all_records, summary = [], {}
    for split, sessions in SPLITS.items():
        summary[split] = {}
        for session in sessions:
            parquet = find_parquet(session, processed)
            if output == parquet or output in parquet.parents or parquet in output.parents:
                raise ValueError(f"output must not overlap Parquet input: {parquet}")
            rows, counts = session_samples(spark, session, split, processed, raw)
            all_records.extend(rows)
            summary[split][str(session)] = dict(sorted(counts.items()))
    if not all_records:
        raise ValueError("no consecutive lap pairs available")
    frame = spark.createDataFrame(all_records, record_schema())
    frame.write.mode("errorifexists").partitionBy("split").parquet(str(output))
    summary["totals"] = {
        split: {
            key: sum(summary[split][str(session)].get(key, 0) for session in sessions)
            for key in sorted({k for session in sessions for k in summary[split][str(session)]})
        }
        for split, sessions in SPLITS.items()
    }
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary


def main(argv=None):
    """Build the supervised dataset from the command line using local Spark.

    Args:
        argv: Argument strings without the program name, or None for sys.argv.

    Returns:
        Exit status 0 on success or 1 for a handled file or validation error.
        Argument parsing errors raise SystemExit.

    Side effects:
        Sets TMPDIR, creates a temporary directory, starts and stops Spark, writes
        dataset outputs, and prints the quality report or an error.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed-dir", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--raw-dir", type=Path, default=ROOT / "data/raw")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/supervised_expanded")
    args = parser.parse_args(argv)
    local = ROOT / ".local/spark-tmp"
    local.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(local)
    spark = None
    try:
        spark = (SparkSession.builder.master("local[2]").appName("f1-pitwall-supervised")
                 .config("spark.local.dir", str(local))
                 .config("spark.sql.session.timeZone", "UTC")
                 .config("spark.sql.shuffle.partitions", "4").getOrCreate())
        spark.sparkContext.setLogLevel("ERROR")
        print(json.dumps(build(spark, args.processed_dir, args.raw_dir, args.output),
                         indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        if spark:
            spark.stop()


if __name__ == "__main__":
    sys.exit(main())
