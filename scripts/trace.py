# 从公开贡献格绘制 26 周日历，让一艘像素飞船沿活跃日巡航。
from datetime import date, timedelta
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]


def render(data):
    first, last = (date.fromisoformat(data[k]) for k in ('start', 'end'))
    weeks = data['weeks']
    if len(weeks) != 26 or first.weekday()!=6 or not 175 <= (last-first).days <= 181:
        raise ValueError("日期窗口与周数不一致")
    palette = ('#20334b', '#186c78', '#1fafab', '#4fe1c4', '#aeffdb')
    cells, active, months = [], [], []
    for x, week in enumerate(weeks):
        if len(week)!=7:
            raise ValueError("每周应保留七个位置")
        for y, level in enumerate(week):
            day = first + timedelta(days=7*x+y)
            px, py = 289+29*x, 54+23*y
            if day>last and level is None:
                continue
            if type(level)!=int or not 0<=level<=4 or day>last:
                raise ValueError("无效的日期或贡献强度")
            if day.day==1 and x < 25:
                months.append(f'<text x="{px-9}" y="29">{day.month}月</text>')
            if level:
                active.append((px,py))
            cells.append(f'<rect x="{px-11}" y="{py-9}" width="22" height="18" rx="4" fill="{palette[level]}"/>')

    # 路径与色块分开，动画经过后不会改变贡献强度。
    trail = ''
    if active:
        coords = [(265,active[0][1])]
        for x,y in active:
            if coords[-1][0]!=x and coords[-1][1]!=y:
                coords.append((x,coords[-1][1]))
            coords.append((x,y))
        coords.append((1047,coords[-1][1]))
        d='M'+' L'.join(f'{x} {y}' for x,y in coords)
        trail = f'''<path d="{d}" fill="none" stroke="#92eaff" opacity=".6" stroke-width="4"
            stroke-dasharray="5 200" stroke-linejoin="round" stroke-linecap="round" pathLength="100" class="tail"/>
        <g class="craft" style="offset-path:path('{d}')">
            <path fill="#9ffaf6" d="M-7-5h-6v10h6z"/><path fill="#51bfff" d="M-13-2h-6v4h6z"/>
            <path fill="#eefaff" d="M-8-11h5v4h5v3h6v2h5v4H8v2H2v3h-5v4h-5V5h2V-5h-2z"/>
            <rect x="-4" y="-3" width="6" height="6" fill="#2a6af6"/>
        </g>'''

    stamp=f'{first:%y.%m.%d} – {last:%y.%m.%d}'
    return f'''<!-- 公开贡献日历，按周日到周六排列，日期范围由脚本自动更新。 -->
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 236" width="1080" height="236" role="img" aria-labelledby="desc">
<title id="desc">{first} 至 {last}，近 26 周有 {len(active)} 个公开贡献活跃日</title>
<style>
text{{font-family:"Segoe UI",Arial,"PingFang SC","Microsoft YaHei",sans-serif;fill:#b1cbe3}}
.months{{font-size:17px}}
.tail,.craft{{display:none}}
@supports (offset-path:path("M0 0 L1 1")){{
    .craft{{display:block;offset-anchor:0px 0px;offset-rotate:auto;animation:flight 24s linear infinite;animation-delay:-9.6s}}
    .tail{{display:block;animation:glint 24s linear infinite;animation-delay:-9.6s}}
}}
@keyframes flight {{from{{offset-distance:0%;opacity:0}}5%,95%{{opacity:1}}to{{offset-distance:100%;opacity:0}}}}
@keyframes glint {{from{{stroke-dashoffset:5;opacity:0}}5%,95%{{opacity:.68}}to{{stroke-dashoffset:-95;opacity:0}}}}
@media(prefers-reduced-motion:reduce){{.craft,.tail{{display:none;animation:none}}}}
</style>
<rect width="1080" height="236" rx="20" fill="#0b192e"/>
<text x="39" y="56" font-size="23">近 26 周活跃天数</text>
<text x="34" y="148" font-size="98" font-weight="700" style="fill:#80f7dc">{len(active)}</text>
<text x="39" y="196" font-size="18" style="font-family:Consolas,monospace">{stamp}</text>
<g class="months">{''.join(months)}</g>
{''.join(cells)}
{trail}
</svg>
'''


if __name__=='__main__':
    raw=json.loads((ROOT/'activity.json').read_text(encoding='utf-8'))
    (ROOT/'assets'/'trace.svg').write_text(render(raw),encoding='utf-8')
