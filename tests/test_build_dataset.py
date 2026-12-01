import unittest
from datetime import datetime, timezone

from build_dataset import (
    condition_reasons,
    epoch_to_utc,
    large_time_jump,
    parse_date,
    pit_laps,
    race_conditions,
    record_schema,
)


class ConditionTests(unittest.TestCase):
    def test_safety_car_and_sector_flags_are_intervals(self):
        """Exclude laps overlapping sector flags and safety-car periods."""
        events = [
            {"date": "2026-01-01T12:00:00Z", "category": "Flag", "scope": "Sector",
             "sector": 2, "flag": "YELLOW", "message": "YELLOW"},
            {"date": "2026-01-01T12:02:00Z", "category": "Flag", "scope": "Sector",
             "sector": 2, "flag": "CLEAR", "message": "CLEAR"},
            {"date": "2026-01-01T12:05:00Z", "category": "SafetyCar",
             "message": "VSC DEPLOYED"},
            {"date": "2026-01-01T12:10:00Z", "category": "SafetyCar",
             "message": "VSC ENDING"},
            {"date": "2026-01-01T12:11:00Z", "category": "Flag", "scope": "Track",
             "flag": "CLEAR", "message": "TRACK CLEAR"},
        ]
        intervals, instants = race_conditions(events)

        self.assertIn("yellow_sector", condition_reasons(
            parse_date("2026-01-01T12:01:59Z"), parse_date("2026-01-01T12:02:01Z"),
            intervals, instants))
        self.assertNotIn("yellow_sector", condition_reasons(
            parse_date("2026-01-01T12:02:01Z"), parse_date("2026-01-01T12:03:00Z"),
            intervals, instants))
        self.assertIn("SafetyCar", condition_reasons(
            parse_date("2026-01-01T12:10:59Z"), parse_date("2026-01-01T12:11:01Z"),
            intervals, instants))
        self.assertNotIn("SafetyCar", condition_reasons(
            parse_date("2026-01-01T12:11:01Z"), parse_date("2026-01-01T12:12:00Z"),
            intervals, instants))

    def test_red_flag_closes_at_session_restart_and_formation_is_excluded(self):
        """Exclude red-flag intervals and laps containing formation events."""
        events = [
            {"date": "2026-01-01T12:00:00Z", "category": "Other",
             "message": "RED FLAG - RACE SUSPENDED"},
            {"date": "2026-01-01T12:20:00Z", "category": "SessionStatus",
             "message": "SESSION STARTED"},
            {"date": "2026-01-01T12:22:00Z", "category": "Other",
             "message": "EXTRA FORMATION LAP"},
        ]
        intervals, instants = race_conditions(events)
        red_flag = condition_reasons(
            parse_date("2026-01-01T12:19:00Z"), parse_date("2026-01-01T12:21:00Z"),
            intervals, instants)
        self.assertIn("red_flag", red_flag)
        self.assertNotIn("red_flag", condition_reasons(
            parse_date("2026-01-01T12:20:01Z"), parse_date("2026-01-01T12:21:00Z"),
            intervals, instants))
        self.assertIn("formation_or_restart", condition_reasons(
            parse_date("2026-01-01T12:21:59Z"), parse_date("2026-01-01T12:22:01Z"),
            intervals, instants))

    def test_unclosed_flags_remain_excluded_and_bad_event_time_fails(self):
        """Keep unclosed events active and reject relevant events without dates."""
        events = [{"date": "2026-01-01T12:00:00Z", "category": "SafetyCar",
                   "message": "SAFETY CAR DEPLOYED"}]
        intervals, instants = race_conditions(events)
        self.assertIn("SafetyCar", condition_reasons(
            parse_date("2026-01-01T13:00:00Z"), parse_date("2026-01-01T13:01:00Z"),
            intervals, instants))
        with self.assertRaisesRegex(ValueError, "no valid date"):
            race_conditions([{"category": "SafetyCar", "message": "VSC DEPLOYED"}])

    def test_naive_timestamps_are_rejected(self):
        """Reject timestamps without timezones and convert Unix time to UTC."""
        self.assertIsNone(parse_date("2026-01-01T12:00:00"))
        self.assertEqual(parse_date("2026-01-01T12:00:00Z").tzinfo, timezone.utc)
        self.assertIn("missing_lap_time", condition_reasons(None, None, [], []))
        self.assertEqual(
            epoch_to_utc(1794158539214000).isoformat(),
            "2026-11-08T17:22:19.214000+00:00",
        )

    def test_gross_time_jump_screen_is_not_sensitive_to_normal_pace_changes(self):
        """Flag only positive lap durations separated by more than 30 seconds."""
        self.assertFalse(large_time_jump(100.0, 129.0))
        self.assertTrue(large_time_jump(100.0, 131.0))
        self.assertFalse(large_time_jump(200.0, 171.0))
        self.assertTrue(large_time_jump(200.0, 169.0))
        self.assertFalse(large_time_jump(None, 120.0))


class PitAndSchemaTests(unittest.TestCase):
    def test_pit_laps_are_keyed_by_driver_and_lap(self):
        """Validate pit records and identify stops by driver and lap."""
        self.assertEqual(pit_laps([
            {"session_key": 10, "driver_number": 1, "lap_number": 7},
            {"session_key": 10, "driver_number": "44", "lap_number": "12"},
        ], 10), {(1, 7), (44, 12)})
        with self.assertRaisesRegex(ValueError, "mismatched session"):
            pit_laps([{"session_key": 11, "driver_number": 1, "lap_number": 7}], 10)
        with self.assertRaisesRegex(ValueError, "no usable driver or lap"):
            pit_laps([{"session_key": 10, "driver_number": None, "lap_number": 7}], 10)

    def test_schema_keeps_target_out_of_feature_columns(self):
        """Keep future and retrospective fields outside the feature schema."""
        fields = record_schema().fieldNames()
        features = [name for name in fields if name.startswith("feature_")]
        self.assertTrue(features)
        self.assertNotIn("target_lap_duration", features)
        self.assertNotIn("lap_end", features)
        self.assertNotIn("compound", features)


if __name__ == "__main__":
    unittest.main()
