"""Unit tests for verify.py's URL checks."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import verify  # noqa: E402


class Check(unittest.TestCase):
    url = "https://a.com/x"

    @patch("verify.subprocess.run")
    @patch("verify.urllib.request.urlopen")
    def test_head_404_retries_get_successfully(self, urlopen, curl):
        response = urlopen.return_value.__enter__.return_value
        response.status = 200
        response.geturl.return_value = self.url
        urlopen.side_effect = [HTTPError(self.url, 404, "Not Found", None, None), urlopen.return_value]

        self.assertEqual(verify.check(self.url), (200, self.url))
        self.assertEqual(
            [(call.args[0].get_method(), call.args[0].full_url) for call in urlopen.call_args_list],
            [("HEAD", self.url), ("GET", self.url)],
        )
        curl.assert_not_called()

    @patch("verify.subprocess.run")
    @patch("verify.urllib.request.urlopen")
    def test_head_and_get_404_report_http_404(self, urlopen, curl):
        urlopen.side_effect = HTTPError(self.url, 404, "Not Found", None, None)

        self.assertEqual(verify.check(self.url), (None, "HTTP 404"))
        self.assertEqual([call.args[0].get_method() for call in urlopen.call_args_list], ["HEAD", "GET"])
        curl.assert_not_called()


class Classify(unittest.TestCase):
    def test_same_url_passes(self):
        self.assertEqual(verify.classify("https://a.com/x", "https://a.com/x"), "PASS")

    def test_www_alias_passes(self):
        self.assertEqual(verify.classify("https://www.a.com", "https://a.com/"), "PASS")

    def test_path_change_same_host_passes(self):
        self.assertEqual(verify.classify("https://a.com/x", "https://a.com/y/"), "PASS")

    def test_cross_host_fails(self):
        self.assertEqual(verify.classify("https://a.com", "https://parked.example.com"), "FAIL")

    def test_www_lookalike_fails(self):
        self.assertEqual(verify.classify("https://a.com", "https://a-com.other.com"), "FAIL")

    def test_empty_final_fails(self):
        self.assertEqual(verify.classify("https://a.com", ""), "FAIL")

    def test_case_insensitive_host(self):
        self.assertEqual(verify.classify("https://A.com", "https://a.com/"), "PASS")


class ParseCurl(unittest.TestCase):
    def test_clean_200_passes(self):
        code, final = verify.parse_curl(0, "200 https://a.com/\n")
        self.assertEqual(code, 200)
        self.assertEqual(final, "https://a.com/")

    def test_nonzero_exit_fails_even_with_200(self):
        """Regression: curl timing out after a 200 header line once counted as PASS."""
        code, detail = verify.parse_curl(28, "200 https://a.com/")
        self.assertIsNone(code)
        self.assertIn("200", detail)

    def test_000_no_connection_fails(self):
        code, detail = verify.parse_curl(6, "000 ")
        self.assertIsNone(code)

    def test_empty_stdout_nonzero_exit(self):
        code, detail = verify.parse_curl(1, "")
        self.assertIsNone(code)
        self.assertIn("curl exit 1", detail)


if __name__ == "__main__":
    unittest.main()
