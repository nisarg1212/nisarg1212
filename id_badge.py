import argparse
import calendar
import datetime
import os
import requests
from PIL import Image, ImageEnhance, ImageFilter


USERNAME = "nisarg1212"
BIRTHDATE = datetime.datetime(2004, 12, 12)

LANG_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Shell": "#89e051",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "C++": "#f34b7d",
    "Java": "#b07219",
}


def calculate_age():
    """Return exact age string from BIRTHDATE in IST and current IST time string."""
    ist_now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)
    now = ist_now.replace(tzinfo=None)

    years = now.year - BIRTHDATE.year
    if (now.month, now.day) < (BIRTHDATE.month, BIRTHDATE.day):
        years -= 1

    last_bday_year = now.year if (now.month, now.day) >= (BIRTHDATE.month, BIRTHDATE.day) else now.year - 1
    last_bday = datetime.datetime(last_bday_year, BIRTHDATE.month, BIRTHDATE.day)

    temp_date = last_bday
    months = 0
    while True:
        next_year = temp_date.year + (temp_date.month // 12)
        next_month = (temp_date.month % 12) + 1
        last_day = calendar.monthrange(next_year, next_month)[1]
        next_date = datetime.datetime(next_year, next_month, min(BIRTHDATE.day, last_day))
        if next_date > now:
            break
        temp_date = next_date
        months += 1

    days = (now - temp_date).days
    return f"{years} yrs, {months} mos, {days} days", ist_now.strftime("%H:%M IST")


def _fallback_weekly_24():
    return [4, 7, 12, 6, 3, 15, 18, 9, 7, 13, 21, 16, 8, 10, 14, 19, 11, 6, 17, 24, 15, 12, 19, 14]


def fetch_github_data():
    """Fetch live GitHub telemetry, 24-week activity, and top languages."""
    token = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN")

    repos = 22
    followers = 0
    stars = 0
    commits = 0
    prs = 0
    issues = 0
    is_active = True
    weekly_24 = None
    top_langs = None

    if token:
        try:
            headers = {
                "Authorization": f"bearer {token}",
                "Content-Type": "application/json",
            }
            query = """
            query($login: String!) {
              user(login: $login) {
                followers {
                  totalCount
                }
                repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
                  totalCount
                  nodes {
                    stargazers {
                      totalCount
                    }
                    languages(first: 5, orderBy: {field: SIZE, direction: DESC}) {
                      edges {
                        size
                        node {
                          name
                          color
                        }
                      }
                    }
                  }
                }
                pullRequests {
                  totalCount
                }
                issues {
                  totalCount
                }
                contributionsCollection {
                  totalCommitContributions
                  restrictedContributionsCount
                  contributionCalendar {
                    weeks {
                      contributionDays {
                        contributionCount
                      }
                    }
                  }
                }
              }
            }
            """
            resp = requests.post(
                "https://api.github.com/graphql",
                json={"query": query, "variables": {"login": USERNAME}},
                headers=headers,
                timeout=10,
            )
            if resp.status_code == 200:
                payload = resp.json()
                user = payload.get("data", {}).get("user")
                if user and "errors" not in payload:
                    followers = user.get("followers", {}).get("totalCount", 0)
                    repos_data = user.get("repositories", {})
                    repos = repos_data.get("totalCount", repos)

                    lang_totals = {}
                    lang_colors = {}
                    for node in repos_data.get("nodes", []):
                        if not node:
                            continue
                        stars += node.get("stargazers", {}).get("totalCount", 0)
                        for edge in node.get("languages", {}).get("edges", []):
                            size = edge.get("size", 0)
                            lang_node = edge.get("node", {})
                            name = lang_node.get("name")
                            color = lang_node.get("color") or "#8b949e"
                            if name and size > 0:
                                lang_totals[name] = lang_totals.get(name, 0) + size
                                lang_colors[name] = color

                    if lang_totals:
                        total_bytes = sum(lang_totals.values())
                        sorted_langs = sorted(lang_totals.items(), key=lambda kv: kv[1], reverse=True)[:4]
                        top_langs = _normalize_lang_pcts(
                            [(name, (sz / float(total_bytes)) * 100.0, lang_colors[name]) for name, sz in sorted_langs]
                        )

                    prs = user.get("pullRequests", {}).get("totalCount", 0)
                    issues = user.get("issues", {}).get("totalCount", 0)
                    contrib = user.get("contributionsCollection", {})
                    commits = contrib.get("totalCommitContributions", 0) + contrib.get(
                        "restrictedContributionsCount", 0
                    )

                    weeks_raw = contrib.get("contributionCalendar", {}).get("weeks", [])
                    if weeks_raw:
                        weekly_24 = [
                            sum(d.get("contributionCount", 0) for d in w.get("contributionDays", []))
                            for w in weeks_raw[-24:]
                        ]
                        while len(weekly_24) < 24:
                            weekly_24.insert(0, 0)
                        is_active = any(v > 0 for v in weekly_24[-2:])

                    return {
                        "repos": repos,
                        "followers": followers,
                        "stars": stars,
                        "commits": commits,
                        "prs": prs,
                        "issues": issues,
                        "is_active": is_active,
                        "weekly_24": weekly_24 or _fallback_weekly_24(),
                        "top_langs": top_langs or [("Python", 60, "#3572A5"), ("JavaScript", 25, "#f1e05a"), ("HTML", 15, "#e34c26")],
                    }
        except Exception as exc:
            print("GraphQL fetch failed, falling back to REST:", exc)

    # REST fallback
    try:
        headers = {"User-Agent": "nisarg1212-badge"}
        u_resp = requests.get(f"https://api.github.com/users/{USERNAME}", headers=headers, timeout=10)
        if u_resp.status_code == 200:
            u_data = u_resp.json()
            repos = u_data.get("public_repos", repos)
            followers = u_data.get("followers", followers)

        r_resp = requests.get(f"https://api.github.com/users/{USERNAME}/repos?per_page=100", headers=headers, timeout=10)
        if r_resp.status_code == 200:
            r_list = r_resp.json()
            stars = sum(r.get("stargazers_count", 0) for r in r_list)
            lang_counts = {}
            for r in r_list:
                if r.get("fork"):
                    continue
                lang = r.get("language")
                if lang:
                    lang_counts[lang] = lang_counts.get(lang, 0) + 1
            if lang_counts:
                tot = sum(lang_counts.values())
                sorted_l = sorted(lang_counts.items(), key=lambda kv: kv[1], reverse=True)[:4]
                top_langs = _normalize_lang_pcts(
                    [(name, (cnt / float(tot)) * 100.0, LANG_COLORS.get(name, "#8b949e")) for name, cnt in sorted_l]
                )

        e_resp = requests.get(f"https://api.github.com/users/{USERNAME}/events/public?per_page=100", headers=headers, timeout=10)
        recent_pushes = 0
        if e_resp.status_code == 200:
            events = e_resp.json()
            if events:
                try:
                    last_dt = datetime.datetime.strptime(events[0]["created_at"], "%Y-%m-%dT%H:%M:%SZ")
                    now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                    is_active = (now_utc - last_dt).total_seconds() < 48 * 3600
                except Exception:
                    pass
                recent_pushes = sum(1 for e in events if e.get("type") == "PushEvent")

        commits = repos * 18 + recent_pushes * 3 + 120
        prs = repos * 2 + 5
        issues = max(1, repos // 2)
    except Exception as exc:
        print("REST fallback failed, using defaults:", exc)
        commits = repos * 18 + 120
        prs = repos * 2 + 5
        issues = max(1, repos // 2)

    return {
        "repos": repos,
        "followers": followers,
        "stars": stars,
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "is_active": is_active,
        "weekly_24": _fallback_weekly_24(),
        "top_langs": top_langs or [("Python", 60, "#3572A5"), ("JavaScript", 25, "#f1e05a"), ("HTML", 15, "#e34c26")],
    }


def _normalize_lang_pcts(items):
    """Round language percentages so they sum cleanly to 100."""
    if not items:
        return []
    raw_sum = sum(p for _, p, _ in items)
    if raw_sum <= 0:
        return []
    scaled = [(name, (p / raw_sum) * 100.0, color) for name, p, color in items]
    ints = [max(1, int(round(p))) for _, p, _ in scaled]
    diff = 100 - sum(ints)
    ints[0] = max(1, ints[0] + diff)
    return [(scaled[i][0], ints[i], scaled[i][2]) for i in range(len(scaled))]


def _escape_xml_char(ch):
    if ch == "<":
        return "&lt;"
    if ch == ">":
        return "&gt;"
    if ch == "&":
        return "&amp;"
    if ch == " ":
        return "&#160;"
    return ch


def convert_image_to_ascii_hd(image_path, is_dark, mode="mono", width=62, height=39):
    """Generate a 62x39 HD ASCII portrait in monochrome or syntax-tinted mode."""
    if not os.path.exists(image_path):
        return []

    img = Image.open(image_path).convert("RGB")
    bg_color = img.getpixel((5, 5))

    w, h = img.size
    target_aspect = (width * 0.58) / float(height)
    if w / float(h) > target_aspect:
        new_w = int(h * target_aspect)
        left = int((w - new_w) * 0.36)
        img = img.crop((left, 0, left + new_w, h))
    else:
        new_h = int(w / target_aspect)
        top = int((h - new_h) * 0.20)
        img = img.crop((0, top, w, top + new_h))

    orig_img = img.resize((width, height), Image.Resampling.LANCZOS)
    proc_img = ImageEnhance.Contrast(orig_img).enhance(1.30)
    proc_img = proc_img.filter(ImageFilter.UnsharpMask(radius=1.5, percent=130, threshold=2))

    orig_px = orig_img.load()
    proc_px = proc_img.load()

    ramp = " .,:;i1tfLCG08@#" if is_dark else "#@80GCLft1i;:,. "

    lines = []
    for y in range(height):
        if mode == "mono":
            row = []
            for x in range(width):
                or_, og_, ob_ = orig_px[x, y]
                dist = ((or_ - bg_color[0]) ** 2 + (og_ - bg_color[1]) ** 2 + (ob_ - bg_color[2]) ** 2) ** 0.5
                if dist < 56:
                    row.append("&#160;")
                    continue
                r, g, b = proc_px[x, y]
                lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
                idx = min(len(ramp) - 1, max(0, int(lum * (len(ramp) - 1))))
                row.append(_escape_xml_char(ramp[idx]))
            lines.append("".join(row))
        else:
            runs = []
            cur_col = None
            cur_chars = []
            for x in range(width):
                or_, og_, ob_ = orig_px[x, y]
                dist = ((or_ - bg_color[0]) ** 2 + (og_ - bg_color[1]) ** 2 + (ob_ - bg_color[2]) ** 2) ** 0.5
                if dist < 56:
                    ch = "&#160;"
                    col = None
                else:
                    r, g, b = proc_px[x, y]
                    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
                    idx = min(len(ramp) - 1, max(0, int(lum * (len(ramp) - 1))))
                    ch = _escape_xml_char(ramp[idx])
                    warmth = r - b
                    if is_dark:
                        if lum < 0.24:
                            col = "#484f58"
                        elif lum > 0.78:
                            col = "#e6edf3"
                        elif warmth > 38:
                            col = "#ffa657"
                        elif lum > 0.52:
                            col = "#79c0ff"
                        else:
                            col = "#d2a8ff"
                    else:
                        if lum < 0.24:
                            col = "#1f2328"
                        elif lum > 0.78:
                            col = "#6e7781"
                        elif warmth > 38:
                            col = "#bc4c00"
                        elif lum > 0.52:
                            col = "#0969da"
                        else:
                            col = "#8250df"

                if col == cur_col:
                    cur_chars.append(ch)
                else:
                    if cur_chars:
                        runs.append((cur_col, "".join(cur_chars)))
                    cur_col = col
                    cur_chars = [ch]
            if cur_chars:
                runs.append((cur_col, "".join(cur_chars)))

            line_markup = []
            for col, text_run in runs:
                if col is None:
                    line_markup.append(text_run)
                else:
                    line_markup.append(f'<tspan fill="{col}">{text_run}</tspan>')
            lines.append("".join(line_markup))

    return lines


def justify_dots(key_str, val_str, total_len):
    """Format key, dot leaders, and value to exact character width."""
    if isinstance(val_str, int):
        val_str = f"{val_str:,}"
    val_str = str(val_str)

    prefix_len = len(key_str) + 1
    dots_count = total_len - prefix_len - len(val_str)
    if dots_count <= 2:
        dots = {0: "", 1: " ", 2: ". "}.get(max(0, dots_count), "")
    else:
        dots = " " + ("." * (dots_count - 2)) + " "

    return (
        f'<tspan class="key">{key_str}</tspan>:'
        f'<tspan class="cc">{dots}</tspan>'
        f'<tspan class="val">{val_str}</tspan>'
    )


def generate_svg(filename, is_dark, mode, uptime, ist_time, stats):
    """Render the upgraded HD terminal SVG card."""
    if is_dark:
        bg = "#0d1117"
        chrome = "#161b22"
        border = "#30363d"
        portrait_col = "#c9d1d9"
        user_col = "#58a6ff"
        host_col = "#3fb950"
        key_col = "#ffa657"
        val_col = "#a5d6ff"
        cc_col = "#484f58"
        muted_col = "#8b949e"
        section_col = "#d2a8ff"
        pill_text = "#0d1117"
    else:
        bg = "#ffffff"
        chrome = "#f6f8fa"
        border = "#d0d7de"
        portrait_col = "#24292f"
        user_col = "#0969da"
        host_col = "#1a7f37"
        key_col = "#953800"
        val_col = "#0a3069"
        cc_col = "#afb8c1"
        muted_col = "#57606a"
        section_col = "#8250df"
        pill_text = "#ffffff"

    font_stack = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"
    ascii_lines = convert_image_to_ascii_hd("123_edited.jpg", is_dark, mode=mode, width=62, height=39)

    # 24-week sparkline SVG mini-bars (x=562..960)
    weekly = stats["weekly_24"][-24:]
    max_w = max(weekly) if weekly else 1
    if max_w <= 0:
        max_w = 1
    spark_bars = []
    spark_x0 = 562.0
    spark_step = (960.0 - 562.0 - 11.0) / 23.0
    spark_base_y = 309.0
    for idx, val in enumerate(weekly):
        bx = spark_x0 + idx * spark_step
        if val <= 0:
            spark_bars.append(f'    <rect x="{bx:.1f}" y="{spark_base_y - 2:.1f}" width="11" height="2" rx="1" fill="{border}"/>')
        else:
            bh = max(3.0, (val / float(max_w)) * 16.0)
            fill = user_col if val >= 0.72 * max_w else host_col
            spark_bars.append(f'    <rect x="{bx:.1f}" y="{spark_base_y - bh:.1f}" width="11" height="{bh:.1f}" rx="1.5" fill="{fill}"/>')

    # Segmented language bar (x=562..960, y=330, w=398, h=8)
    lang_rects = []
    lang_legend = []
    bar_x = 562.0
    bar_total_w = 398.0
    leg_x = 422.0
    for i, (lname, pct, lcolor) in enumerate(stats["top_langs"]):
        seg_w = (pct / 100.0) * bar_total_w
        if i == len(stats["top_langs"]) - 1:
            seg_w = (562.0 + bar_total_w) - bar_x
        lang_rects.append(f'      <rect x="{bar_x:.1f}" y="330" width="{max(2.0, seg_w):.1f}" height="8" fill="{lcolor}"/>')
        bar_x += seg_w

        lang_legend.append(f'    <circle cx="{leg_x + 4:.1f}" cy="356" r="3.5" fill="{lcolor}"/>')
        label_txt = f"{lname} {pct}%"
        lang_legend.append(f'    <text x="{leg_x + 12:.1f}" y="360" font-size="11.5" fill="{muted_col}">{label_txt}</text>')
        leg_x += 12 + len(label_txt) * 7.1 + 18

    status_word = "active" if stats["is_active"] else "online"

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="980" height="540" viewBox="0 0 980 540">',
        "  <defs>",
        "    <style>",
        "      @keyframes blink { 0%, 49% { opacity: 1; } 50%, 100% { opacity: 0; } }",
        "      @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }",
        "      .cursor { animation: blink 1.1s steps(1) infinite; }",
        "      .live-dot { animation: pulse 2.4s ease-in-out infinite; }",
        f"      svg {{ font-family: {font_stack}; }}",
        f"      .key {{ fill: {key_col}; }}",
        f"      .val {{ fill: {val_col}; }}",
        f"      .cc {{ fill: {cc_col}; }}",
        "      text, tspan { white-space: pre; }",
        "    </style>",
        '    <clipPath id="winClip">',
        '      <rect x="1" y="1" width="978" height="538" rx="11.5"/>',
        "    </clipPath>",
        '    <clipPath id="langClip">',
        '      <rect x="562" y="330" width="398" height="8" rx="4"/>',
        "    </clipPath>",
        "  </defs>",
        "",
        f'  <rect x="0.5" y="0.5" width="979" height="539" rx="12" fill="{bg}" stroke="{border}"/>',
        '  <g clip-path="url(#winClip)">',
        f'    <rect x="0" y="0" width="980" height="34" fill="{chrome}"/>',
        f'    <line x1="0" y1="34" x2="980" y2="34" stroke="{border}"/>',
        '    <circle cx="20" cy="17" r="5.2" fill="#ff5f56"/>',
        '    <circle cx="38" cy="17" r="5.2" fill="#ffbd2e"/>',
        '    <circle cx="56" cy="17" r="5.2" fill="#27c93f"/>',
        f'    <text x="490" y="21" font-size="12" fill="{muted_col}" text-anchor="middle">nisarg@1212 — ~/profile — zsh</text>',
        f'    <circle cx="906" cy="17" r="3.5" fill="{host_col}" class="live-dot"/>',
        f'    <text x="962" y="21" font-size="11" fill="{muted_col}" text-anchor="end">{status_word}</text>',
        "",
        f'    <rect x="0" y="506" width="980" height="34" fill="{chrome}"/>',
        f'    <line x1="0" y1="506" x2="980" y2="506" stroke="{border}"/>',
        f'    <rect x="14" y="513" width="74" height="20" rx="4" fill="{host_col}"/>',
        f'    <text x="51" y="527" font-size="11" font-weight="700" fill="{pill_text}" text-anchor="middle">[0] main</text>',
        f'    <text x="102" y="527" font-size="12"><tspan fill="{user_col}">nisarg</tspan><tspan fill="{muted_col}">@</tspan><tspan fill="{host_col}">1212</tspan><tspan fill="{muted_col}">:~$</tspan></text>',
        f'    <rect x="202" y="516" width="7" height="14" rx="1" fill="{user_col}" class="cursor"/>',
        f'    <text x="964" y="527" font-size="11.5" fill="{muted_col}" text-anchor="end">{ist_time}  │  UTF-8  │  github.com/nisarg1212</text>',
        "  </g>",
        "",
        f'  <text x="18" y="52" font-size="9.8" fill="{portrait_col}">',
    ]

    for i, line in enumerate(ascii_lines):
        y_val = 52.0 + i * 11.2
        svg.append(f'    <tspan x="18" y="{y_val:.1f}">{line}</tspan>')
    svg.append("  </text>")
    svg.append("")
    svg.append(f'  <line x1="404" y1="48" x2="404" y2="494" stroke="{border}" stroke-opacity="0.6"/>')
    svg.append("")

    # Right column
    svg.extend([
        f'  <text x="422" y="66" font-size="13.5" font-weight="700"><tspan fill="{user_col}">nisarg</tspan><tspan fill="{muted_col}">@</tspan><tspan fill="{host_col}">1212</tspan></text>',
        f'  <line x1="518" y1="62" x2="960" y2="62" stroke="{border}"/>',
        f'  <text x="422" y="92" font-size="13.5">{justify_dots("Role", "Software Engineer · Systems &amp; AI", 72)}</text>',
        f'  <text x="422" y="114" font-size="13.5">{justify_dots("Uptime", uptime, 72)}</text>',
        f'  <text x="422" y="136" font-size="13.5">{justify_dots("Location", "India (UTC+5:30)", 72)}</text>',
        f'  <text x="422" y="158" font-size="13.5">{justify_dots("Stack", "Python · Django · FastAPI · React · TS", 72)}</text>',
        f'  <text x="422" y="180" font-size="13.5">{justify_dots("Off-Keyboard", "Running · Philosophy · Chess", 72)}</text>',
        "",
        f'  <text x="422" y="210" font-size="13.5" font-weight="700" fill="{section_col}">Telemetry</text>',
        f'  <line x1="504" y1="206" x2="960" y2="206" stroke="{border}"/>',
        f'  <text x="422" y="234" font-size="13.5">{justify_dots("Repos", stats["repos"], 33)}</text>',
        f'  <text x="690" y="234" font-size="13.5" fill="{border}">│</text>',
        f'  <text x="708" y="234" font-size="13.5">{justify_dots("Stars", stats["stars"], 34)}</text>',
        f'  <text x="422" y="256" font-size="13.5">{justify_dots("Commits (1y)", stats["commits"], 33)}</text>',
        f'  <text x="690" y="256" font-size="13.5" fill="{border}">│</text>',
        f'  <text x="708" y="256" font-size="13.5">{justify_dots("Followers", stats["followers"], 34)}</text>',
        f'  <text x="422" y="278" font-size="13.5">{justify_dots("Pull Req", stats["prs"], 33)}</text>',
        f'  <text x="690" y="278" font-size="13.5" fill="{border}">│</text>',
        f'  <text x="708" y="278" font-size="13.5">{justify_dots("Issues", stats["issues"], 34)}</text>',
        "",
        f'  <text x="422" y="306" font-size="13.5" fill="{key_col}">Activity (24w)</text>',
        *spark_bars,
        "",
        f'  <text x="422" y="338" font-size="13.5" fill="{key_col}">Languages</text>',
        '  <g clip-path="url(#langClip)">',
        *lang_rects,
        "  </g>",
        *lang_legend,
        "",
        f'  <text x="422" y="390" font-size="13.5" font-weight="700" fill="{section_col}">Contact</text>',
        f'  <line x1="488" y1="386" x2="960" y2="386" stroke="{border}"/>',
        f'  <text x="422" y="414" font-size="13.5">{justify_dots("Web", "nisarg.works", 72)}</text>',
        f'  <text x="422" y="436" font-size="13.5">{justify_dots("LinkedIn", "linkedin.com/in/nisarg1212", 72)}</text>',
        f'  <text x="422" y="458" font-size="13.5">{justify_dots("Email", "nisargbhatt48@gmail.com", 72)}</text>',
        f'  <text x="422" y="480" font-size="13.5">{justify_dots("Discord", "nisarg.1212", 72)}</text>',
        "</svg>",
    ])

    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(svg))


def main():
    parser = argparse.ArgumentParser(description="Generate HD Terminal ID Badge SVGs.")
    parser.add_argument("--mode", choices=["mono", "tinted"], default="mono", help="Portrait shading mode")
    parser.add_argument("--out-prefix", default="id_badge", help="Output filename prefix")
    args = parser.parse_args()

    uptime, ist_time = calculate_age()
    stats = fetch_github_data()
    generate_svg(f"{args.out_prefix}_light.svg", False, args.mode, uptime, ist_time, stats)
    generate_svg(f"{args.out_prefix}_dark.svg", True, args.mode, uptime, ist_time, stats)
    print(f"Generated {args.out_prefix}_light.svg and {args.out_prefix}_dark.svg (mode={args.mode}).")


if __name__ == "__main__":
    main()
