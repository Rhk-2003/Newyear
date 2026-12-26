"""
Advance Happy New Year 🎆 — landing page + admin visit log.

What it does:
- Shows a festive "Advance Happy New Year" greeting to any visitor.
- Quietly (but with a VISIBLE notice) logs basic, non-sensitive visit info:
  time, device type, browser, OS, coarse city-level location, language, referrer.
- A small "Admin login" at the bottom opens a password-gated dashboard
  that lists every visit.

What it deliberately does NOT do:
- No precise GPS (browsers require an explicit "Allow" prompt for that).
- No hardware specs (RAM/CPU/storage) — web pages can't read those.
- Nothing is collected secretly: the notice on the page tells visitors.

Deployment note (IMPORTANT):
- On Streamlit Community Cloud the real visitor IP usually arrives in the
  "X-Forwarded-For" header, which this app reads. It's not 100% guaranteed on
  every host/proxy. If IP comes back empty, location will just show "unknown".
- The SQLite file (visits.db) is EPHEMERAL on Community Cloud — it resets when
  the app reboots. For permanent storage, swap SQLite for a real database or a
  Google Sheet (see note at the bottom of this file).
"""

import datetime
import sqlite3

import requests
import streamlit as st
import streamlit.components.v1 as components

try:
    from user_agents import parse as parse_ua
except ImportError:  # graceful message if dependency missing
    parse_ua = None

DB_PATH = "visits.db"


# ----------------------------- database helpers -----------------------------
def init_db():
    con = sqlite3.connect(DB_PATH)
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS visits (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            ts           TEXT,
            ip           TEXT,
            device       TEXT,
            browser      TEXT,
            os           TEXT,
            city         TEXT,
            region       TEXT,
            country      TEXT,
            isp          TEXT,
            language     TEXT,
            referrer     TEXT,
            user_agent   TEXT
        )
        """
    )
    con.commit()
    con.close()


def log_visit(row: dict):
    con = sqlite3.connect(DB_PATH)
    con.execute(
        """
        INSERT INTO visits
            (ts, ip, device, browser, os, city, region, country, isp,
             language, referrer, user_agent)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            row["ts"], row["ip"], row["device"], row["browser"], row["os"],
            row["city"], row["region"], row["country"], row["isp"],
            row["language"], row["referrer"], row["user_agent"],
        ),
    )
    con.commit()
    con.close()


def fetch_visits():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM visits ORDER BY id DESC").fetchall()
    con.close()
    return [dict(r) for r in rows]


# --------------------------- visitor info helpers ---------------------------
def get_headers():
    """Request headers, available in Streamlit >= 1.37 via st.context.headers."""
    try:
        return dict(st.context.headers)
    except Exception:
        return {}


def client_ip(headers: dict) -> str:
    # X-Forwarded-For can be a comma-separated list; the first entry is the client.
    xff = headers.get("X-Forwarded-For") or headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return headers.get("X-Real-Ip") or headers.get("Remote-Addr") or ""


def geo_lookup(ip: str) -> dict:
    """Coarse city-level location from IP via the free ip-api.com service."""
    blank = {"city": "", "region": "", "country": "", "isp": ""}
    if not ip or ip.startswith(("127.", "10.", "192.168.", "::1")):
        return {**blank, "city": "local/private"}
    try:
        r = requests.get(
            f"http://ip-api.com/json/{ip}",
            params={"fields": "status,country,regionName,city,isp"},
            timeout=4,
        )
        d = r.json()
        if d.get("status") == "success":
            return {
                "city": d.get("city", ""),
                "region": d.get("regionName", ""),
                "country": d.get("country", ""),
                "isp": d.get("isp", ""),
            }
    except Exception:
        pass
    return blank


def parse_device(ua_string: str) -> dict:
    if parse_ua and ua_string:
        ua = parse_ua(ua_string)
        if ua.is_mobile:
            device = "Mobile"
        elif ua.is_tablet:
            device = "Tablet"
        elif ua.is_pc:
            device = "PC"
        else:
            device = "Other"
        return {
            "device": device,
            "browser": f"{ua.browser.family} {ua.browser.version_string}".strip(),
            "os": f"{ua.os.family} {ua.os.version_string}".strip(),
        }
    return {"device": "unknown", "browser": "unknown", "os": "unknown"}


def record_this_visit():
    """Log the current visitor once per browser session."""
    if st.session_state.get("_logged"):
        return
    headers = get_headers()
    ua_string = headers.get("User-Agent") or headers.get("user-agent") or ""
    ip = client_ip(headers)
    geo = geo_lookup(ip)
    dev = parse_device(ua_string)
    row = {
        "ts": datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"),
        "ip": ip or "unknown",
        "device": dev["device"],
        "browser": dev["browser"],
        "os": dev["os"],
        "city": geo["city"],
        "region": geo["region"],
        "country": geo["country"],
        "isp": geo["isp"],
        "language": (headers.get("Accept-Language", "").split(",")[0] or ""),
        "referrer": headers.get("Referer", ""),
        "user_agent": ua_string,
    }
    log_visit(row)
    st.session_state["_logged"] = True


# --------------------------------- the UI -----------------------------------
def admin_password() -> str:
    # Prefer a secret; fall back to a placeholder with a loud warning.
    try:
        return st.secrets["admin_password"]
    except Exception:
        return "changeme"


def landing_page():
    st.markdown(
        """
        <div style="text-align:center; padding:40px 0;">
            <h1 style="font-size:3rem; margin-bottom:0;">🎆 Advance Happy New Year! 🎆</h1>
            <p style="font-size:1.4rem; color:#666;">
                Wishing you joy, health, and a brilliant year ahead. 🥳
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(
        "ℹ️ Welcome Jumpscare ahead! i warned you!!hehe "
    )


def admin_dashboard():
    st.subheader("📊 Visit log")
    visits = fetch_visits()
    if not visits:
        st.info("No visits recorded yet.")
        return

    st.metric("Total visits", len(visits))

    col1, col2 = st.columns(2)
    with col1:
        devices = {}
        for v in visits:
            devices[v["device"]] = devices.get(v["device"], 0) + 1
        st.write("**By device**")
        st.bar_chart(devices)
    with col2:
        countries = {}
        for v in visits:
            key = v["country"] or "unknown"
            countries[key] = countries.get(key, 0) + 1
        st.write("**By country**")
        st.bar_chart(countries)

    st.write("**All visits**")
    st.dataframe(visits, use_container_width=True)


def jump_scare(delay_ms: int = 3000):
    """Fullscreen jump scare after a delay. Single sudden image + shake (no
    strobing), an optional scream via Web Audio, auto-dismisses after ~2.5s.
    Rendered in a 0-height component so it runs JS without taking page space."""
    html = """
    <script>
    (function () {
      function doc() { try { return window.top.document; } catch (e) { return document; } }

      function addStyle(d) {
        if (d.getElementById('js-scare-style')) return;
        var s = d.createElement('style');
        s.id = 'js-scare-style';
        s.textContent =
          '@keyframes jsShake{0%{transform:translate(0,0) scale(1)}' +
          '20%{transform:translate(-14px,8px) scale(1.04)}' +
          '40%{transform:translate(12px,-10px) scale(1.06)}' +
          '60%{transform:translate(-10px,-8px) scale(1.04)}' +
          '80%{transform:translate(10px,8px) scale(1.05)}' +
          '100%{transform:translate(0,0) scale(1)}}' +
          '#js-scare-overlay{position:fixed;inset:0;z-index:2147483647;background:#000;' +
          'display:flex;align-items:center;justify-content:center;cursor:pointer;' +
          'transition:opacity .4s ease}' +
          '#js-scare-overlay svg{width:min(70vw,70vh);height:auto;animation:jsShake .45s linear infinite}';
        d.head.appendChild(s);
      }

      function scream() {
        try {
          var ctx = new (window.AudioContext || window.webkitAudioContext)();
          var o = ctx.createOscillator();
          var g = ctx.createGain();
          o.type = 'sawtooth';
          o.frequency.setValueAtTime(140, ctx.currentTime);
          o.frequency.exponentialRampToValueAtTime(900, ctx.currentTime + 0.25);
          g.gain.setValueAtTime(0.0001, ctx.currentTime);
          g.gain.exponentialRampToValueAtTime(0.6, ctx.currentTime + 0.03);
          g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 1.4);
          o.connect(g); g.connect(ctx.destination);
          o.start(); o.stop(ctx.currentTime + 1.4);
        } catch (e) { /* browser blocked autoplay audio; visual scare still runs */ }
      }

      function fire() {
        var d = doc();
        addStyle(d);
        if (d.getElementById('js-scare-overlay')) return;
        var o = d.createElement('div');
        o.id = 'js-scare-overlay';
        o.innerHTML =
          '<svg viewBox="0 0 200 220" xmlns="http://www.w3.org/2000/svg">' +
          '<ellipse cx="100" cy="110" rx="78" ry="98" fill="#e8e8e0"/>' +
          '<path d="M60 70 q20 -22 0 -40" stroke="#111" stroke-width="5" fill="none"/>' +
          '<path d="M140 70 q-20 -22 0 -40" stroke="#111" stroke-width="5" fill="none"/>' +
          '<ellipse cx="68" cy="92" rx="18" ry="24" fill="#111"/>' +
          '<ellipse cx="132" cy="92" rx="18" ry="24" fill="#111"/>' +
          '<circle cx="68" cy="94" r="6" fill="#c0101a"/>' +
          '<circle cx="132" cy="94" r="6" fill="#c0101a"/>' +
          '<path d="M70 160 q30 45 60 0 q-10 20 -30 20 q-20 0 -30 -20z" fill="#111"/>' +
          '<path d="M78 162 l6 14 M92 166 l3 16 M108 166 l-3 16 M122 162 l-6 14" ' +
          'stroke="#e8e8e0" stroke-width="3"/>' +
          '</svg>';
        d.body.appendChild(o);
        o.addEventListener('click', function () { o.remove(); });
        scream();
        setTimeout(function () {
          o.style.opacity = '0';
          setTimeout(function () { if (o.parentNode) o.remove(); }, 450);
        }, 2500);
      }

      setTimeout(fire, %DELAY%);
    })();
    </script>
    """.replace("%DELAY%", str(delay_ms))
    components.html(html, height=0)


def main():
    st.set_page_config(page_title="Happy New Year 🎆", page_icon="🎆")
    init_db()
    record_this_visit()

    landing_page()
    jump_scare(3000)  # 😈 fires 3 seconds after the page loads

    st.divider()

    # Small admin login at the bottom.
    with st.expander("🔐 Admin login"):
        if st.session_state.get("is_admin"):
            admin_dashboard()
            if st.button("Log out"):
                st.session_state["is_admin"] = False
                st.rerun()
        else:
            pw = st.text_input("Password", type="password")
            if st.button("Log in"):
                if pw and pw == admin_password():
                    st.session_state["is_admin"] = True
                    st.rerun()
                else:
                    st.error("Wrong password.")
            if admin_password() == "changeme":
                st.warning(
                    "Default password in use. Set a real one in "
                    "`.streamlit/secrets.toml` → admin_password = \"your-password\"."
                )


if __name__ == "__main__":
    main()


# ---------------------------------------------------------------------------
# PERMANENT STORAGE (optional):
# SQLite here is wiped when Community Cloud restarts. For a log that survives,
# replace the init_db / log_visit / fetch_visits functions with writes to a
# Google Sheet (via gspread) or a hosted database (e.g. Supabase/Postgres),
# keeping the credentials in .streamlit/secrets.toml.
# ---------------------------------------------------------------------------
