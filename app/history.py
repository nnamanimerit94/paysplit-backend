"""Owner-scoped transaction search and downloadable financial records."""
import csv
from datetime import UTC, datetime
from io import StringIO
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import String, cast, literal, select, union_all
from sqlalchemy.orm import Session

from app.auth import get_session, get_user
from app.api import BeneficiaryView, SplitRuleView, UserView, WalletView
from app.models import Beneficiary, Journal, PayIn, SplitRule, TransferIntent, User, Wallet

router = APIRouter(tags=["history"])
DB = Annotated[Session, Depends(get_session)]
Owner = Annotated[User, Depends(get_user)]
DateTime = Annotated[datetime | None, Query()]


def _records(owner_id):
    return union_all(
        select(PayIn.id.label("id"), PayIn.received_at.label("occurred_at"),
               literal("salary").label("kind"), literal("confirmed").label("status"),
               PayIn.amount_kobo.label("amount_kobo"), PayIn.fee_kobo.label("fee_kobo"),
               PayIn.provider_reference.label("reference"), literal(None, type_=String).label("destination_id"),
               literal(None, type_=String).label("reason")).where(PayIn.user_id == owner_id),
        select(TransferIntent.id, TransferIntent.created_at,
               literal("beneficiary_transfer"), TransferIntent.status,
               TransferIntent.amount_kobo, TransferIntent.actual_fee_kobo,
               TransferIntent.provider_reference, cast(TransferIntent.destination_id, String), TransferIntent.failure_code)
        .where(TransferIntent.user_id == owner_id, TransferIntent.destination_kind == "beneficiary"),
        select(Journal.id, Journal.created_at, Journal.kind, literal("posted"),
               Journal.amount_kobo, literal(None), Journal.event_key, Journal.credit_account, literal(None))
        .where(Journal.user_id == owner_id, Journal.kind.in_(
            ("savings", "wallet_return", "pay_in_refund", "refund_reconciliation", "reversal", "provider_fee", "pay_in_fee")
        )),
    ).subquery()


def _filtered(owner_id, kind=None, status=None, destination=None, query=None, start=None, end=None):
    rows = _records(owner_id)
    statement = select(rows)
    if start is not None and start.utcoffset() is None or end is not None and end.utcoffset() is None:
        raise HTTPException(422, "Statement dates require an explicit timezone")
    if start is not None and end is not None and start >= end:
        raise HTTPException(422, "The start must precede the end")
    for key, value in (("kind", kind), ("status", status), ("destination_id", destination)):
        if value is not None:
            statement = statement.where(rows.c[key] == value)
    if start is not None:
        statement = statement.where(rows.c.occurred_at >= start.astimezone(UTC))
    if end is not None:
        statement = statement.where(rows.c.occurred_at < end.astimezone(UTC))
    if query:
        statement = statement.where(rows.c.reference.icontains(query, autoescape=True)
                                    | rows.c.kind.icontains(query, autoescape=True))
    return statement


@router.get("/transactions")
def transactions(
    user: Owner, session: DB, limit: Annotated[int, Query(ge=1, le=100)] = 20,
    after: UUID | None = None, kind: str | None = None, status: str | None = None,
    destination: str | None = None, q: Annotated[str | None, Query(max_length=120)] = None,
    start: DateTime = None, end: DateTime = None,
):
    statement = _filtered(user.id, kind, status, destination, q, start, end)
    columns = statement.selected_columns
    if after:
        statement = statement.where(columns.id > after)
    records = [dict(row) for row in session.execute(statement.order_by(columns.id).limit(limit + 1)).mappings()]
    return {"items": records[:limit], "next_cursor": records[limit - 1]["id"] if len(records) > limit else None}


def _owned_transaction(user, session, transaction_id):
    statement = _filtered(user.id)
    row = session.execute(statement.where(statement.selected_columns.id == transaction_id)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Transaction not found")
    return dict(row)


@router.get("/transactions/{transaction_id}")
def transaction_detail(transaction_id: UUID, user: Owner, session: DB):
    return _owned_transaction(user, session, transaction_id)


@router.get("/me/data-export", response_class=JSONResponse)
def data_export(
    user: Owner, session: DB, section: Literal["profile", "wallets", "beneficiaries", "rules", "transactions"],
    after: UUID | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 100,
):
    if section == "profile":
        items = [{**UserView.model_validate(user).model_dump(), "payday": user.payday,
                  "expected_salary_kobo": user.expected_salary_kobo}]
        next_cursor = None
    elif section == "transactions":
        page = transactions(user, session, limit=limit, after=after)
        items, next_cursor = page["items"], page["next_cursor"]
    else:
        model, serialize = {
            "wallets": (Wallet, WalletView.model_validate),
            "beneficiaries": (Beneficiary, BeneficiaryView.from_record),
            "rules": (SplitRule, SplitRuleView.model_validate),
        }[section]
        statement = select(model).where(model.user_id == user.id)
        if after is not None:
            statement = statement.where(model.id > after)
        rows = session.scalars(statement.order_by(model.id).limit(limit + 1)).all()
        items = [{**serialize(row).model_dump(), "created_at": row.created_at, "archived_at": row.archived_at}
                 for row in rows[:limit]]
        if section == "wallets":
            for item in items:
                # Derived balance and linked-rule fields are available from the live wallet API.
                for field in ("balance_kobo", "target_progress_bps", "split_rule_id"):
                    del item[field]
        next_cursor = rows[limit - 1].id if len(rows) > limit else None
    return JSONResponse(jsonable_encoder({"section": section, "items": items, "next_cursor": next_cursor}), headers={
        "Content-Disposition": f'attachment; filename="paysplit-{section}.json"', "Cache-Control": "private, no-store",
    })


def _document(rows, fmt, filename):
    fields = ("id", "occurred_at", "kind", "status", "amount_kobo", "fee_kobo", "reference", "destination_id", "reason")
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(fields)
    for row in rows:
        values = [row[key] for key in fields]
        writer.writerow(["'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r", "\n"))
                         else value for value in values])
    if fmt == "csv":
        body, content_type = output.getvalue(), "text/csv"
    else:
        lines = ["PaySplit transaction statement (NGN minor units)"]
        for row in rows:
            lines.extend([f'{row["occurred_at"]}  {row["kind"]}  {row["status"]}  {row["amount_kobo"]}',
                          f'Ref: {row["reference"]}  Fee: {row["fee_kobo"]}'])
        body, content_type = _pdf(lines), "application/pdf"
    return Response(body, media_type=content_type, headers={
        "Content-Disposition": f'attachment; filename="{filename}.{fmt}"', "Cache-Control": "private, no-store",
    })


def _pdf(lines):
    # Minimal PDF with built-in Courier, one explicit page per 48 sanitized text lines.
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    font = b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"
    objects.append(font)
    page_ids = []
    for first in range(0, len(lines), 48):
        page_id = len(objects) + 1
        page_ids.append(page_id)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {page_id+1} 0 R >>".encode())
        clean = []
        for line in lines[first:first + 48]:
            safe = "".join(char if " " <= char <= "~" else "?" for char in line)[:110]
            clean.append("(" + safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") Tj T*")
        stream = ("BT /F1 8 Tf 36 800 Td 14 TL\n" + "\n".join(clean) + "\nET").encode("ascii")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    kids = " ".join(f"{number} 0 R" for number in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(pdf)


@router.get("/statement-download")
def download_statement(user: Owner, session: DB, format: Literal["csv", "pdf"] = "csv",
                       start: DateTime = None, end: DateTime = None):
    statement = _filtered(user.id, start=start, end=end)
    columns = statement.selected_columns
    rows = list(session.execute(statement.order_by(columns.occurred_at, columns.id).limit(1001)).mappings())
    if len(rows) > 1000:
        raise HTTPException(422, "Narrow the statement dates to at most 1000 records")
    return _document(rows, format, "paysplit-statement")


@router.get("/transactions/{transaction_id}/receipt")
def transaction_receipt(transaction_id: UUID, user: Owner, session: DB):
    row = _owned_transaction(user, session, transaction_id)
    if row["status"] not in {"confirmed", "settled", "posted"}:
        raise HTTPException(409, "Receipt is available only after settlement")
    return _document([row], "pdf", "paysplit-receipt")
