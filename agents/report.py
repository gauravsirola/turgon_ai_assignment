import csv
import html
import io
import json
import os
import sys

RUNS = "agents/runs"

CSS = """
:root { --bg:#fafaf8; --fg:#1c1c1a; --mute:#6b6b66; --card:#fff;
  --line:#e2e2dc; --code:#f3f3ef; --sql:#1f5fa8; --cls:#7a3fa0;
  --sub:#1d7a4a; --bad:#b3261e; --gen:#fff1cc; --genline:#d9a62e; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#141413; --fg:#ecece6; --mute:#9a9a92; --card:#1c1c1a;
    --line:#33332f; --code:#242421; --sql:#7db1ee; --cls:#c39be0;
    --sub:#6fcf9a; --bad:#f2918b; --gen:#3a2f10; --genline:#b8922f; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
  font:15px/1.5 system-ui, sans-serif; }
main { max-width:980px; margin:0 auto; padding:24px 16px 64px; }
h1 { font-size:22px; margin:0 0 4px; }
h2 { font-size:17px; margin:32px 0 10px; }
h3 { font-size:14px; margin:20px 0 8px; color:var(--mute); }
a { color:var(--sql); }
.sub { color:var(--mute); margin:0 0 16px; }
.chips { display:flex; flex-wrap:wrap; gap:8px; margin:12px 0; }
.chip { background:var(--card); border:1px solid var(--line);
  border-radius:8px; padding:6px 12px; }
.chip b { display:block; font-size:18px; }
.chip span { color:var(--mute); font-size:12px; }
.step, .say { background:var(--card); border:1px solid var(--line);
  border-radius:8px; padding:10px 12px; margin:8px 0; }
.say { color:var(--mute); font-style:italic; }
.gen { background:var(--gen); border-left:3px solid var(--genline);
  border-radius:4px; padding:6px 10px; margin:4px 0; }
body.nohl .gen { background:none; border-left-color:transparent; }
.think { white-space:pre-wrap; }
.lbl { font:600 11px ui-monospace, monospace; color:var(--mute);
  display:block; margin-bottom:2px; text-transform:uppercase; }
.tok { font-weight:400; color:var(--mute); font-size:12px; margin-left:8px; }
.bar { display:flex; flex-wrap:wrap; gap:8px; margin:12px 0; }
button { font:inherit; background:var(--card); color:var(--fg);
  border:1px solid var(--line); border-radius:8px; padding:6px 14px;
  cursor:pointer; }
button:hover { border-color:var(--genline); }
[hidden] { display:none !important; }
.tool { font:600 12px ui-monospace, monospace; border-radius:4px;
  padding:2px 8px; border:1px solid currentColor; }
.t-run_sql { color:var(--sql); } .t-classify { color:var(--cls); }
.t-submit { color:var(--sub); }
pre { background:var(--code); border-radius:6px; padding:10px;
  overflow-x:auto; font:12.5px/1.45 ui-monospace, monospace; margin:8px 0; }
details { margin-top:6px; }
summary { cursor:pointer; color:var(--mute); }
table { border-collapse:collapse; width:100%; font-size:13px; margin:8px 0; }
th, td { text-align:left; padding:4px 8px; border-bottom:1px solid var(--line);
  vertical-align:top; }
th { color:var(--mute); font-weight:600; }
.scroll { overflow-x:auto; max-height:420px; overflow-y:auto; }
.no { color:var(--bad); }
p { margin:6px 0; }
"""


def esc(x):
    return html.escape(str(x))


def table(rows, head=None):
    out = ["<div class=scroll><table>"]
    if head:
        out.append("<tr>" + "".join(f"<th>{esc(h)}</th>" for h in head)
                   + "</tr>")
    for r in rows:
        out.append("<tr>" + "".join(f"<td>{esc(c)}</td>" for c in r)
                   + "</tr>")
    return "".join(out) + "</table></div>"


def show(out):
    try:
        data = json.loads(out)
    except ValueError:
        return f"<pre>{esc(out)}</pre>"
    if not isinstance(data, list) or not data:
        return f"<pre>{esc(out)}</pre>"
    if isinstance(data[0], dict):
        head = list(data[0])
        return table([[r.get(k, "") for k in head] for r in data], head)
    return table(data)


def step(row):
    if "thinking" in row:
        return (f"<div class='gen think'><span class=lbl>thinking "
                f"(summary)</span>{esc(row['thinking'])}</div>")
    if "text" in row:
        return f"<div class='gen say'>{esc(row['text'])}</div>"
    tool, inp = row["tool"], row["input"]
    if tool == "run_sql":
        body = f"<pre>{esc(inp['query'])}</pre>"
    elif tool == "classify":
        col = inp.get("column") or inp.get("field")
        raw = f"{len(inp['counts'])} raw values, " if "counts" in inp else ""
        given = inp.get("targets")
        targets = (f"targets given: {esc(', '.join(given))}" if given
                   else "targets proposed by the classifier")
        body = f"<p>column <b>{esc(col)}</b>: {raw}{targets}</p>"
    else:
        body = "<p>final proposal, saved to this folder</p>"
    return (f"<div class=step><div class=gen><span class='tool "
            f"t-{esc(tool)}'>{esc(tool)}</span>{body}</div>"
            f"<details><summary>result sent back to the agent</summary>"
            f"{show(row['output'])}</details></div>")


def steps(run_dir):
    path = f"{run_dir}/transcript.jsonl"
    if not os.path.exists(path):
        return "<p>No transcript was recorded for this run.</p>"
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    use = {r["turn"]: r["usage"] for r in rows if "usage" in r}
    legend = ("<p class=sub><span class=gen>Highlighted</span> = tokens the "
              "agent generated: thinking summary, text, tool calls. "
              "Not highlighted = tool results sent back to it.")
    if not any("thinking" in r for r in rows):
        legend += " This run has no thinking summaries recorded."
    out, turn = [legend + "</p>"], None
    for r in rows:
        if "usage" in r:
            continue
        if r["turn"] != turn:
            turn = r["turn"]
            tok = ""
            if turn in use:
                u = use[turn] + [0, 0]
                tok = (f"<span class=tok>{u[0]} in, {u[2]} read from cache, "
                       f"{u[3]} written to cache, {u[1]} generated</span>")
            out.append(f"<h3>Turn {turn + 1}{tok}</h3>")
            if use and turn in quiet(rows, use):
                out.append("<p class=sub>No thinking or text this turn, "
                           "only tool calls.</p>")
        out.append(step(r))
    return "".join(out)


def quiet(rows, use):
    gen = {r["turn"] for r in rows if "thinking" in r or "text" in r}
    return [t for t in use if t not in gen]


def setup(run_dir):
    path = f"{run_dir}/config.json"
    if not os.path.exists(path):
        return "<p>Prompt and tools were not recorded for this run.</p>"
    c = json.load(open(path))
    tools = "".join(
        f"<div class=step><span class='tool t-{esc(t['name'])}'>"
        f"{esc(t['name'])}</span><p>{esc(t['description'])}</p>"
        f"<pre>{esc(json.dumps(t['input_schema'], indent=1))}</pre></div>"
        for t in c["tools"])
    return (f"<p class=sub>model {esc(c['model'])} · max_tokens "
            f"{esc(c['max_tokens'])} · thinking "
            f"{esc(json.dumps(c['thinking']))}"
            f"</p><div class=bar>"
            "<button onclick=\"tog('p-sys')\">System prompt</button>"
            "<button onclick=\"tog('p-tools')\">Tool schemas</button>"
            "<button onclick=\"tog('p-first')\">First message</button>"
            "</div>"
            f"<div id=p-sys hidden><pre>{esc(c['system'])}</pre></div>"
            f"<div id=p-tools hidden>{tools}</div>"
            f"<div id=p-first hidden><pre>"
            f"{esc(c.get('first_message', 'not recorded'))}</pre></div>")


def outputs(run_dir):
    out = []
    ext = (".md", ".sql", ".yaml", ".csv")
    names = sorted((n for n in os.listdir(run_dir) if n.endswith(ext)),
                   key=lambda n: (ext.index(os.path.splitext(n)[1]), n))
    for name in names:
        path = f"{run_dir}/{name}"
        text = open(path, encoding="utf-8").read()
        if name.endswith("crosswalk.csv"):
            rows = list(csv.reader(io.StringIO(text)))
            body = table(rows[1:], rows[0])
        elif name == "questions.md":
            body = "".join(f"<p>{esc(x)}</p>" for x in text.split("\n") if x)
        else:
            body = f"<pre>{esc(text)}</pre>"
        out.append(f"<details open><summary><b>{name}</b></summary>"
                   f"{body}</details>")
    return "".join(out) or "<p>No proposal was submitted.</p>"


def chip(value, label):
    return f"<div class=chip><b>{esc(value)}</b><span>{esc(label)}</span></div>"


def page(run_dir):
    s = json.load(open(f"{run_dir}/summary.json"))
    lim = s.get("limits", ["-", "-", "-"])
    ok = "yes" if s.get("submitted") else "<span class=no>no</span>"
    chips = (chip(s["turns"], f"turns (max {lim[0]})")
             + chip(f"{s['seconds']} s", f"time (max {lim[1]} s)")
             + chip(f"${s['usd']}", f"cost (max ${lim[2]})")
             + (chip(s["output_tokens"], "tokens generated")
                if "output_tokens" in s else "")
             + (chip(s["cache_read_tokens"], "tokens read from cache")
                if "cache_read_tokens" in s else "")
             + f"<div class=chip><b>{ok}</b><span>proposal submitted</span>"
             "</div>")
    note = f"<p class=sub>{esc(s['note'])}</p>" if "note" in s else ""
    name = os.path.basename(run_dir)
    return (f"<!doctype html><html lang=en><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,"
            f"initial-scale=1'><title>Agent run {esc(name)}</title>"
            f"<style>{CSS}</style><main>"
            f"<p><a href=../index.html>all runs</a></p>"
            f"<h1>Contract agent run</h1>"
            f"<p class=sub>{esc(s['table'])} · {esc(s['model'])} · "
            f"{esc(name)}</p>{note}<div class=chips>{chips}</div>"
            f"<h2>Setup sent to the agent</h2>{setup(run_dir)}"
            f"<h2>Steps</h2><div class=bar><button onclick=\"hl()\">"
            f"Toggle highlight</button></div>{steps(run_dir)}"
            f"<h2>Output</h2>{outputs(run_dir)}</main>"
            "<script>function tog(i){var e=document.getElementById(i);"
            "var open=e.hidden;"
            "['p-sys','p-tools','p-first'].forEach(function(p){"
            "var x=document.getElementById(p);if(x)x.hidden=true});"
            "e.hidden=!open}function hl(){document.body.classList."
            "toggle('nohl')}</script></html>")


def index():
    rows = []
    for name in sorted(os.listdir(RUNS), reverse=True):
        path = f"{RUNS}/{name}/summary.json"
        if not os.path.exists(path):
            continue
        s = json.load(open(path))
        rows.append([f"<a href='{esc(name)}/report.html'>{esc(name)}</a>",
                     esc(s["turns"]), esc(f"{s['seconds']} s"),
                     esc(f"${s['usd']}"),
                     "yes" if s.get("submitted") else "no"])
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>"
                   for r in rows)
    head = "".join(f"<th>{h}</th>" for h in
                   ("run", "turns", "time", "cost", "submitted"))
    open(f"{RUNS}/index.html", "w", encoding="utf-8").write(
        "<!doctype html><html lang=en><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>Agent runs</title><style>{CSS}</style><main>"
        f"<h1>Agent runs</h1><table><tr>{head}</tr>{body}</table>"
        "</main></html>")


def render(run_dir):
    open(f"{run_dir}/report.html", "w", encoding="utf-8").write(page(run_dir))
    index()


if __name__ == "__main__":
    for name in sorted(os.listdir(RUNS)):
        if os.path.exists(f"{RUNS}/{name}/summary.json"):
            render(f"{RUNS}/{name}")
            print("wrote", f"{RUNS}/{name}/report.html")
    print("wrote", f"{RUNS}/index.html")
