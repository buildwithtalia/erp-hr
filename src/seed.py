"""Seed initial HR data into Neon."""
from __future__ import annotations

from datetime import date

from app import create_app
from db import db
from models import Department, Employee


def seed() -> None:
    app = create_app()
    with app.app_context():
        db.session.query(Employee).delete()
        db.session.query(Department).delete()

        db.session.add_all([
            Department(id="dept-001", name="Engineering", description="Software development",
                       manager_id="emp-001", budget=500_000, location="HQ"),
            Department(id="dept-002", name="Marketing", description="Brand and customer acquisition",
                       manager_id="emp-002", budget=200_000, location="HQ"),
            Department(id="dept-003", name="Finance", description="Financial planning",
                       manager_id="emp-003", budget=150_000, location="HQ"),
        ])
        db.session.flush()

        db.session.add_all([
            Employee(id="emp-001", first_name="Alice", last_name="Johnson",
                     email="alice.johnson@company.com", phone_number="(555) 100-0001",
                     department_id="dept-001", position="Senior Software Engineer",
                     salary=95_000, hire_date=date(2022, 1, 15), status="active"),
            Employee(id="emp-002", first_name="Bob", last_name="Smith",
                     email="bob.smith@company.com", phone_number="(555) 100-0002",
                     department_id="dept-002", position="Marketing Manager",
                     salary=75_000, hire_date=date(2021, 3, 10), status="active"),
            Employee(id="emp-003", first_name="Carol", last_name="Davis",
                     email="carol.davis@company.com", phone_number="(555) 100-0003",
                     department_id="dept-003", position="Financial Analyst",
                     salary=65_000, hire_date=date(2023, 6, 1), status="active"),
        ])
        db.session.commit()
        print("HR seed complete.")


if __name__ == "__main__":
    seed()
