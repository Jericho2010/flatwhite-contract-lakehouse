#!/usr/bin/env python3
"""Record 4 live 1080p Databricks screen clips for Kōwhai Wave 4B.

opencli browser + wmctrl + ffmpeg x11grab on DISPLAY=:0
(same workstation pattern as the-agentic-ea-video-production).
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "video" / "assets" / "live_recordings"
OUT_DIR.mkdir(parents=True, exist_ok=True)

LIVE = json.loads((ROOT / ".live_ids.json").read_text())
HOST = (os.environ.get("DATABRICKS_HOST") or LIVE["workspace_host"]).rstrip("/")
JOB_ID = LIVE["job_id"]
RUN_ID = LIVE["job_run_id"]
PIPELINE_ID = LIVE["pipeline_id"]
GENIE_ID = LIVE["genie_space_id"]
APP_URL = LIVE["app_url"]


def _workspace_org_id() -> str:
    """Resolve Databricks `?o=` org id from live IDs / env — never hardcode."""
    for key in ("workspace_org_id", "org_id", "workspace_id"):
        val = LIVE.get(key) or os.environ.get(key.upper())
        if val:
            return str(val)
    for url in (LIVE.get("run_url"), APP_URL, os.environ.get("DATABRICKS_HOST")):
        if not url:
            continue
        qs = parse_qs(urlparse(str(url)).query)
        if qs.get("o"):
            return qs["o"][0]
        m = re.search(r"-(\d{10,})\.aws\.databricksapps\.com", str(url))
        if m:
            return m.group(1)
    raise RuntimeError(
        "Missing workspace org id: set LIVE['workspace_org_id'] / env, "
        "or include ?o=… in .live_ids.json run_url"
    )


WORKSPACE_ORG_ID = _workspace_org_id()

SESSION = "kowhai"
CHROME_WID = "0x03a00004"
DISPLAY = ":0.0"


def sh(cmd: str, check: bool = False, timeout: int | None = 120) -> subprocess.CompletedProcess:
    print(f"  $ {cmd[:170]}")
    return subprocess.run(
        cmd,
        shell=True,
        check=check,
        timeout=timeout,
        capture_output=True,
        text=True,
    )


def oc(cmd_suffix: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return sh(f"opencli browser {SESSION} {cmd_suffix}", timeout=timeout)


def focus_chrome() -> None:
    sh(f"wmctrl -i -a {CHROME_WID}")
    sh(f"wmctrl -i -r {CHROME_WID} -e 0,0,0,1920,1080")
    sh(f"xdotool windowactivate --sync {CHROME_WID}")
    time.sleep(0.6)


def dismiss_opencli_banner() -> None:
    oc(
        "eval "
        + json.dumps(
            "(() => { const b=[...document.querySelectorAll('button')].find(e => "
            "(e.textContent||'').trim()==='Cancel'); "
            "if(b){b.click(); return true;} return false; })()"
        )
    )
    time.sleep(0.4)


def wait_until(predicate_js: str, tries: int = 20, pause: float = 1.0) -> bool:
    for _ in range(tries):
        r = oc("eval " + json.dumps(predicate_js))
        out = (r.stdout or "") + (r.stderr or "")
        if "true" in out.lower() and "false" not in out.split("true")[0][-20:].lower():
            # crude: look for JSON true result
            if (
                '"result": true' in out
                or out.strip().endswith("true")
                or "\ntrue\n" in out
                or out.rstrip().endswith("true")
            ):
                return True
        if '"result":true' in out.replace(" ", ""):
            return True
        # opencli often prints the result alone
        for line in out.splitlines():
            if line.strip() in {"true", "True", '{"result":true}', "true,"}:
                return True
            if line.strip().startswith("{") and '"result": true' in line:
                return True
        time.sleep(pause)
    return False


def start_ffmpeg(path: Path) -> subprocess.Popen:
    if path.exists():
        path.unlink()
    cmd = [
        "ffmpeg", "-y",
        "-f", "x11grab", "-draw_mouse", "1",
        "-framerate", "30", "-video_size", "1920x1080",
        "-i", DISPLAY,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
        "-pix_fmt", "yuv420p",
        str(path),
    ]
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop_ffmpeg(proc: subprocess.Popen) -> None:
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3)


def finalize(raw: Path, out: Path, duration: float) -> None:
    """Trim/normalize to exact duration @ 1920x1080 yuv420p."""
    sh(
        f"ffmpeg -y -ss 0 -t {duration} -i {raw} "
        f"-vf 'fps=30,scale=1920:1080:flags=lanczos' "
        f"-c:v libx264 -pix_fmt yuv420p -movflags +faststart {out}",
        check=True,
        timeout=180,
    )
    print(f"  ✓ {out.name} ({out.stat().st_size:,} bytes)")


def scroll_slow(steps: int = 3, amount: int = 280, pause: float = 0.45) -> None:
    for _ in range(steps):
        oc(f"scroll down {amount}")
        time.sleep(pause)


def record(name: str, duration: float, preflight, action) -> Path:
    out = OUT_DIR / name
    raw = Path(f"/tmp/raw_{name}")
    focus_chrome()
    print(f"  -> preflight {name}")
    preflight()
    dismiss_opencli_banner()
    time.sleep(0.5)
    print(f"  -> rolling ffmpeg {duration}s")
    proc = start_ffmpeg(raw)
    time.sleep(0.8)
    try:
        action()
        # keep capturing through target duration
        time.sleep(0.3)
    finally:
        # ensure minimum capture window
        time.sleep(0.2)
        stop_ffmpeg(proc)
    finalize(raw, out, duration)
    return out


# ---- clip recipes ---------------------------------------------------------


def pre_job():
    oc(f"open '{HOST}/jobs/{JOB_ID}/runs/{RUN_ID}?o={WORKSPACE_ORG_ID}'")
    time.sleep(5)
    wait_until(
        "(() => !!document.querySelector(\"a[title='bootstrap_and_ingest']\"))()",
        tries=15,
        pause=0.8,
    )


def act_job():
    for title in (
        "bootstrap_and_ingest",
        "run_coffee_medallion_pipeline",
        "apply_uc_governance_and_metrics",
        "verify_odcs_contracts_wheel",
    ):
        oc(f"hover \"a[title='{title}']\"")
        time.sleep(0.85)
    scroll_slow(3, 260, 0.4)
    oc("hover \"a[title='verify_odcs_contracts_wheel']\"")
    time.sleep(0.8)


def pre_pipeline():
    oc(f"open '{HOST}/pipelines/{PIPELINE_ID}?o={WORKSPACE_ORG_ID}'")
    time.sleep(6)
    # Wait for graph / dataset list text
    ok = wait_until(
        "(() => { const t=document.body.innerText||''; "
        "return t.includes('silver_fridge') || t.includes('quarantine') || t.includes('Graph') "
        "|| t.includes('Dataset') || t.includes('bronze_'); })()",
        tries=25,
        pause=1.0,
    )
    print(f"  pipeline loaded={ok}")
    time.sleep(2)


def act_pipeline():
    for label in ("silver_fridge_telemetry", "quarantine_fridge_telemetry", "quarantine_orders"):
        js = (
            "(() => { const n=[...document.querySelectorAll('div,span,a,button,g,text')].find(e => "
            f"(e.textContent||'').trim()==='{label}'); "
            "if(n){n.scrollIntoView({block:'center'}); n.dispatchEvent(new MouseEvent('click',"
            "{bubbles:true,cancelable:true,view:window})); return true;} return false; })()"
        )
        oc("eval " + json.dumps(js))
        time.sleep(1.4)
    scroll_slow(3, 240, 0.4)


def pre_genie_uc():
    oc(
        f"open '{HOST}/explore/data/workspace/silver_coffee/silver_loyalty_members"
        f"?o={WORKSPACE_ORG_ID}'"
    )
    time.sleep(5)
    wait_until(
        "(() => { const t=document.body.innerText||''; "
        "return t.includes('customer_email') || t.includes('Sample') "
        "|| t.includes('silver_loyalty'); })()",
        tries=20,
        pause=1.0,
    )
    oc(
        "eval "
        + json.dumps(
            "(() => { const b=[...document.querySelectorAll('button')].find(e => "
            "(e.textContent||'').includes('Sample')); if(b) b.click(); return !!b; })()"
        )
    )
    time.sleep(3)


def act_genie_uc():
    scroll_slow(3, 220, 0.4)
    # Switch to Genie mid-clip
    oc(f"open '{HOST}/genie/rooms/{GENIE_ID}?o={WORKSPACE_ORG_ID}'")
    time.sleep(4)
    wait_until(
        "(() => (document.body.innerText||'').toLowerCase().includes('genie') || "
        "(document.body.innerText||'').includes('Ask'))()",
        tries=12,
        pause=0.8,
    )
    oc(
        "eval "
        + json.dumps(
            "(() => { const b=[...document.querySelectorAll('button,[role=button],div')]"
            ".find(e => {"
            " const t=(e.textContent||'').toLowerCase();"
            " return t.includes('flat white') || t.includes('fridge') || t.includes('quarantine');"
            "}); if(b){b.click(); return (b.textContent||'').slice(0,60);} return 'none'; })()"
        )
    )
    time.sleep(2.0)
    scroll_slow(2, 180, 0.4)


def pre_app():
    oc(f"open '{APP_URL}'")
    time.sleep(6)
    wait_until(
        "(() => !!document.querySelector(\"button.tab[data-tab='pulse']\") || "
        "(document.body.innerText||'').includes('Kōwhai') || "
        "(document.body.innerText||'').includes('Live'))()",
        tries=20,
        pause=1.0,
    )
    time.sleep(1.5)


def act_app():
    for tab in ("pulse", "glass", "audit", "genie"):
        oc(f"click \"button.tab[data-tab='{tab}']\"")
        time.sleep(1.5)
        scroll_slow(1, 240, 0.35)
        if tab == "glass":
            scroll_slow(2, 280, 0.4)
        if tab == "audit":
            oc(
                "eval "
                + json.dumps(
                    "(() => { const note=document.querySelector('textarea');"
                    " if(note){note.focus(); note.value='Wave4 live triage: FRG-ALERT-001 "
                    "warm Auckland milk checked.';"
                    " note.dispatchEvent(new Event('input',{bubbles:true}));}"
                    " const btn=[...document.querySelectorAll('button')].find(b => {"
                    "  const t=(b.textContent||'').toLowerCase();"
                    "  return t.includes('submit') || t.includes('log') || t.includes('triage');"
                    " }); if(btn) btn.click(); return !!note; })()"
                )
            )
            time.sleep(1.6)
        if tab == "genie":
            oc(
                "eval "
                + json.dumps(
                    "(() => { const q=document.querySelector('textarea,input[type=text]');"
                    " if(q){q.focus(); q.value='Which fridges are in cold-chain alert right now?';"
                    " q.dispatchEvent(new Event('input',{bubbles:true}));}"
                    " const btn=[...document.querySelectorAll('button')].find(b =>"
                    " (b.textContent||'').toLowerCase().includes('ask'));"
                    " if(btn) btn.click(); return !!q; })()"
                )
            )
            time.sleep(2.0)
    oc("click \"button.tab[data-tab='pulse']\"")
    time.sleep(1.0)


def probe(path: Path) -> dict:
    r = sh(
        f"ffprobe -v error -select_streams v:0 "
        f"-show_entries stream=width,height,pix_fmt,duration,codec_name -of json {path}"
    )
    return (json.loads(r.stdout or "{}").get("streams") or [{}])[0]


def sample_jpg(path: Path, ss: float = 3.0) -> Path:
    jpg = Path(f"/tmp/{path.stem}_sample.jpg")
    sh(f"ffmpeg -y -ss {ss} -i {path} -frames:v 1 -q:v 3 {jpg}", timeout=60)
    return jpg


def main() -> int:
    focus_chrome()
    oc("bind")
    time.sleep(0.4)

    plan = [
        ("live_job_dag.mp4", 7.5, pre_job, act_job),
        ("live_pipeline_dag.mp4", 7.5, pre_pipeline, act_pipeline),
        ("live_genie_uc.mp4", 7.5, pre_genie_uc, act_genie_uc),
        ("live_barista_app.mp4", 14.5, pre_app, act_app),
    ]
    for name, dur, pre, act in plan:
        print(f"\n===== RECORD {name} =====")
        record(name, dur, pre, act)

    print("\n===== VERIFY =====")
    for name, dur, _, _ in plan:
        path = OUT_DIR / name
        meta = probe(path)
        jpg = sample_jpg(path, ss=min(3.0, dur / 2))
        print(
            f"{name}: {meta.get('width')}x{meta.get('height')} {meta.get('pix_fmt')} "
            f"{meta.get('codec_name')} dur={meta.get('duration')} size={path.stat().st_size:,} "
            f"jpg={jpg.stat().st_size if jpg.exists() else 0}"
        )
        assert meta.get("width") == 1920 and meta.get("height") == 1080
        assert meta.get("pix_fmt") == "yuv420p"
        assert float(meta.get("duration") or 0) > 5.0
        assert path.stat().st_size > 50_000
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
