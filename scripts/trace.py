# 把 GitHub 公开贡献格画成独立的 SVG 贪吃蛇，README 只需引用图片。
from collections import deque
from datetime import date, timedelta
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 53, 7
SIZES = (19, 17, 15, 13, 11, 9)
STEP_MS = 122
DIRECTIONS = ((1, 0), (0, 1), (0, -1), (-1, 0))


def read_grid(data):
    first, last = (date.fromisoformat(data[k]) for k in ("start", "end"))
    weeks = data["weeks"]
    if (len(weeks) != WIDTH or first.weekday() != 6 or
            (last - first).days // 7 != WIDTH - 1):
        raise ValueError("日期窗口与周数不一致")
    grid = {}
    for x, week in enumerate(weeks):
        if len(week) != HEIGHT:
            raise ValueError("每周应保留七个位置")
        for y, level in enumerate(week):
            day = first + timedelta(weeks=x, days=y)
            if day > last and level is None:
                continue
            if day > last or type(level) is not int or not 0 <= level <= 4:
                raise ValueError("无效的日期或贡献强度")
            grid[x, y] = level
    return grid


def nearest(path, targets):
    """每次走向最近的食物，避开蛇身。日历四周各留一格用于转弯。"""
    start = path[-1]
    blocked = set(path[1-len(SIZES):-1])
    queue = deque([start])
    parent = {start: None}
    while queue:
        pos = queue.popleft()
        if pos in targets:
            steps = []
            while pos != start:
                steps.append(pos)
                pos = parent[pos]
            return steps[::-1]
        x, y = pos
        for dx, dy in DIRECTIONS:
            nxt = (x + dx, y + dy)
            if (-1 <= nxt[0] <= WIDTH and -1 <= nxt[1] <= HEIGHT
                    and nxt not in parent and nxt not in blocked):
                parent[nxt] = pos
                queue.append(nxt)
    raise ValueError("未找到可用的贪吃蛇路线")


def route(food):
    if not food:
        return []
    pending = set(food)
    x, y = min(pending)
    if x >= len(SIZES):
        path = [(i, y) for i in range(max(0, x - 8), x + 1)]
    else:
        path = [(i, -1) for i in range(x + 7, x, -1)]
        path += [(x, i) for i in range(-1, y + 1)]
    pending.remove((x, y))
    while pending:
        path.extend(nearest(path, pending))
        pending.remove(path[-1])
    # 离开最后一格，留出一小段时间展示收集结果。
    exits = {(i, j) for i in range(WIDTH) for j in (-1, HEIGHT)}
    path.extend(nearest(path, exits))
    return path


def center(pos):
    return 30 + pos[0] * 20, 30 + pos[1] * 20


def animation(grid, path):
    """整条蛇共用一条轨迹。蛇身逐节延迟，色块与进度条按蛇头到达时间切换。"""
    lead = len(SIZES) - 1
    finish = len(path) - 1
    cycle = finish + 13

    def pct(step):
        return f"{step / cycle * 100:.4f}%"

    # 直线只需要首尾两帧，转角和表情朝向在同一刻变化。
    move, turn, bites = [], [], {}
    direction = None
    for i, pos in enumerate(path):
        if grid.get(pos) and pos not in bites:
            bites[pos] = i - lead
        if i < finish:
            dx, dy = path[i + 1][0] - pos[0], path[i + 1][1] - pos[1]
            if (dx, dy) == direction:
                continue
            direction = (dx, dy)
            angle = {(1, 0): 0, (-1, 0): 180, (0, 1): 90, (0, -1): -90}[direction]
            turn.append(f"{pct(i)}{{transform:rotate({angle}deg)}}")
        x, y = center(pos)
        move.append(f"{pct(i)}{{transform:translate({x}px,{y}px)}}")

    duration = cycle * STEP_MS
    rules = [
        f"@keyframes run{{{''.join(move)}100%{{transform:translate({x}px,{y}px)}}}}",
        f"@keyframes face{{{''.join(turn)}100%{{transform:rotate({angle}deg)}}}}",
        f"@keyframes fade{{0%,{pct(finish+1)},100%{{opacity:0}}"
        f"{pct(1)},{pct(finish-1)}{{opacity:1}}}}",
        f".piece{{animation:run {duration}ms linear infinite,fade {duration}ms linear infinite}}",
        f".eyes{{animation:face {duration}ms step-end {-lead*STEP_MS}ms infinite}}",
        f".bite{{animation-duration:{duration}ms;animation-iteration-count:infinite;animation-timing-function:linear}}",
    ]
    snake = []
    for i, size in reversed(list(enumerate(SIZES))):
        half = size / 2
        eyes = ('<g class="eyes" fill="#fff"><circle cx="3.5" cy="-3.7" r="2.1"/>'
                '<circle cx="3.5" cy="3.7" r="2.1"/></g>') if i == 0 else ""
        snake.append(
            f'<g class="piece" style="animation-delay:{(i-lead)*STEP_MS}ms">'
            f'<rect x="{-half}" y="{-half}" width="{size}" height="{size}" rx="{half*.64:.1f}" '
            f'fill="var(--snake)" opacity="{1-i*.105:.3f}"/>{eyes}</g>'
        )

    # 进度条的每一段对应一个活跃日，保留当天的贡献颜色。
    classes, bar = {}, []
    span = (WIDTH * 20 - 5) / len(bites)
    for n, (pos, step) in enumerate(bites.items()):
        level = grid[pos]
        name = f"eat{n}"
        classes[pos] = f"bite {name}"
        reset = finish + 2 + pos[0] / WIDTH * 5
        rules.append(
            f".{name}{{animation-name:{name}}}@keyframes {name}{{"
            f"0%,{pct(step-.27)},100%{{fill:var(--before)}}"
            f"{pct(step+.08)},{pct(reset)}{{fill:var(--after)}}"
            f"{pct(reset+3)}{{fill:var(--before)}}}}"
        )
        bar.append(f'<rect class="l{level} bite {name}" x="{22.5+n*span:.2f}" '
                   f'y="187" width="{span+.15:.2f}" height="6"/>')
    extra = ('<g class="motion"><g class="bar">' + ''.join(bar) +
             '</g>' + ''.join(snake) + '</g>')
    return "\n".join(rules), classes, extra


def render(data):
    grid = read_grid(data)
    food = {p for p, level in grid.items() if level}
    rules, classes, extra = animation(grid, route(food)) if food else ("", {}, "")
    cells = []
    for pos, level in grid.items():
        x, y = center(pos)
        cls = f'l{level} {classes[pos]}' if level else 'l0'
        cells.append(f'<rect class="{cls}" x="{x-7.5}" y="{y-7.5}" width="15" height="15" rx="3"/>')
    return f'''<!-- 由 scripts/trace.py 生成，贡献格来自 GitHub 公开日历。 -->
<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="198" viewBox="0 0 1100 198" role="img" aria-labelledby="title">
<title id="title">{data["start"]} 至 {data["end"]} · {len(food)} 个公开贡献活跃日</title>
<style>
:root{{--c0:#ebedf0;--c1:#91e7a4;--c2:#4ac26b;--c3:#2da44e;--c4:#116329;--snake:#7938da}}
@media (prefers-color-scheme:dark){{
  :root{{--c0:#1d2633;--c1:#12613e;--c2:#15965c;--c3:#33cf84;--c4:#75ffbc;--snake:#b181ff}}
}}
.l0{{--level:var(--c0)}}.l1{{--level:var(--c1)}}.l2{{--level:var(--c2)}}.l3{{--level:var(--c3)}}.l4{{--level:var(--c4)}}
.grid rect{{fill:var(--level);--before:var(--level);--after:var(--c0);stroke:#65778e20;stroke-width:.85}}
.bar rect{{fill:transparent;--before:transparent;--after:var(--level)}}
{rules}
@media (prefers-reduced-motion:reduce){{.motion{{display:none}}*{{animation:none!important}}}}
</style>
<g class="grid">{''.join(cells)}</g>
{extra}
</svg>
'''


if __name__ == "__main__":
    raw = json.loads((ROOT / "activity.json").read_text(encoding="utf-8"))
    (ROOT / "assets" / "trace.svg").write_text(render(raw), encoding="utf-8", newline="\n")
