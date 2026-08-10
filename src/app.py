"""Human Resources microservice — Neon-backed."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import date as date_type
from flask import Flask, request
from shared.health import make_health_blueprint
from shared.responses import success, error

from db import db, init_db
import models  # noqa: F401  Register tables with SQLAlchemy
from models import Department, Employee
import identity_consumer


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------
def _f(value):
    return float(value) if value is not None else 0


def _date(value):
    return value.isoformat() if value is not None else None


def _parse_date(value):
    if not value:
        return None
    try:
        return date_type.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def serialize_employee(e: Employee) -> dict:
    return {
        "id": e.id,
        "firstName": e.first_name,
        "lastName": e.last_name,
        "email": e.email,
        "phoneNumber": e.phone_number,
        "departmentId": e.department_id,
        "position": e.position,
        "salary": _f(e.salary),
        "hireDate": _date(e.hire_date),
        "status": e.status,
        "terminationDate": _date(e.termination_date),
        "terminationReason": e.termination_reason,
    }


def serialize_department(d: Department) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "description": d.description,
        "managerId": d.manager_id,
        "budget": _f(d.budget),
        "location": d.location,
    }


def _paginate(items: list, page: int, limit: int) -> dict:
    total = len(items)
    total_pages = max(1, (total + limit - 1) // limit)
    start = (page - 1) * limit
    return {
        "items": items[start:start + limit],
        "pagination": {
            "page": page, "limit": limit,
            "totalPages": total_pages, "totalItems": total,
            "hasNextPage": page < total_pages,
            "hasPreviousPage": page > 1,
        },
    }


def _new_id(prefix: str) -> str:
    from datetime import datetime
    return f"{prefix}-{int(datetime.utcnow().timestamp() * 1000)}"


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------
def create_app() -> Flask:
    app = Flask(__name__)
    init_db(app)
    app.register_blueprint(make_health_blueprint("hr-service"))

    # ------------------------------------------------------------------ #
    # Employees
    # ------------------------------------------------------------------ #
    @app.post("/api/hr/employees")
    def create_employee():
        data = request.get_json() or {}
        emp = Employee(
            id=_new_id("emp"),
            first_name=data.get("firstName", ""),
            last_name=data.get("lastName", ""),
            email=data.get("email", ""),
            phone_number=data.get("phoneNumber", ""),
            department_id=data.get("departmentId"),
            position=data.get("position"),
            salary=data.get("salary"),
            hire_date=_parse_date(data.get("hireDate")),
            status="active",
        )
        db.session.add(emp)
        db.session.commit()
        return success(serialize_employee(emp), 201)

    @app.get("/api/hr/employees")
    def get_all_employees():
        status = request.args.get("status")
        page = int(request.args.get("page", 1))
        limit = int(request.args.get("limit", 10))
        query = Employee.query
        if status:
            query = query.filter_by(status=status)
        rows = [serialize_employee(e) for e in query.all()]
        return success(_paginate(rows, page, limit))

    @app.get("/api/hr/employees/<employee_id>")
    def get_employee(employee_id):
        emp = db.session.get(Employee, employee_id)
        if not emp:
            return error("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
        return success(serialize_employee(emp))

    @app.put("/api/hr/employees/<employee_id>")
    def update_employee(employee_id):
        data = request.get_json() or {}
        emp = db.session.get(Employee, employee_id)
        if not emp:
            return error("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
        for k, v in data.items():
            if k == "id":
                continue
            attr = {
                "firstName": "first_name",
                "lastName": "last_name",
                "phoneNumber": "phone_number",
                "departmentId": "department_id",
                "hireDate": "hire_date",
            }.get(k, k)
            if attr == "hire_date":
                v = _parse_date(v)
            if hasattr(emp, attr):
                setattr(emp, attr, v)
        db.session.commit()
        return success(serialize_employee(emp))

    @app.delete("/api/hr/employees/<employee_id>")
    def delete_employee(employee_id):
        emp = db.session.get(Employee, employee_id)
        if not emp:
            return error("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
        db.session.delete(emp)
        db.session.commit()
        return "", 204

    @app.patch("/api/hr/employees/<employee_id>/promote")
    def promote_employee(employee_id):
        data = request.get_json() or {}
        emp = db.session.get(Employee, employee_id)
        if not emp:
            return error("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
        new_position = data.get("title", emp.position)
        salary_increase = data.get("salaryIncrease", 0) or 0
        emp.position = new_position
        emp.salary = (float(emp.salary) if emp.salary is not None else 0) + float(salary_increase)
        db.session.commit()
        return success({
            **serialize_employee(emp),
            "newPosition": new_position,
            "newSalary": _f(emp.salary),
            "effectiveDate": data.get("effectiveDate"),
            "message": "Employee promoted successfully",
        })

    @app.post("/api/hr/employees/<employee_id>/terminate")
    def terminate_employee(employee_id):
        data = request.get_json() or {}
        emp = db.session.get(Employee, employee_id)
        if not emp:
            return error("EMPLOYEE_NOT_FOUND", f"Employee {employee_id} not found", status_code=404)
        emp.status = "terminated"
        emp.termination_date = _parse_date(data.get("terminationDate"))
        emp.termination_reason = data.get("reason")
        db.session.commit()
        return success({
            **serialize_employee(emp),
            "message": "Employee terminated successfully",
        })

    # ------------------------------------------------------------------ #
    # Departments
    # ------------------------------------------------------------------ #
    @app.post("/api/hr/departments")
    def create_department():
        data = request.get_json() or {}
        dept = Department(
            id=_new_id("dept"),
            name=data.get("name", ""),
            description=data.get("description"),
            manager_id=data.get("managerId"),
            budget=data.get("budget"),
            location=data.get("location"),
        )
        db.session.add(dept)
        db.session.commit()
        return success(serialize_department(dept), 201)

    @app.get("/api/hr/departments")
    def get_all_departments():
        page = int(request.args.get("page", 1))
        limit = int(request.args.get("limit", 10))
        rows = [serialize_department(d) for d in Department.query.all()]
        return success(_paginate(rows, page, limit))

    @app.get("/api/hr/departments/<department_id>")
    def get_department(department_id):
        dept = db.session.get(Department, department_id)
        if not dept:
            return error("DEPARTMENT_NOT_FOUND", f"Department {department_id} not found", status_code=404)
        return success(serialize_department(dept))

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    @app.get("/api/hr/statistics")
    def hr_statistics():
        from sqlalchemy import func
        total = Employee.query.count()
        active = Employee.query.filter_by(status="active").count()
        avg = db.session.query(func.coalesce(func.avg(Employee.salary), 0)).scalar()
        return success({
            "totalEmployees": total,
            "activeEmployees": active,
            "totalDepartments": Department.query.count(),
            "averageSalary": round(float(avg), 2),
            "newHiresThisMonth": 0,
        })

    @app.errorhandler(404)
    def not_found(_):
        return error("NOT_FOUND", "Endpoint not found", status_code=404)

    # Bridge to healthcare: subscribe to identity.user.created and auto-provision
    # employees for staff-side roles. Only runs when KAFKA_BOOTSTRAP is set.
    identity_consumer.start(app)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 3011)), debug=False)
