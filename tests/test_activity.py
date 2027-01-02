# 用本地日历模拟跨年、缺格和意外清零，避免异常数据覆盖公开贡献图。
from datetime import date, timedelta
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from scripts import activity


# 验证临时授权仅用于三个指定项目，不进入贡献日历或重定向请求。
class RequestTests(unittest.TestCase):
    # 用模拟响应覆盖限流后的恢复和不可重试的错误，不访问真实 API。
    @patch.object(activity, "time", return_value=100)
    def test_wait_for_server_before_retry(self, _clock):
        url = next(iter(activity.COMMIT_URLS.values()))
        for code, headers, delay in [
            (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "145"}, 46),
            (429, {"Retry-After": "17"}, 17),
            (429, {}, 60),
            (504, {}, 1),
        ]:
            response = MagicMock()
            response.__enter__.return_value.url = url
            response.__enter__.return_value.read.return_value = b"[]"
            error = HTTPError(url, code, "error", headers, None)
            with self.subTest(code=code), patch.object(activity, "sleep") as sleep, \
                    patch.object(activity, "urlopen", side_effect=[error, response]):
                self.assertEqual(activity.get(url), "[]")
                sleep.assert_called_once_with(delay)

    def test_stop_on_denial_or_excessive_wait(self):
        url = next(iter(activity.COMMIT_URLS.values()))
        for code, headers in [(403, {}), (429, {"Retry-After": "900"})]:
            error = HTTPError(url, code, "error", headers, None)
            with patch.object(activity, "urlopen", side_effect=error) as opened, \
                    patch.object(activity, "sleep") as sleep:
                with self.assertRaises(HTTPError):
                    activity.get(url)
                sleep.assert_not_called()
                self.assertEqual(opened.call_count, 1)

    def request_for(self, url):
        with patch.object(activity, "urlopen") as opened:
            response = opened.return_value.__enter__.return_value
            response.url = url
            response.read.return_value = b"[]"
            activity.get(url)
            return opened.call_args.args[0]

    @patch.dict(activity.os.environ, {"PROFILE_API_TOKEN": "test-only"})
    def test_only_project_queries_are_authenticated(self):
        for url in activity.COMMIT_URLS.values():
            request = self.request_for(url)
            self.assertTrue(request.has_header("Authorization"))
            self.assertNotIn("Authorization", request.headers)
        for url in (f"https://github.com/users/{activity.USER}/contributions",
                    "https://api.github.com/rate_limit"):
            self.assertFalse(self.request_for(url).has_header("Authorization"))

    @patch.dict(activity.os.environ, {"PROFILE_API_TOKEN": ""})
    def test_local_refresh_uses_public_api(self):
        url = next(iter(activity.COMMIT_URLS.values()))
        self.assertFalse(self.request_for(url).has_header("Authorization"))


class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 31)
        self.start = date(2025, 12, 28)
        self.days = {self.start + timedelta(days=i): 0 for i in range(369)}
        self.previous = {"start": "2026-07-05", "end": "2026-12-30",
                         "weeks": [[1] + [0]*6 for _ in range(26)]}
        clock = patch.object(activity, "datetime")
        clock.start().now.return_value.date.return_value = self.today
        self.addCleanup(clock.stop)

    def test_public_calendar_includes_partial_week(self):
        self.days[self.today] = 4
        with patch.object(activity, "public_days", return_value=self.days) as fetch:
            output = activity.calendar(self.previous)
            fetch.assert_called_once_with()
        self.assertEqual(output["start"], "2025-12-28")
        self.assertEqual(len(output["weeks"]), 53)
        self.assertEqual(output["weeks"][-1], [0, 0, 0, 0, 4, None, None])

    def test_empty_response_retries_by_year(self):
        first = {d: 1 for d in self.days if d.year == 2025}
        last = {d: 2 for d in self.days if d.year == 2026}
        with patch.object(activity, "public_days", side_effect=[self.days, first, last]):
            output = activity.calendar(self.previous)
        self.assertEqual(output["weeks"][0], [1, 1, 1, 1, 2, 2, 2])

    def test_reject_lost_activity_missing_and_stale_dates(self):
        for missing in (None, self.start, self.today - timedelta(days=32)):
            days = self.days.copy()
            if missing:
                del days[missing]
                days[self.today] = 3
            with self.subTest(missing=missing), patch.object(activity, "public_days", return_value=days):
                with self.assertRaises(ValueError):
                    activity.calendar(self.previous)
        with patch.object(activity, "public_days", return_value={self.start: 4}):
            with self.assertRaises(ValueError):
                activity.calendar(self.previous)

    def test_real_inactivity_can_age_out(self):
        old = {"start": "2024-12-29", "end": "2025-12-28", "weeks": [[1]*7]}
        with patch.object(activity, "public_days", return_value=self.days):
            self.assertEqual(activity.calendar(old)["weeks"][0], [0]*7)

    def test_one_year_cannot_mask_another_missing_year(self):
        self.days[self.start] = 1
        with patch.object(activity, "public_days", return_value=self.days) as fetch:
            with self.assertRaisesRegex(ValueError, "归零"):
                activity.calendar(self.previous)
            self.assertEqual(fetch.call_count, 3)


if __name__ == "__main__":
    unittest.main()
