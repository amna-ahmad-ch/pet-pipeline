
"""Read and clean leads_raw.csv."""

import csv
import re
from datetime import datetime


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


KM_PER_MILE = 1.609344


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

    if "," in name:  # last, first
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


# ---------- MAIN ----------

def main():

    with open("leads_raw.csv", newline="", encoding="utf-8-sig") as f:
        raw = list(csv.DictReader(f))

    cleaned = []

    for row in raw:
        cleaned.append(clean(row))

    for row in cleaned:
        print(row)


if __name__ == "__main__":
    main()
