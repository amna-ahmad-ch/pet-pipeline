"""Clean, dedpulicate and enrich leads_raw.csv using server.py for enrichment"""

import os, re, csv, time, json
import urllib.request, urllib.parse, urllib.error
from datetime import datetime, date
from decimal import Decimal, ROUND_HALF_UP


BASE = "http://127.0.0.1:8080"
CACHE = "cache.json"
CUTOFF = date(2026, 11, 1)
KM_PER_MILE = 1.609344

COLUMNS = COLUMNS = "id name email phone city state pet pet_count move_date source miles company_type risk_score last_seen flag".split()
STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "district of columbia": "DC", "florida": "FL", "georgia": "GA", "hawaii": "HI",
    "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME",
    "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE",
    "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH",
    "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI",
    "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}

#normalize sources
SOURCES = {
    "fb": "Facebook",
    "facebook": "Facebook",
    "web": "Web",
    "referral": "Referral",
    "citizenshipper": "CitizenShipper",
    "citizen shipper": "CitizenShipper"
}

#------------ CLEANING---------------------

def parse_date(text):
     # Dashes with the year last are day-month-year; slashes are month/day/year.
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%m-%Y", "%b %d %Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            pass
    return None


def clean(row):

    flags =[]

    #clean names
    name = row["name"].strip()
    if "," in name:  # last, first
        last, first = name.split(",", 1)
        name = f"{first} {last}"
    name = " ".join(name.split()).title()

    #clean phone numbers
    digits = re.sub(r"\D", "", row["phone"])
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    phone = "+1" + digits if len(digits) == 10 else ""
    if not phone:
        flags.append("bad phone")
    elif digits.startswith("999"):
        flags.append("phone looks fake")

        # clean pet info
    pet = row["pet"].strip().lower()

    if "--" in pet:
        pet = pet.split("--")[0].strip()
        flags.append("suspicious text in pet field")

    count = 0

    if ":" in pet:
        # Format: dogs: 2, cats: 1
        numbers = re.findall(r":\s*(\d+)", pet)
        count = sum(map(int, numbers))

    else:
        # Format: 2 dogs + 1 cat
        for part in filter(None, (p.strip() for p in pet.split("+"))):
            number = re.match(r"\d+", part)
            count += int(number.group()) if number else 1

    if not count:
        flags.append("pet missing")

    # source in case of web - km, otherwise miles

    source = row["source"].strip()
    source = SOURCES.get(source.lower(), source)
    if not source:
        flags.append("source blank, distance assumed miles")

    # miles/km
    try:
        miles = float(row["miles"])
        if source == "Web":
            miles /= KM_PER_MILE
        miles = round(miles, 2)
    except ValueError:
        miles = ""
        flags.append("distance missing")

    #states
    state = row["state"].strip()

    if state.lower() in STATES:
        state = STATES[state.lower()]
    elif len(state) == 2 and state.isalpha():
        state = state.upper()
    else:
        state = ""
        flags.append("invalid or unknown state")

    #clean  move Date
    moved = parse_date(row["move_date"])


    return {"id": int(row["id"]), "name": name, "email": row["email"].strip().lower(),
            "phone": phone, "city": row["city"].strip(), "state": state, "pet": pet,
            "pet_count": count, "move_date": moved.isoformat() if moved else "",
            "source": source, "miles": miles, "flags": flags}


def good_email(email):
    return bool(re.fullmatch(r"[^@\s,]+@[^@\s,]+\.[a-z]{2,}", email))


def is_junk(r):
    return (not r["name"] or r["name"].lower() in ("asdf", "test test")
            or r["email"] == "test@test.com")


# ---------- de-duplication ----------
# Set aside junk rows.
# Separate rows with a usable email from rows with a broken one.
# Group the usable ones by email.
# Merge + copies into the plain email, only if name, pet, move date, miles and source also match.
# Rescue broken emails: merge one into a good row if only the @ is missing and the name matches. Otherwise remove it.
# Keep one row per group, preferring one with a source and a phone, then the lowest ID.
# Flag differences between the kept row and the ones merged into it (not for + copies).
# Check the move date of the kept row, and remove it if it's missing or before 2026-11-01.
# Record every removed or merged row, with the reason and the survivor, if any.

def dedupe(rows):
    removed = []

    def remove(row, kept, reason):
        removed.append({"removed_id": row["id"], "kept_id": kept["id"] if kept else "",
                        "reason": reason})

    good = {}                                 # email -> rows with that email
    broken = []
    for r in rows:
        if is_junk(r):
            remove(r, None, "junk or test row")
        elif good_email(r["email"]):
            good.setdefault(r["email"], []).append(r)
        else:
            broken.append(r)

    merges = {email: [] for email in good}    # email -> [(row, reason)]

    # "+tag" copies: merge only if the trip details match the plain address too.
    for email in [e for e in good if "+" in e]:
        base = re.sub(r"\+[^@]*", "", email)
        first = good[email][0]
        same = ("name", "pet", "move_date", "miles", "source")
        if base in good and all(first[k] == good[base][0][k] for k in same):
            for r in good.pop(email):
                merges[base].append((r, "+tag copy of the same lead"))

    for r in broken:
        match = [e for e in good
                 if e.replace("@", "") == r["email"] and good[e][0]["name"] == r["name"]]
        if match:
            merges[match[0]].append((r, "same person, email missing @"))
        else:
            remove(r, None, "no usable email")

    leads = []
    for email, group in good.items():
        if len({r["name"] for r in group}) > 1:
            raise SystemExit(f"Different names share {email}: check by hand")
        # Keep the most complete row, then the lowest id.
        group.sort(key=lambda r: (not r["source"], not r["phone"], r["id"]))
        kept = group[0]
        others = [(r, "same email and name") for r in group[1:]] + merges[email]
        for r, reason in others:
            if not reason.startswith("+tag"):
                for field in ("phone", "move_date", "miles", "pet_count"):
                    if r[field] != kept[field]:
                        kept["flags"].append(f"{field} differs from merged id {r['id']}")
            remove(r, kept, reason)

        if not kept["move_date"] or date.fromisoformat(kept["move_date"]) < CUTOFF:
            reason = "move date missing or before 2026-11-01"
            remove(kept, None, reason)
            for entry in removed:             # nothing survives from this group
                if entry["kept_id"] == kept["id"]:
                    entry["kept_id"] = ""
        else:
            leads.append(kept)

    leads.sort(key=lambda r: r["id"])
    removed.sort(key=lambda r: r["removed_id"])
    return leads, removed


# ---------- enrichment ----------
def load_cache():
    if os.path.exists(CACHE):
        with open(CACHE) as f:
            return json.load(f)
    return {}


def save_cache(cache):
    with open(CACHE + ".tmp", "w") as f:
        json.dump(cache, f, indent=1)
    os.replace(CACHE + ".tmp", CACHE)     # a crash cannot leave half a file


def fetch_batch(emails, version):
    """Return (records, api_version). Retries 429 and 5xx, follows the v2 change."""
    for attempt in range(8):
        time.sleep(2.1)                   # limit is 5 requests per 10 seconds
        key = "addrs" if version == 2 else "emails"
        url = f"{BASE}/batch?" + urllib.parse.urlencode({key: ",".join(emails)})
        headers = {"X-Api-Version": "2"} if version == 2 else {}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers),
                                        timeout=15) as reply:
                return json.load(reply)["results"], version
        except urllib.error.HTTPError as err:
            if err.code == 410 and version == 1:
                version = 2
            elif err.code == 429:
                time.sleep(int(err.headers.get("Retry-After", 5)))
            elif err.code < 500:          # do not repeat a request that may cost credits
                raise SystemExit(f"Stopped: {err.code} {err.read().decode()}")
    raise SystemExit("Gave up after repeated failures. Run again to resume.")


def enrich(leads):
    cache = load_cache()
    todo = [r["email"] for r in leads if r["email"] not in cache]
    version = 1
    for i in range(0, len(todo), 20):
        records, version = fetch_batch(todo[i:i + 20], version)
        for rec in records:               # keep only known fields; ignore any "note"
            cache[rec["email"]] = {k: rec.get(k)
                                   for k in ("company_type", "risk_score", "last_seen")}
        save_cache(cache)
        print(f"enriched {min(i + 20, len(todo))}/{len(todo)}")

    for r in leads:
        info = cache[r["email"]]
        r.update(info)
        if info["company_type"] == "unknown":
            r["flags"].append("company type unknown")
        if info["last_seen"] and info["last_seen"] > date.today().isoformat():
            r["flags"].append("last_seen is in the future")


# ---------- output ----------
def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def revenue(leads):
    total = sum((Decimal(str(r["miles"])) * Decimal("1.10") * r["pet_count"]
                 for r in leads
                 if r["company_type"] == "individual" and r["miles"] != ""), Decimal(0))
    return total.quantize(Decimal("0.01"), ROUND_HALF_UP)


def main():
    with open("leads_raw.csv", newline="", encoding="utf-8-sig") as f:
        raw = list(csv.DictReader(f))
    
    cleaned = []
    for row in raw:
        cleaned.append(clean(row))
    
    leads, removed = dedupe(cleaned)
    assert len(leads) + len(removed) == len(raw), "a row went missing"
    enrich(leads)

    for r in leads:
        r["flag"] = "; ".join(r["flags"])
    write_csv("leads_clean.csv", COLUMNS, leads)
    write_csv("removed.csv", ["removed_id", "kept_id", "reason"], removed)
    print(f"UNIQUE_VALID_LEADS: {len(leads)}")
    print(f"EXPECTED_REVENUE_USD: {revenue(leads)}")


if __name__ == "__main__":
    main()