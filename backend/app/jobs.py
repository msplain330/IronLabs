"""Work shared by the API (sync now / test email) and the background worker."""
import logging
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from html import escape
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import metrics
from .config import get_settings
from .integrations import strava, whoop
from .integrations.common import IntegrationError, http_client
from .models import Connection, PlannedSession, Profile, RecoveryDay, User
from .services import active_plan

log = logging.getLogger("training_hub.jobs")


# ---------------- sync ----------------
def sync_user(db: Session, user_id: int, http: httpx.Client | None = None) -> list[str]:
    s = get_settings()
    own = http is None
    http = http or http_client()
    msgs: list[str] = []
    try:
        conns = {c.provider: c for c in db.scalars(select(Connection).where(Connection.user_id == user_id))}
        # Strava first, so WHOOP can attach strain to the activities it just imported.
        if "strava" in conns and s.strava_enabled:
            msgs.append(_run(db, conns["strava"], lambda: strava.sync(db, conns["strava"], http)))
        if "whoop" in conns and s.whoop_enabled:
            msgs.append(_run(db, conns["whoop"], lambda: whoop.sync(db, conns["whoop"], http, "strava" in conns)))
    finally:
        if own:
            http.close()
    return msgs


def _run(db: Session, conn: Connection, fn) -> str:
    try:
        return fn()
    except (IntegrationError, httpx.HTTPError, RuntimeError) as e:
        db.rollback()
        conn = db.get(Connection, conn.id)
        conn.last_error = str(e)[:500]
        db.commit()
        log.warning("sync failed user=%s provider=%s: %s", conn.user_id, conn.provider, e)
        return f"{conn.provider.title()} error: {e}"


def sync_all(db: Session) -> None:
    user_ids = {c.user_id for c in db.scalars(select(Connection))}
    for uid in user_ids:
        sync_user(db, uid)


# ---------------- weekly email ----------------
def weekly_email_html(db: Session, user: User) -> tuple[str, str]:
    p = db.get(Profile, user.id)
    today = metrics.today_for(p)
    plan = active_plan(db, user.id, today)
    weeks = metrics.weekly_summary(db, user.id, plan, today, metrics.paces(p)["mp_seconds"])
    w = next((x for x in weeks if x["current"]), None) or (weeks[-1] if weeks and today > date_of(weeks[-1]["end"]) else (weeks[0] if weeks else None))
    rows: list[tuple[str, str]] = []
    if w and plan == "marathon":
        title = f"Marathon week {w['week']} ({w['phase']})"
        rows += [("Run miles", f"{w['run_mi']:g} of {w['planned_run_mi']:g} planned" + (f" ({round(w['pct'] * 100)}%)" if w["pct"] is not None else "")),
                 ("Longest run", f"{w['longest_run_mi']:g} mi (planned {w['planned_long_mi']:g})"),
                 ("Bike / swim", f"{w['bike_mi']:g} mi bike, {w['swim_yd']:,} yd swim"),
                 ("Strength sessions", str(w["strength_sessions"]))]
        subject = f"{title}: {w['run_mi']:g} / {w['planned_run_mi']:g} mi"
    elif w:
        title = f"Ironman week {w['week']} ({w['phase']})"
        rows += [("Hours", f"{w['hours']:g} of about {w['planned_hours']:g} planned"),
                 ("Swim", f"{w['swim_yd']:,} of {w['planned_swim_yd']:,} yd"),
                 ("Bike", f"{w['bike_mi']:g} mi ({w['planned_bike_min'] // 60} hr {w['planned_bike_min'] % 60} min planned)"),
                 ("Run", f"{w['run_mi']:g} of {w['planned_run_mi']:g} mi")]
        if w["focus"]:
            rows.append(("This week's focus", w["focus"]))
        subject = f"{title}: {w['hours']:g} hrs logged"
    else:
        title, subject = "Your training week", "Your training week"
    if w and w.get("load_check"):
        rows.append(("Load check", w["load_check"] + (f" (ratio {w['load_ratio']:.2f})" if w.get("load_ratio") else "")))
    if w and w.get("avg_legs"):
        rows.append(("Avg legs feel", f"{w['avg_legs']} / 5"))
    rec = db.scalars(select(RecoveryDay).where(RecoveryDay.user_id == user.id, RecoveryDay.date > today - timedelta(days=7),
                                               RecoveryDay.date <= today)).all()
    if rec:
        avg = lambda k: metrics._avg([getattr(r, k) for r in rec])  # noqa: E731
        f = lambda x, nd=0: "-" if x is None else f"{x:.{nd}f}"  # noqa: E731
        rows.append(("WHOOP (7 days)", f"Recovery {f(avg('recovery'))}%, HRV {f(avg('hrv'))} ms, resting HR {f(avg('resting_hr'))}, sleep {f(avg('sleep_hours'), 1)} h"))
        trend = [r["trend"] for r in metrics.recovery_with_trends(rec, today) if r["trend"]]
        if trend:
            rows.append(("WHOOP trend", trend[-1]))
    alerts = [f"Shoe {s['name']}: {s['status']} ({s['total_miles']:g} mi)" for s in metrics.shoe_stats(db, user.id)
              if s["status"] in ("Replace soon", "Retire")]
    alerts += [f"{b['component']}: {b['status']}" for b in metrics.bike_stats(db, user.id, today) if b["status"] != "Good"]
    if alerts:
        rows.append(("Gear", "<br>".join(escape(a) for a in alerts)))
    nxt = db.scalars(select(PlannedSession).where(PlannedSession.user_id == user.id, PlannedSession.date > today,
                                                  PlannedSession.date <= today + timedelta(days=7)).order_by(PlannedSession.date)).all()
    cell = 'style="padding:6px 10px;border-bottom:1px solid #e5e7eb;vertical-align:top"'
    html = [f'<div style="font-family:Arial,sans-serif;font-size:14px;color:#1f2937"><h2 style="color:#1F3A5F">{escape(title)}</h2>',
            '<table style="border-collapse:collapse">']
    html += [f"<tr><td {cell}><b>{escape(k)}</b></td><td {cell}>{v if k == 'Gear' else escape(v)}</td></tr>" for k, v in rows]
    html.append('</table><h3 style="color:#1F3A5F">Next 7 days</h3><table style="border-collapse:collapse">')
    for d in nxt:
        if d.session == "Rest" and not d.strength:
            continue
        label = d.session + (f" {d.run_miles:g} mi" if d.run_miles and d.plan == "marathon" else "")
        html.append(f"<tr><td {cell}><b>{d.date:%a %b} {d.date.day}</b></td><td {cell}>{escape(label)}</td><td {cell}>{escape(d.details)}</td></tr>")
    html.append(f'</table><p><a href="{get_settings().base_url}">Open Training Hub</a></p></div>')
    return subject, "".join(html)


def date_of(iso: str):
    from datetime import date
    return date.fromisoformat(iso)


def send_email(to: str, subject: str, html: str) -> None:
    s = get_settings()
    if not s.email_enabled:
        raise RuntimeError("Email isn't set up on this server (SMTP_HOST and SMTP_FROM).")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, s.smtp_from, to
    msg.set_content("Your weekly training summary is best viewed as HTML.")
    msg.add_alternative(html, subtype="html")
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


def send_weekly_emails(db: Session, now_utc: datetime | None = None) -> int:
    """Send to each opted-in user once, on Sunday from 7 PM in their own time zone."""
    if not get_settings().email_enabled:
        return 0
    now_utc = now_utc or datetime.now(ZoneInfo("UTC"))
    sent = 0
    for p in db.scalars(select(Profile).where(Profile.weekly_email.is_(True))):
        local = now_utc.astimezone(ZoneInfo(p.timezone))
        if local.weekday() != 6 or local.hour < 19 or p.last_weekly_email == local.date():
            continue
        user = db.get(User, p.user_id)
        try:
            subject, html = weekly_email_html(db, user)
            send_email(user.email, subject, html)
            p.last_weekly_email = local.date()
            db.commit()
            sent += 1
        except Exception as e:  # keep going for other users
            db.rollback()
            log.warning("weekly email failed for user %s: %s", p.user_id, e)
    return sent


# ---------------- calendar ----------------
def ics_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    out, raw = [], line.encode()
    while len(raw) > 75:
        cut = 75
        while (raw[cut] & 0xC0) == 0x80:  # don't split a UTF-8 character
            cut -= 1
        out.append(raw[:cut].decode())
        raw = b" " + raw[cut:]
    out.append(raw.decode())
    return "\r\n".join(out)


def calendar_ics(db: Session, user_id: int) -> str:
    p = db.get(Profile, user_id)
    today = metrics.today_for(p)
    days = db.scalars(select(PlannedSession).where(PlannedSession.user_id == user_id,
                                                   PlannedSession.date >= today - timedelta(days=14),
                                                   PlannedSession.date <= today + timedelta(days=180))
                      .order_by(PlannedSession.date)).all()
    host = get_settings().base_url.split("//")[-1].split("/")[0]
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Training Hub//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "X-WR-CALNAME:Training Plan", f"X-WR-TIMEZONE:{p.timezone}", "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
             "X-PUBLISHED-TTL:PT6H"]
    for d in days:
        if (d.session == "Rest" and not d.strength) or d.details == "Rest":
            continue
        title = d.session + (f" {d.run_miles:g} mi" if d.run_miles and d.plan == "marathon" else "")
        if d.strength and not d.strength.startswith(("Skip", "None")) and d.plan == "marathon":
            title += " + " + d.strength.split(" (")[0]
        desc = d.details + (f"\nStrength: {d.strength}" if d.strength else "")
        lines += ["BEGIN:VEVENT", f"UID:planned-{d.id}@{host}", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{d.date.strftime('%Y%m%d')}",
                  f"DTEND;VALUE=DATE:{(d.date + timedelta(days=1)).strftime('%Y%m%d')}",
                  f"SUMMARY:{ics_escape(title)}", f"DESCRIPTION:{ics_escape(desc)}", "TRANSP:TRANSPARENT",
                  "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{ics_escape(title)}", "TRIGGER:-PT5H", "END:VALARM",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
