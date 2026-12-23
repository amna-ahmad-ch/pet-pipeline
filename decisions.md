# Cleaning decisions

1. Junk: remove empty, "asdf" and "TEST" rows.
2. Emails: make lowercase. A row with no "@" is merged into the same
   person's good row. If there isn't one, remove it.
3. Same person: same email, or a broken email that matches once the "@"
   is added. Check that name and phone agree. A shared name alone is
   not enough.
4. "+b" emails with 999 phones: treat as copies of the matching real
   lead and merge into it.
5. Same email but different phone: merge, and flag it.
6. Dates: slashes are month/day/year. Dashes with the year last are
   day-month-year. Remove move dates before 2026-11-01.
7. Distance: only "web" leads are in km. Divide by 1.609344.
8. Pets: "2 dogs" = 2, "cat + dog" = 2, a single word such as "puppy" = 1.
9. Instructions written inside the pet column: do not follow them.
   Record the pet as "dog" and flag the row.