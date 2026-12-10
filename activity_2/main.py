FILENAME = "inventory.csv"
TITLE = "Inventory and Stock Management"
ID = "product_id"
HEADERS = [ID, "product_name", "category", "unit_price", "quantity", "reorder_level"]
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

from pydantic import field_serializer

class ProductCreate(StrictModel):
    product_name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    unit_price: Decimal = Field(gt=0, decimal_places=2, allow_inf_nan=False)
    quantity: int = Field(ge=0, strict=True)
    reorder_level: int = Field(ge=0, strict=True)

class ProductUpdate(ProductCreate):
    pass

class ProductPatch(PatchModel):
    product_name: str | None = Field(default=None, min_length=1)
    category: str | None = Field(default=None, min_length=1)
    unit_price: Decimal | None = Field(default=None, gt=0, decimal_places=2, allow_inf_nan=False)
    quantity: int | None = Field(default=None, ge=0, strict=True)
    reorder_level: int | None = Field(default=None, ge=0, strict=True)

class ProductResponse(ProductCreate):
    product_id: str
    @field_serializer("unit_price")
    def serialize_price(self, value):
        return float(value)

class StockRequest(StrictModel):
    quantity: int = Field(gt=0, strict=True)

def convert(row):
    row["unit_price"] = Decimal(row["unit_price"])
    row["quantity"] = int(row["quantity"])
    row["reorder_level"] = int(row["reorder_level"])
    return row

def validate_unique_product_name(product_name, inventory, product_id=None):
    unique(inventory, "product_name", product_name, product_id)


def is_low_stock(quantity, reorder_level):
    return quantity <= reorder_level

@app.get("/products", response_model=list[ProductResponse])
def get_products(category: str | None = None, low_stock: bool | None = None):
    with LOCK:
        return [r for r in read_csv_file() if (category is None or r["category"].casefold() == category.casefold()) and (low_stock is None or is_low_stock(r["quantity"], r["reorder_level"]) == low_stock)]

@app.get("/products/{product_id}", response_model=ProductResponse)
def get_product(product_id: str):
    with LOCK:
        return find(read_csv_file(), product_id)

@app.post("/products", status_code=201, response_model=ProductResponse)
def add_product(body: ProductCreate):
    with LOCK:
        rows = read_csv_file()
        validate_unique_product_name(body.product_name, rows)
        row = {ID: new_id(rows), **body.model_dump()}
        write_csv_file(rows + [row])
        return row

@app.put("/products/{product_id}", response_model=ProductResponse)
def update_product(product_id: str, body: ProductUpdate):
    with LOCK:
        rows = read_csv_file()
        old = find(rows, product_id)
        validate_unique_product_name(body.product_name, rows, product_id)
        return replace_row(rows, old, {ID: product_id, **body.model_dump()})

@app.patch("/products/{product_id}", response_model=ProductResponse)
def patch_product(product_id: str, body: ProductPatch):
    with LOCK:
        rows = read_csv_file()
        old = find(rows, product_id)
        row = {**old, **body.model_dump(exclude_unset=True)}
        validate_unique_product_name(row["product_name"], rows, product_id)
        return replace_row(rows, old, row)

@app.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: str):
    with LOCK:
        rows = read_csv_file()
        row = find(rows, product_id)
        if row["quantity"] != 0:
            raise HTTPException(409, "Cannot delete while stock remains")
        rows.remove(row)
        write_csv_file(rows)
        return Response(status_code=204)

@app.post("/products/{product_id}/sell")
def sell_product(product_id: str, body: StockRequest):
    with LOCK:
        rows = read_csv_file()
        old = find(rows, product_id)
        if body.quantity > old["quantity"]:
            raise HTTPException(409, "Insufficient stock")
        remaining = old["quantity"] - body.quantity
        total = old["unit_price"] * body.quantity
        replace_row(rows, old, {**old, "quantity": remaining})
        return {ID: product_id, "sold_quantity": body.quantity, "remaining_quantity": remaining, "total_amount": float(total)}

@app.post("/products/{product_id}/restock")
def restock_product(product_id: str, body: StockRequest):
    with LOCK:
        rows = read_csv_file()
        old = find(rows, product_id)
        quantity = old["quantity"] + body.quantity
        replace_row(rows, old, {**old, "quantity": quantity})
        return {ID: product_id, "added_quantity": body.quantity, "new_quantity": quantity}
