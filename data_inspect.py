import csv
from pprint import pprint

with open('leads_raw.csv', 'r', newline='', encoding='utf-8') as file:
    reader = csv.DictReader(file)
    rows = list(reader)
    
    
    print("Total leads", len(rows))
    print("Col Names: ", reader.fieldnames)

    for row in rows[:5]:
        pprint(row)
