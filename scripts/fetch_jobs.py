#!/usr/bin/env python3
"""Collect new government-job notifications from RSS/Atom feeds into public/jobs.json.

Standard library only. Feeds are listed in sources.json. A feed item is added only
when a last date can be read from it; anything else is skipped and reported.
"""
import datetime as dt
import email.utils
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS, SOURCES = ROOT / "public" / "jobs.json", ROOT / "sources.json"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TODAY = dt.datetime.now(IST).date()

STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
          "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
          "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
          "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Delhi", "Jammu", "Ladakh", "Puducherry",
          "Chandigarh"]
CATS = [("Banking", r"\b(bank|ibps|sbi|rbi|nabard|sidbi)\b"),
        ("Railways", r"\b(railway|rrb|rrc|rites|railtel|irctc|cris)\b"),
        ("Defence & Police", r"\b(police|army|navy|air force|crpf|bsf|cisf|itbp|ssb|defence|constable|coast guard|afcat)\b"),
        ("Apprentice", r"\bapprentice"),
        ("Teaching & Research", r"\b(teacher|professor|lecturer|scientist|research|fellow|pgt|tgt|university|faculty)\b"),
        ("PSU & Engineering", r"\b(engineer|trainee|ongc|ntpc|bhel|nhpc|coal|power|psu)\b")]
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
DATE_RES = [
    (re.compile(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})"), lambda m: (int(m[3]), int(m[2]), int(m[1]))),
    (re.compile(r"(\d{1,2})(?:st|nd|rd|th)?[ ,\-]+([A-Za-z]{3})[a-z]*[ ,\-]+(\d{4})"),
     lambda m: (int(m[3]), MONTHS.get(m[2].lower()), int(m[1]))),
    (re.compile(r"([A-Za-z]{3})[a-z]*\.? +(\d{1,2})(?:st|nd|rd|th)?,? +(\d{4})"),
     lambda m: (int(m[3]), MONTHS.get(m[1].lower()), int(m[2]))),
]
LAST_RE = re.compile(r"(?:last\s*(?:date|day)|closing\s*date|apply\s*(?:online\s*)?(?:till|before|by|until)|deadline)"
                     r"[^0-9A-Za-z]{0,10}(.{0,40})", re.I)


def first_date(s):
    best = None
    for rx, conv in DATE_RES:
        m = rx.search(s)
        if not m:
            continue
        try:
            y, mo, d = conv(m)
            c = dt.date(y, mo, d)
        except (TypeError, ValueError):
            continue
        if best is None or m.start() < best[0]:
            best = (m.start(), c)
    return best[1] if best else None


def last_date(text):
    for m in LAST_RE.finditer(text):
        d = first_date(m.group(1))
        if d:
            return d
    return None


def split_title(title):
    t = re.sub(r"\s+", " ", html.unescape(title)).strip()
    m = re.match(r"(.+?)\s+(?:recruitment|vacancy|jobs?|notification|apply)\b[^\-–—:]*[\-–—:]?\s*(.*)", t, re.I)
    org, post = (m.group(1), m.group(2)) if m else ("", t)
    org = re.sub(r"\b20\d\d(?:-\d\d)?\b", "", org).strip(" -–—:")
    post = re.sub(r"(?i)\b\d[\d,]*\s+((?:[A-Za-z()&/\-]+\s+){0,3}?)(?:posts?|vacanc\w+)", r"\1", post)
    post = re.sub(r"(?i)^(?:(?:apply online|online form|for)\s+)+", "", post.strip())
    post = re.sub(r"\s+", " ", post).strip(" -–—:,")
    return org or "Government of India", post or t


def qualifications(text):
    t = text.lower()
    out = []
    if re.search(r"\b(8th|10th|12th|matric|intermediate)\b", t):
        out.append("Up to 12th")
    if re.search(r"\b(iti|diploma)\b", t):
        out.append("ITI/Diploma")
    if re.search(r"\b(graduate|graduation|degree|bachelor)", re.sub(r"post[\s-]?graduate", "", t)):
        out.append("Graduate")
    if re.search(r"post[\s-]?graduate|\bmaster|\bm\.?sc\b|\bmba\b|\bm\.?tech\b|\bph\.?d", t):
        out.append("Post Graduate")
    if re.search(r"\bb\.?\s?tech\b|\bb\.?e\.?\b|engineering degree", t):
        out.append("B.Tech/B.E")
    return out


def category(text):
    for name, rx in CATS:
        if re.search(rx, text, re.I):
            return name
    return "Admin & Others"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "SarkariKhojBot/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def parse_feed(xml_bytes):
    for it in ET.fromstring(xml_bytes).iter():
        if it.tag.split("}")[-1] not in ("item", "entry"):
            continue
        g = {}
        for c in it:
            k = c.tag.split("}")[-1]
            if k == "link" and c.get("href"):
                g.setdefault("link", c.get("href"))
            elif k in ("title", "link", "pubDate", "published", "updated", "description", "summary", "content", "encoded"):
                g.setdefault(k, (c.text or "").strip())
        yield g


def posted_date(g):
    raw = g.get("pubDate") or g.get("published") or g.get("updated") or ""
    try:
        return email.utils.parsedate_to_datetime(raw).astimezone(IST).date()
    except (TypeError, ValueError):
        try:
            return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(IST).date()
        except ValueError:
            return TODAY


def key(j):
    return f"{j['org']}|{j['post']}|{j['last_date']}".lower()


def main():
    data = json.loads(JOBS.read_text()) if JOBS.exists() else {"jobs": []}
    jobs = list(data["jobs"])
    seen = {key(j) for j in jobs}
    added = skipped = 0
    for s in json.loads(SOURCES.read_text())["sources"]:
        if not s.get("enabled"):
            continue
        try:
            items = list(parse_feed(fetch(s["url"])))
        except Exception as e:  # one broken feed must not stop the others
            print(f"! {s['name']}: {e}", file=sys.stderr)
            continue
        for g in items[: s.get("max_items", 60)]:
            body = re.sub(r"<[^>]+>", " ", html.unescape(" ".join(g.get(k, "") for k in ("description", "summary", "content", "encoded"))))
            text = f"{g.get('title', '')} {body}"
            ld = last_date(text)
            if not ld:
                skipped += 1
                continue
            if ld < TODAY:
                continue
            org, post = split_title(g.get("title", ""))
            vac = re.search(r"(\d[\d,]*)\s*(?:\+\s*)?(?:[A-Za-z()&/\-]+\s+){0,3}?(?:posts?|vacanc(?:y|ies)|positions?)\b", text, re.I)
            link = g.get("link", "")
            job = {"org": org, "post": post, "vacancies": int(vac[1].replace(",", "")) if vac else None,
                   "last_date": ld.isoformat(), "category": category(text),
                   "state": next((x for x in STATES if x.lower() in text.lower()), "All India"),
                   "qualifications": qualifications(text), "posted": posted_date(g).isoformat(),
                   "url": link if link.startswith("https://") else ""}
            if key(job) not in seen:
                seen.add(key(job))
                jobs.append(job)
                added += 1
    jobs = [j for j in jobs if dt.date.fromisoformat(j["last_date"]) >= TODAY]
    jobs.sort(key=lambda j: j["last_date"])
    changed = jobs != data["jobs"]
    if changed:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        JOBS.write_text(json.dumps({"updated": stamp, "jobs": jobs}, ensure_ascii=False, indent=1))
    print(f"added {added}, skipped {skipped} without a readable last date, total {len(jobs)}, changed={changed}")


if __name__ == "__main__":
    main()
