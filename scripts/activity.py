# 只读取公开贡献格和三个作品的默认分支，数据完整后再刷新主页。
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from time import sleep
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
USER = "l0x0hhh"
PROJECTS = {
    "zhijian-mobile-security": "智鉴",
    "image-studio": "MUSE",
    "web-design-director": "Web Design Director",
}
BEIJING = timezone(timedelta(hours=8))
BEGIN, END = "<!-- activity:start -->", "<!-- activity:end -->"

# 只为核对过的提交提供中文摘要，项目更新后自动改用新提交的首行。
SUMMARIES = {
    "8b20062befb9715d7ffcccf58f7e41e6b5e16efe": "补充安装说明，展示三种花店首页",
    "4aa3e6c02a48f802ed5f17cb758a075ff3598f8c": "优化调查决策，限制失败结局得分",
    "c21ce8e15e114c1f82e2724727f9e159c81f905f": "用 React 重构，加入动画和自带密钥支持",
}


def get(url):
    req = Request(url, headers={"User-Agent": "Meet-profile-public-data"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=20) as response:
                if response.url != url:
                    raise ValueError("公开地址发生变化，请检查仓库名称")
                return response.read().decode("utf-8")
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
            sleep(2 ** attempt)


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


def calendar():
    parser = Calendar()
    parser.feed(get(f"https://github.com/users/{USER}/contributions"))
    parser.close()
    end = max(parser.days)
    if abs((datetime.now(timezone.utc).date() - end).days) > 1:
        raise ValueError("贡献日历时间异常")
    start = end - timedelta(days=25 * 7 + (end.weekday() + 1) % 7)
    weeks = []
    for week in range(26):
        days = [start + timedelta(days=7 * week + i) for i in range(7)]
        # 已过日期缺格时拒绝覆盖，未来日期才允许留空。
        weeks.append([parser.days[d] if d <= end else None for d in days])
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
    result = json.loads(get(f"https://api.github.com/repos/{USER}/{repo}/commits?per_page=1"))[0]
    sha, commit = result["sha"], result["commit"]
    url = f"https://github.com/{USER}/{repo}/commit/{sha}"
    if not re.fullmatch("[a-f0-9]{40}", sha) or result["html_url"] != url:
        raise ValueError("提交地址不匹配")
    when = datetime.fromisoformat(commit["committer"]["date"].replace("Z", "+00:00"))
    return when, {
        "repo": repo, "name": name, "date": when.astimezone(BEIJING).date().isoformat(),
        "title": summary(sha, commit["message"]), "url": url,
    }


def update_readme(text, commits):
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        raise ValueError("README 动态标记缺失、重复或顺序不对")
    rows = []
    for item in commits:
        d = date.fromisoformat(item["date"])
        rows.append(f"- {d.month}月{d.day}日 · **{item['name']}** · [{item['title']}]({item['url']})")
    return text.split(BEGIN)[0] + BEGIN + "\n\n" + "\n".join(rows) + "\n\n" + END + text.split(END)[1]


def main():
    snapshot = {"user": USER, **calendar()}
    latest_by_project = [latest(repo, name) for repo, name in PROJECTS.items()]
    snapshot["commits"] = [row for _, row in sorted(latest_by_project, key=lambda x: x[0], reverse=True)]
    data_path, readme = ROOT / "activity.json", ROOT / "README.md"
    if data_path.exists() and snapshot["end"] < json.loads(data_path.read_text("utf-8"))["end"]:
        raise ValueError("上游日历早于现有快照")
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
