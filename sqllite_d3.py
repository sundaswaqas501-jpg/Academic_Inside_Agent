import random
import sqlite3
from pathlib import Path


db_path = Path(__file__).with_name("student.db")
connection = sqlite3.connect(db_path)
cursor = connection.cursor()

cursor.execute("DROP TABLE IF EXISTS student")
cursor.execute("""
CREATE TABLE student (
    student_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    class TEXT NOT NULL,
    section TEXT NOT NULL,
    marks INTEGER NOT NULL CHECK (marks BETWEEN 0 AND 100),
    attendance_pct INTEGER NOT NULL CHECK (attendance_pct BETWEEN 0 AND 100),
    city TEXT NOT NULL,
    enrollment_month TEXT NOT NULL
)
""")

original_students = [
    ("Malik", "DataScience", "A", 70),
    ("Ali", "Development", "B", 90),
    ("Khalid", "Maths", "A", 10),
    ("Maham", "DataScience", "B", 20),
    ("Kanza", "Development", "A", 60),
    ("Qasim", "DataScience", "C", 99),
    ("Haider", "Development", "A", 40),
    ("John", "Maths", "D", 20),
    ("Harris", "Development", "A", 33),
    ("Aalina", "Maths", "C", 66),
    ("Jacob", "Development", "B", 100),
]

rng = random.Random(360)
first_names = [
    "Areeba", "Hassan", "Fatima", "Usman", "Hira", "Saad", "Zoya", "Ahmed",
    "Laiba", "Bilal", "Ayesha", "Hamza", "Amna", "Rayyan", "Mariam", "Daniyal",
    "Eman", "Talha", "Noor", "Huzaifa", "Alina", "Farhan", "Rida", "Taimoor",
    "Mahnoor", "Zain", "Iqra", "Rehan", "Kinza", "Mustafa", "Sana", "Arham",
    "Rabia", "Adeel", "Maryam", "Salman", "Anaya", "Fahad", "Zara", "Waleed",
]
last_names = ["Khan", "Ahmed", "Malik", "Sheikh", "Raza", "Ali", "Iqbal", "Farooq", "Siddiqui", "Hussain"]
classes = ["DataScience", "Development", "Maths", "AIEngineering", "CyberSecurity"]
class_averages = {"DataScience": 74, "Development": 70, "Maths": 67, "AIEngineering": 79, "CyberSecurity": 73}
cities = ["Karachi", "Lahore", "Islamabad", "Rawalpindi", "Faisalabad", "Multan", "Peshawar", "Hyderabad"]

rows = []
for name, course, section, marks in original_students:
    rows.append((len(rows) + 1, name, course, section, marks, rng.randint(65, 98), rng.choice(cities), f"2026-{rng.randint(1, 9):02d}"))

for number in range(12, 151):
    course = classes[(number - 12) % len(classes)]
    name = f"{rng.choice(first_names)} {rng.choice(last_names)}"
    marks = max(10, min(100, round(rng.gauss(class_averages[course], 14))))
    attendance = max(45, min(100, round(73 + 0.20 * (marks - 60) + rng.gauss(0, 10))))
    rows.append((number, name, course, rng.choice(["A", "B", "C", "D"]), marks, attendance, rng.choice(cities), f"2026-{rng.randint(1, 9):02d}"))

cursor.executemany(
    "INSERT INTO student (student_id, name, class, section, marks, attendance_pct, city, enrollment_month) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
    rows,
)
connection.commit()

count = cursor.execute("SELECT COUNT(*) FROM student").fetchone()[0]
print(f"Database ready: {db_path}")
print(f"Total student records: {count}")
print("Sample records:")
for row in cursor.execute("SELECT student_id, name, class, section, marks FROM student LIMIT 5"):
    print(row)
connection.close()
