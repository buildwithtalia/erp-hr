"""HR service tables.

Table names are prefixed (`hr_*`) so this service shares a Neon database
with other services without colliding on names.
"""
from __future__ import annotations

from db import db


class Department(db.Model):
    __tablename__ = "hr_departments"
    id = db.Column(db.String, primary_key=True)
    name = db.Column(db.String, nullable=False)
    description = db.Column(db.String)
    manager_id = db.Column(db.String)
    budget = db.Column(db.Numeric(15, 2))
    location = db.Column(db.String)


class Employee(db.Model):
    __tablename__ = "hr_employees"
    id = db.Column(db.String, primary_key=True)
    first_name = db.Column(db.String, nullable=False)
    last_name = db.Column(db.String, nullable=False)
    email = db.Column(db.String, unique=True, nullable=False)
    phone_number = db.Column(db.String)
    department_id = db.Column(db.String, db.ForeignKey("hr_departments.id"))
    position = db.Column(db.String)
    salary = db.Column(db.Numeric(12, 2))
    hire_date = db.Column(db.Date)
    status = db.Column(db.String, default="active")
    termination_date = db.Column(db.Date)
    termination_reason = db.Column(db.String)
