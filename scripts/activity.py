# 用 GitHub 公开日历刷新 53 周的贪吃蛇，异常空图不能覆盖已有快照。
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from time import monotonic, sleep, time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
# 5 分钟任务中仅前 4 分钟允许安排网络重试。
RETRY_DEADLINE = monotonic() + 240
USER = "l0x0hhh"
PROJECTS = {
    "zhijian-mobile-security": "智鉴",
    "image-studio": "MUSE",
    "web-design-director": "Web Design Director",
}
# 只给这三个公开项目的提交查询附带临时凭据，贡献日历保持匿名。
COMMIT_URLS = {
    repo: f"https://api.github.com/repos/{USER}/{repo}/commits?per_page=1"
    for repo in PROJECTS
}
BEIJING = timezone(timedelta(hours=8))
BEGIN, END = "<!-- activity:start -->", "<!-- activity:end -->"

# 只为核对过的提交提供中文摘要，项目更新后自动改用新提交的首行。
SUMMARIES = {
    "8b20062befb9715d7ffcccf58f7e41e6b5e16efe": "补充安装说明，展示三种花店首页",
    "4aa3e6c02a48f802ed5f17cb758a075ff3598f8c": "优化调查决策，限制失败结局得分",
    "c21ce8e15e114c1f82e2724727f9e159c81f905f": "用 React 重构，加入动画和自带密钥支持",
}


# 限流时尊重服务端的等待时间，普通权限错误不重试。
def retry_delay(error, attempt):
    headers = error.headers or {}
    retry = headers.get("Retry-After", "")
    exhausted = headers.get("X-RateLimit-Remaining") == "0"
    if error.code == 429 or (error.code == 403 and (retry or exhausted or "rate limit" in str(error.reason).lower())):
        if retry.isdecimal():
            return max(1, int(retry))
        reset = headers.get("X-RateLimit-Reset", "")
        if exhausted and reset.isdecimal():
            return max(1, int(reset) - int(time()) + 1)
        return 60 * 2 ** attempt
    if error.code in (408, 500, 502, 503, 504):
        return 2 ** attempt
    return None


def get(url):
    req = Request(url, headers={"User-Agent": "Meet-profile-public-data"})
    token = os.environ.get("PROFILE_API_TOKEN")
    if token and url in COMMIT_URLS.values():
        req.add_unredirected_header("Authorization", f"Bearer {token}")
    for attempt in range(3):
        try:
            with urlopen(req, timeout=20) as response:
                if response.url != url:
                    raise ValueError("公开地址发生变化，请检查仓库名称")
                return response.read().decode("utf-8")
        except HTTPError as error:
            delay = retry_delay(error, attempt)
            error.close()
            if attempt == 2 or delay is None or monotonic() + delay > RETRY_DEADLINE:
                raise
            print(f"HTTP {error.code}，{delay} 秒后重试", flush=True)
        except (URLError, TimeoutError):
            delay = 2 ** attempt
            if attempt == 2 or monotonic() + delay > RETRY_DEADLINE:
                raise
        sleep(delay)


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "td" and "data-date" in attrs and "data-level" in attrs:
            day = date.fromisoformat(attrs["data-date"])
            level = int(attrs["data-level"])
            if day in self.days or not 0 <= level <= 4:
                raise ValueError("贡献格存在重复日期或无效强度")
            self.days[day] = level


def public_days(query=""):
    parser = Calendar()
    parser.feed(get(f"https://github.com/users/{USER}/contributions{query}"))
    parser.close()
    return parser.days


def calendar(previous=None):
    today = datetime.now(timezone.utc).date()
    days = public_days()
    end = max(days, default=today)
    if abs((today - end).days) > 1 or (previous and end.isoformat() < previous["end"]):
        raise ValueError("贡献日历时间异常或早于现有快照")
    start = end - timedelta(weeks=52, days=(end.weekday() + 1) % 7)
    dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]

    # 只检查新旧日历的重叠日期，允许最早一周的贡献自然移出窗口。
    active_years = set()
    if previous:
        old_start = date.fromisoformat(previous["start"])
        for x, week in enumerate(previous["weeks"]):
            for y, level in enumerate(week):
                day = old_start + timedelta(weeks=x, days=y)
                if level and start <= day <= end:
                    active_years.add(day.year)

    def lost_year(calendar_days):
        return active_years - {d.year for d in dates if calendar_days.get(d)}

    # 默认页面偶尔只返回空格。按自然年重新请求，避免跨年查询被截断。
    if not all(d in days for d in dates) or not any(days[d] for d in dates) or lost_year(days):
        days = {}
        for year in range(start.year, end.year + 1):
            until = min(date(year, 12, 31), end)
            part = public_days(f"?from={year}-01-01&to={until}")
            days.update((d, value) for d, value in part.items() if d.year == year)
    if not all(d in days for d in dates):
        raise ValueError("贡献日历缺少日期，保留现有快照")
    if lost_year(days):
        raise ValueError("贡献记录异常归零，保留现有快照")
    levels = [days[d] for d in dates]
    levels.extend([None] * (53 * 7 - len(levels)))
    weeks = [levels[i:i + 7] for i in range(0, len(levels), 7)]
    return {"start": start.isoformat(), "end": end.isoformat(), "weeks": weeks}


def summary(sha, message):
    if sha in SUMMARIES:
        return SUMMARIES[sha]
    # 只展示简短的纯文本。遇到链接、联系方式、疑似凭据等就仅保留提交入口。
    line = message.strip().splitlines()[0]
    if re.search(r"@|https?://|[A-Za-z0-9_-]{24,}|\d{7,}|[=\\]|password|token|secret|api.?key|密钥|口令|密码", line, re.I):
        return "查看最新提交"
    line = re.sub(r"^[a-z]+(?:\([^)]*\))?!?:\s*", "", line)
    line = " ".join(re.sub(r"[^a-zA-Z0-9\u3400-\u9fff，、。！？：()（）,.\-+ ]", " ", line).split())
    limit = 24 if re.search("[\u3400-\u9fff]", line) else 48
    if len(line) > limit:
        short = line[:limit].rstrip()
        if limit == 48 and " " in short:
            short = short.rsplit(" ", 1)[0]
        return short + "…"
    return line or "查看最新提交"


def latest(repo, name):
    result = json.loads(get(COMMIT_URLS[repo]))[0]
    sha, commit = result["sha"], result["commit"]
    url = f"https://github.com/{USER}/{repo}/commit/{sha}"
    if not re.fullmatch("[a-f0-9]{40}", sha) or result["html_url"] != url:
        raise ValueError("提交地址不匹配")
    when = datetime.fromisoformat(commit["committer"]["date"].replace("Z", "+00:00"))
    return when, {
        "repo": repo, "name": name, "date": when.astimezone(BEIJING).date().isoformat(),
        "title": summary(sha, commit["message"]), "url": url,
    }


# 日期和项目名占一行，更新链接另起一行，避免长项目名挤压窄屏文字。
def update_readme(text, commits):
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        raise ValueError("README 动态标记缺失、重复或顺序不对")
    rows = []
    for item in commits:
        d = date.fromisoformat(item["date"])
        rows.append(f"{d.month}月{d.day}日 · **{item['name']}**<br>\n"
                    f"[{item['title']}]({item['url']})")
    return text.split(BEGIN)[0] + BEGIN + "\n\n" + "\n\n".join(rows) + "\n\n" + END + text.split(END)[1]


def main():
    data_path, readme = ROOT / "activity.json", ROOT / "README.md"
    previous = json.loads(data_path.read_text("utf-8")) if data_path.exists() else None
    snapshot = {"user": USER, **calendar(previous)}
    latest_by_project = [latest(repo, name) for repo, name in PROJECTS.items()]
    snapshot["commits"] = [row for _, row in sorted(latest_by_project, key=lambda x: x[0], reverse=True)]
    files = {data_path: json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"}
    if readme.exists():
        files[readme] = update_readme(readme.read_text("utf-8"), snapshot["commits"])
    for path, content in files.items():
        if path.exists() and path.read_text("utf-8") == content:
            continue
        with NamedTemporaryFile("w", encoding="utf-8", dir=ROOT, delete=False, newline="\n") as tmp:
            tmp.write(content)
        Path(tmp.name).replace(path)


if __name__ == "__main__":
    main()
