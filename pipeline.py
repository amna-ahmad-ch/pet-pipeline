
"""Read, clean and deduplicate leads_raw.csv."""

import csv
import re
from datetime import datetime, date


CUTOFF = date(2026, 11, 1)
KM_PER_MILE = 1.609344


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


SOURCES = {
    "fb": "Facebook",
    "facebook": "Facebook",
    "web": "Web",
    "referral": "Referral",
    "citizenshipper": "CitizenShipper",
    "citizen shipper": "CitizenShipper"
}


# ---------- CLEANING ----------

def parse_date(text):
    # Dashes with the year last are day-month-year; slashes are month/day/year.
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%m-%Y", "%b %d %Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            pass

    return None


def clean(row):

    flags = []

    # Clean names
    name = row["name"].strip()

    if "," in name:
        last, first = name.split(",", 1)
        name = f"{first} {last}"

    name = " ".join(name.split()).title()

    # Clean phone numbers
    digits = re.sub(r"\D", "", row["phone"])

    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]

    phone = "+1" + digits if len(digits) == 10 else ""

    if not phone:
        flags.append("bad phone")
    elif digits.startswith("999"):
        flags.append("phone looks fake")

    # Clean pet information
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

    # Clean source
    # Web distances are in km; other sources use miles.
    source = row["source"].strip()
    source = SOURCES.get(source.lower(), source)

    if not source:
        flags.append("source blank, distance assumed miles")

    # Clean distance
    try:
        miles = float(row["miles"])

        if source == "Web":
            miles /= KM_PER_MILE

        miles = round(miles, 2)

    except ValueError:
        miles = ""
        flags.append("distance missing")

    # Clean state
    state = row["state"].strip()

    if state.lower() in STATES:
        state = STATES[state.lower()]

    elif len(state) == 2 and state.isalpha():
        state = state.upper()

    else:
        state = ""
        flags.append("invalid or unknown state")

    # Clean move date
    moved = parse_date(row["move_date"])

    return {
        "id": int(row["id"]),
        "name": name,
        "email": row["email"].strip().lower(),
        "phone": phone,
        "city": row["city"].strip(),
        "state": state,
        "pet": pet,
        "pet_count": count,
        "move_date": moved.isoformat() if moved else "",
        "source": source,
        "miles": miles,
        "flags": flags
    }


# ---------- DE-DUPLICATION ----------

def good_email(email):
    return bool(re.fullmatch(r"[^@\s,]+@[^@\s,]+\.[a-z]{2,}", email))


def is_junk(r):
    return (
        not r["name"]
        or r["name"].lower() in ("asdf", "test test")
        or r["email"] == "test@test.com"
    )


def dedupe(rows):

    removed = []

    def remove(row, kept, reason):
        removed.append({
            "removed_id": row["id"],
            "kept_id": kept["id"] if kept else "",
            "reason": reason
        })

    good = {}
    broken = []

    # Separate junk, valid emails and broken emails
    for r in rows:

        if is_junk(r):
            remove(r, None, "junk or test row")

        elif good_email(r["email"]):
            good.setdefault(r["email"], []).append(r)

        else:
            broken.append(r)

    merges = {email: [] for email in good}

    # Handle +tag email copies
    for email in [e for e in good if "+" in e]:

        base = re.sub(r"\+[^@]*", "", email)
        first = good[email][0]

        same = ("name", "pet", "move_date", "miles", "source")

        if base in good and all(
            first[k] == good[base][0][k] for k in same
        ):

            for r in good.pop(email):
                merges[base].append(
                    (r, "+tag copy of the same lead")
                )

    # Try to recover broken emails missing @
    for r in broken:

        match = [
            e for e in good
            if e.replace("@", "") == r["email"]
            and good[e][0]["name"] == r["name"]
        ]

        if match:
            merges[match[0]].append(
                (r, "same person, email missing @")
            )

        else:
            remove(r, None, "no usable email")

    leads = []

    # Process each email group
    for email, group in good.items():

        if len({r["name"] for r in group}) > 1:
            raise SystemExit(
                f"Different names share {email}: check by hand"
            )

        # Keep the most complete row, then the lowest ID
        group.sort(
            key=lambda r: (
                not r["source"],
                not r["phone"],
                r["id"]
            )
        )

        kept = group[0]

        others = (
            [(r, "same email and name") for r in group[1:]]
            + merges[email]
        )

        for r, reason in others:

            # Flag differences, except for +tag copies
            if not reason.startswith("+tag"):

                for field in ("phone", "move_date", "miles", "pet_count"):

                    if r[field] != kept[field]:
                        kept["flags"].append(
                            f"{field} differs from merged id {r['id']}"
                        )

            remove(r, kept, reason)

        # Remove leads with missing or outdated move dates
        if (
            not kept["move_date"]
            or date.fromisoformat(kept["move_date"]) < CUTOFF
        ):

            reason = "move date missing or before 2026-11-01"
            remove(kept, None, reason)

            # Nothing survives from this group
            for entry in removed:
                if entry["kept_id"] == kept["id"]:
                    entry["kept_id"] = ""

        else:
            leads.append(kept)

    leads.sort(key=lambda r: r["id"])
    removed.sort(key=lambda r: r["removed_id"])

    return leads, removed


# ---------- MAIN ----------

def main():

    with open("leads_raw.csv", newline="", encoding="utf-8-sig") as f:
        raw = list(csv.DictReader(f))

    cleaned = []

    for row in raw:
        cleaned.append(clean(row))

    leads, removed = dedupe(cleaned)

    assert len(leads) + len(removed) == len(raw), "a row went missing"

    print(f"Original rows: {len(raw)}")
    print(f"Unique valid leads: {len(leads)}")
    print(f"Removed or merged rows: {len(removed)}")

    print("\n--- KEPT LEADS ---")

    for row in leads:
        print(row)

    print("\n--- REMOVED ROWS ---")

    for row in removed:
        print(row)


if __name__ == "__main__":
    main()
