import contextlib
from io import BytesIO, StringIO
from pathlib import Path
import unittest
from unittest import mock
from urllib.error import HTTPError, URLError
from uuid import uuid4

import openf1_ingest as ingestion


class IngestionTests(unittest.TestCase):
    def setUp(self):
        """Skip real rate-limit waits in ingestion tests."""
        self.rate = mock.patch.object(ingestion, "wait_for_request")
        self.rate.start()
        self.addCleanup(self.rate.stop)

    def test_targeted_request_keeps_original_json(self):
        """Send the selected driver filter and preserve response bytes."""
        content = b'[{"driver_number":1, "lap_number":2}]\n'
        with mock.patch.object(ingestion, "urlopen", return_value=BytesIO(content)) as request, \
             mock.patch.object(ingestion, "save_response") as save:
            path, count = ingestion.ingest(1234, "laps", 1)

        self.assertEqual(path, ingestion.RAW_DIR / "session_1234/laps/driver_1.json")
        self.assertEqual(count, 1)
        self.assertEqual(request.call_args.args[0].full_url,
                         "https://api.openf1.org/v1/laps?session_key=1234&driver_number=1")
        self.assertEqual(request.call_args.kwargs["timeout"], 30)
        save.assert_called_once_with(path, content, False)

    def test_existing_file_refuses_before_network(self):
        """Reject an existing output before waiting or making a request."""
        with mock.patch.object(Path, "exists", return_value=True), \
             mock.patch.object(ingestion, "urlopen") as request:
            with self.assertRaisesRegex(FileExistsError, "--force"):
                ingestion.ingest(1234, "laps")
        request.assert_not_called()
        self.rate.target.wait_for_request.assert_not_called()

    def test_force_allows_replacement_and_omits_driver_filter(self):
        """Allow explicit replacement without adding a driver filter."""
        with mock.patch.object(Path, "exists", return_value=True), \
             mock.patch.object(ingestion, "urlopen", return_value=BytesIO(b"[]")) as request, \
             mock.patch.object(ingestion, "save_response") as save:
            path, count = ingestion.ingest(1234, "laps", force=True)
        self.assertEqual(count, 0)
        self.assertEqual(request.call_args.args[0].full_url,
                         "https://api.openf1.org/v1/laps?session_key=1234")
        save.assert_called_once_with(path, b"[]", True)

    def test_invalid_responses_are_not_saved(self):
        """Reject invalid JSON and unexpected response shapes before saving."""
        for content in (b"not json", b'{"detail":"error"}', b'[1]', b'[{"value":NaN}]', b"\xff"):
            with self.subTest(content=content), \
                 mock.patch.object(ingestion, "urlopen", return_value=BytesIO(content)), \
                 mock.patch.object(ingestion, "save_response") as save:
                with self.assertRaises(ValueError):
                    ingestion.ingest(1234, "weather")
                save.assert_not_called()

    def test_empty_response_is_saved_and_reported(self):
        """Save an empty response and report that it contains no records."""
        with mock.patch.object(ingestion, "urlopen", return_value=BytesIO(b"[]")), \
             mock.patch.object(ingestion, "save_response") as save, \
             contextlib.redirect_stdout(StringIO()) as output:
            status = ingestion.main(["--session", "1234", "--endpoint", "weather"])
        self.assertEqual(status, 0)
        self.assertIn("empty response", output.getvalue())
        save.assert_called_once()

    def test_http_and_connection_errors_are_visible(self):
        """Report HTTP and connection failures without saving a response."""
        errors = (HTTPError("https://api.openf1.org", 429, "Too Many Requests", {}, None),
                  URLError("unreachable"))
        for error in errors:
            with self.subTest(error=error), \
                 mock.patch.object(ingestion, "urlopen", side_effect=error), \
                 mock.patch.object(ingestion, "save_response") as save, \
                 contextlib.redirect_stderr(StringIO()) as output:
                status = ingestion.main(["--session", "1234", "--endpoint", "laps"])
            self.assertEqual(status, 1)
            self.assertIn("429" if isinstance(error, HTTPError) else "unreachable", output.getvalue())
            save.assert_not_called()

    def test_invalid_driver_filter_does_not_request(self):
        """Reject unsupported driver filters before requesting data."""
        with mock.patch.object(ingestion, "urlopen") as request:
            for endpoint in ("weather", "race_control"):
                with self.subTest(endpoint=endpoint), self.assertRaisesRegex(
                    ValueError, "driver filter"
                ):
                    ingestion.ingest(1234, endpoint, 1)
        request.assert_not_called()

    def test_cli_rejects_non_positive_session(self):
        """Reject a non-positive session key in the CLI."""
        with contextlib.redirect_stderr(StringIO()) as output, self.assertRaises(SystemExit) as error:
            ingestion.main(["--session", "0", "--endpoint", "laps"])
        self.assertEqual(error.exception.code, 2)
        self.assertIn("positive integer", output.getvalue())


class SaveTests(unittest.TestCase):
    def setUp(self):
        """Create a unique test output path and register its cleanup."""
        self.path = Path(__file__).resolve().parent / f".test-ingest-{uuid4().hex}.json"
        self.addCleanup(self.path.unlink, missing_ok=True)

    def test_no_overwrite_even_if_another_process_created_file(self):
        """Preserve an existing output when replacement was not requested."""
        self.path.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            ingestion.save_response(self.path, b"new", False)
        self.assertEqual(self.path.read_bytes(), b"original")
        self.assertEqual(list(self.path.parent.glob(f".{self.path.name}.*.part")), [])

    def test_force_replaces_only_after_complete_write(self):
        """Replace an existing output only after the new data is written."""
        self.path.write_bytes(b"original")
        ingestion.save_response(self.path, b"new", True)
        self.assertEqual(self.path.read_bytes(), b"new")

    def test_failed_replace_preserves_original_and_cleans_partial(self):
        """Keep the original file and remove temporary data on replace failure."""
        self.path.write_bytes(b"original")
        with mock.patch.object(ingestion.os, "replace", side_effect=OSError("disk error")):
            with self.assertRaisesRegex(OSError, "disk error"):
                ingestion.save_response(self.path, b"new", True)
        self.assertEqual(self.path.read_bytes(), b"original")
        self.assertEqual(list(self.path.parent.glob(f".{self.path.name}.*.part")), [])

    def test_new_file_is_saved(self):
        """Save a new response at the requested path."""
        ingestion.save_response(self.path, b"raw", False)
        self.assertEqual(self.path.read_bytes(), b"raw")


class RateLimitTests(unittest.TestCase):
    def test_waits_between_requests(self):
        """Enforce the delay between cooperating request processes."""
        lock = mock.mock_open(read_data="99")
        with mock.patch.object(Path, "mkdir"), mock.patch.object(Path, "open", lock), \
             mock.patch.object(ingestion.fcntl, "flock") as flock, \
             mock.patch.object(ingestion.time, "time", side_effect=[100.0, 101.1]), \
             mock.patch.object(ingestion.time, "sleep") as sleep:
            ingestion.wait_for_request(Path("data/raw"))
        sleep.assert_called_once()
        self.assertAlmostEqual(sleep.call_args.args[0], 1.1)
        flock.assert_called_once()
        lock().write.assert_called_once_with("101.1")


if __name__ == "__main__":
    unittest.main()
