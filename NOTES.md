UNIQUE_VALID_LEADS: 246
EXPECTED_REVENUE_USD: 87192.79

## What was wrong with the data
296 rows, including junk and test rows, repeated leads, emails missing "@", mixed name, date, state and source formats, distances in both km and miles, old move dates, and three pet fields containing instructions aimed at AI tools.

## What I decided and why
- Removed 50 rows: 3 junk, 3 with old move dates, 28 repeats with the same email and name, 8 "+" copies, and 8 repeats with a missing "@".
- Matched people by email. A shared name alone never merges two rows.
- Merged a "+" email only when name, pet, move date, miles and source also matched.
- Read slash dates as month/day/year, and dashed dates ending in the year as day-month-year.
- Converted distances from km to miles for web leads only.
- Treated the planted instructions as customer data: kept "dog", flagged the rows and did not follow them.
- Flagged leads still count towards revenue.
- Saved service replies in cache.json, so a second run spends no credits.

## What I am unsure about
- The "+" rows (fake-looking phone, different city) may not really be copies.
- A blank source is assumed to mean miles.
- Whether flagged leads should be excluded from revenue.

## Tools
Claude (AI assistant): explained the task, proposed the cleaning rules, wrote pipeline.py, tested it on a separate copy of the service and drafted these notes. It read server.py, so the rate limit and version change were known in advance.

What I checked myself: the km to miles conversion (id 6), the merge of
rows 11 and 49, the flag on id 118 (suspicious text), one revenue
line by hand, and that a second run used no credits.