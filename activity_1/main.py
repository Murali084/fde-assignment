FILENAME = "enrollments.csv"
TITLE = "Course Enrollment Management"
ID = "enrollment_id"
HEADERS = [ID, "student_name", "email", "course", "fee_paid", "status"]
import csv
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import RLock
from uuid import uuid4
from typing import Literal
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, EmailStr, field_validator
from decimal import Decimal

LOCK = RLock()
FILE_PATH = Path(__file__).with_name(FILENAME)
app = FastAPI(title=TITLE)

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

class PatchModel(StrictModel):
    @field_validator("*", mode="before")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Null values are not allowed")
        return value

def write_csv_file(rows):
    # Write a complete replacement before touching the original.
    temp = None
    try:
        with NamedTemporaryFile(mode="w", newline="", encoding="utf-8", dir=FILE_PATH.parent, delete=False) as f:
            temp = Path(f.name)
            writer = csv.DictWriter(f, fieldnames=HEADERS)
            writer.writeheader()
            writer.writerows(rows)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, FILE_PATH)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()

def initialize_csv():
    with LOCK:
        if not FILE_PATH.exists():
            write_csv_file([])

@app.on_event("startup")
def startup():
    initialize_csv()

def read_csv_file():
    initialize_csv()
    with FILE_PATH.open(newline="", encoding="utf-8") as f:
        return [convert(row) for row in csv.DictReader(f)]

def find(rows, record_id):
    for row in rows:
        if row[ID] == record_id:
            return row
    raise HTTPException(404, "Record not found")

def unique(rows, field, value, record_id=None):
    if any(r[field].casefold() == value.casefold() and r[ID] != record_id for r in rows):
        raise HTTPException(409, f"Duplicate {field}")

def new_id(rows):
    value = str(uuid4())
    while any(r[ID] == value for r in rows):
        value = str(uuid4())
    return value

def replace_row(rows, old, new):
    rows[rows.index(old)] = new
    write_csv_file(rows)
    return new

Course = Literal["Python", "Playwright", "FastAPI"]
Status = Literal["Active", "Completed", "Cancelled"]
COURSE_FEES = {"Python": 12000, "Playwright": 15000, "FastAPI": 10000}

class EnrollmentCreate(StrictModel):
    student_name: str = Field(min_length=1)
    email: EmailStr
    course: Course
    fee_paid: int = Field(ge=0, strict=True)

class EnrollmentUpdate(EnrollmentCreate):
    status: Status

class EnrollmentPatch(PatchModel):
    student_name: str | None = Field(default=None, min_length=1)
    email: EmailStr | None = None
    course: Course | None = None
    fee_paid: int | None = Field(default=None, ge=0, strict=True)
    status: Status | None = None

class EnrollmentResponse(EnrollmentUpdate):
    enrollment_id: str

def convert(row):
    row["fee_paid"] = int(row["fee_paid"])
    return row

def validate_emailId_and_unique(email, enrollments, enrollment_id=None):
    # Email format is checked by Pydantic EmailStr.
    unique(enrollments, "email", email, enrollment_id)


def validate_fee_paid(fee_paid, course_name):
    total_fee = COURSE_FEES[course_name]
    if fee_paid < 0 or fee_paid > total_fee:
        raise HTTPException(422, f"Fee must be between 0 and {total_fee}")


def validate_status(status, fee_paid, course_name):
    if status == "Completed" and fee_paid != COURSE_FEES[course_name]:
        raise HTTPException(422, "Full course fee must be paid")


def validate_status_change(current_status, new_status):
    if current_status.casefold() == "cancelled" and new_status != "Cancelled":
        raise HTTPException(409, "Cancelled enrollment cannot be reactivated or completed")


def validate(rows, row, old=None):
    validate_emailId_and_unique(row["email"], rows, old[ID] if old else None)
    validate_fee_paid(row["fee_paid"], row["course"])
    if old:
        validate_status_change(old["status"], row["status"])
    validate_status(row["status"], row["fee_paid"], row["course"])

@app.get("/enrollments", response_model=list[EnrollmentResponse])
def get_enrollments(course: str | None = None, status: str | None = None, search: str | None = None):
    with LOCK:
        return [r for r in read_csv_file() if (course is None or r["course"].casefold() == course.casefold()) and (status is None or r["status"].casefold() == status.casefold()) and (search is None or search.casefold() in r["student_name"].casefold())]

@app.get("/enrollments/{enrollment_id}", response_model=EnrollmentResponse)
def get_enrollment_by_id(enrollment_id: str):
    with LOCK:
        return find(read_csv_file(), enrollment_id)

@app.post("/enrollments", status_code=201, response_model=EnrollmentResponse)
def create_enrollment(body: EnrollmentCreate):
    with LOCK:
        rows = read_csv_file()
        row = {ID: new_id(rows), **body.model_dump(), "status": "Active"}
        validate(rows, row)
        write_csv_file(rows + [row])
        return row

@app.put("/enrollments/{enrollment_id}", response_model=EnrollmentResponse)
def update_enrollment(enrollment_id: str, body: EnrollmentUpdate):
    with LOCK:
        rows = read_csv_file()
        old = find(rows, enrollment_id)
        row = {ID: enrollment_id, **body.model_dump()}
        validate(rows, row, old)
        return replace_row(rows, old, row)

@app.patch("/enrollments/{enrollment_id}", response_model=EnrollmentResponse)
def patch_enrollment(enrollment_id: str, body: EnrollmentPatch):
    with LOCK:
        rows = read_csv_file()
        old = find(rows, enrollment_id)
        row = {**old, **body.model_dump(exclude_unset=True)}
        validate(rows, row, old)
        return replace_row(rows, old, row)

@app.delete("/enrollments/{enrollment_id}", status_code=204)
def delete_enrollment_by_id(enrollment_id: str):
    with LOCK:
        rows = read_csv_file()
        rows.remove(find(rows, enrollment_id))
        write_csv_file(rows)
        return Response(status_code=204)
