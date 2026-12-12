from datetime import UTC, datetime
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import case, func, select, tuple_
from sqlalchemy.orm import Session

from app.auth import get_session, get_user, is_admin_subject
from app.finance import rearm_auto_cycles
from app.models import Beneficiary, Job, Journal, SplitRule, TransferIntent, User, Wallet

router = APIRouter()

CurrentUser = Annotated[User, Depends(get_user)]
DB = Annotated[Session, Depends(get_session)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
BankCode = Annotated[str, StringConstraints(pattern=r"^[0-9]{3,6}$")]
AccountNumber = Annotated[str, StringConstraints(pattern=r"^[0-9]{10}$")]
Kobo = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
BasisPoints = Annotated[int, Field(strict=True, gt=0, le=10000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
OwnedModel = TypeVar("OwnedModel", Wallet, Beneficiary, SplitRule)
Item = TypeVar("Item")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str | None = None
    kyc_status: str
    kyc_tier: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    country_code: str | None = None
    phone_number: str | None = None
    notification_preferences: dict[str, bool]


class ProfileInput(Input):
    first_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    last_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    country_code: Literal["NG"]
    phone_number: Annotated[str, StringConstraints(pattern=r"^\+234[789][01][0-9]{8}$")]


class Preferences(Input):
    upcoming_salary: bool = True
    monthly_summary: bool = True


class WalletInput(Input):
    name: Name
    currency: Literal["NGN"] = "NGN"
    category: Literal["Savings", "Emergency", "Rent", "Bills", "Education", "Travel", "Investment", "Other"] = "Savings"
    target_kobo: Kobo | None = None
    description: Annotated[str, Field(max_length=500)] | None = None


class WalletView(WalletInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    category: str
    balance_kobo: int = 0
    target_progress_bps: int | None = None
    split_rule_id: UUID | None = None


class BeneficiaryUpdate(Input):
    name: Name
    category: Literal["Family", "Personal", "Rent", "Utilities", "Education", "Bills", "Other"] = "Other"
    narration: Annotated[str, Field(max_length=120)] | None = None


class BeneficiaryInput(BeneficiaryUpdate):
    bank_code: BankCode
    account_number: AccountNumber
    bank_name: Name | None = None


class BeneficiaryView(BaseModel):
    id: UUID
    name: str
    bank_code: str
    account_last_four: str
    category: str
    bank_name: str | None
    account_name: str | None
    narration: str | None

    @classmethod
    def from_record(cls, record: Beneficiary):
        return cls(
            id=record.id,
            name=record.name,
            bank_code=record.bank_code,
            account_last_four=record.account_number[-4:],
            category=record.category,
            bank_name=record.bank_name,
            account_name=record.account_name,
            narration=record.narration,
        )


class BeneficiaryDetail(BeneficiaryView):
    created_at: datetime
    split_rule_id: UUID | None


class SplitRuleInput(Input):
    name: Name
    kind: Literal["fixed", "percentage"]
    amount_kobo: Kobo | None = None
    percentage_bps: BasisPoints | None = None
    wallet_id: UUID | None = None
    beneficiary_id: UUID | None = None
    priority: Annotated[int, Field(strict=True, ge=1, le=10)] = 10
    status: Literal["draft", "active", "paused"] = "draft"

    @model_validator(mode="after")
    def validate_rule(self):
        if (self.wallet_id is None) == (self.beneficiary_id is None):
            raise ValueError("Set exactly one destination")
        if self.kind == "fixed" and (self.amount_kobo is None or self.percentage_bps is not None):
            raise ValueError("A fixed rule requires only amount_kobo")
        if self.kind == "percentage" and (
            self.percentage_bps is None or self.amount_kobo is not None
        ):
            raise ValueError("A percentage rule requires only percentage_bps")
        return self


class SplitRuleView(SplitRuleInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID


class Page(BaseModel, Generic[Item]):
    items: list[Item]
    next_cursor: UUID | None


def _owned_rows(model: type[OwnedModel], user: User):
    return select(model).where(model.user_id == user.id, model.archived_at.is_(None))


def _owned(session: Session, model: type[OwnedModel], user: User, item_id: UUID) -> OwnedModel:
    result = session.scalar(_owned_rows(model, user).where(model.id == item_id))
    if result is None:
        raise HTTPException(404, "Resource not found")
    return result


def _page(session: Session, model: type[OwnedModel], user: User, after: UUID | None, limit: int):
    statement = _owned_rows(model, user).order_by(model.id).limit(limit + 1)
    if after is not None:
        statement = statement.where(model.id > after)
    rows = list(session.scalars(statement))
    return rows[:limit], rows[limit - 1].id if len(rows) > limit else None


def _lock_user(session: Session, user: User) -> None:
    session.execute(select(User.id).where(User.id == user.id).with_for_update()).scalar_one()


def _archive(session: Session, item: OwnedModel) -> Response:
    item.archived_at = datetime.now(UTC)
    session.commit()
    return Response(status_code=204)


def _assert_unused_destination(session: Session, user: User, destination_filter) -> None:
    active_rule = session.scalar(
        select(SplitRule.id)
        .where(SplitRule.user_id == user.id, SplitRule.archived_at.is_(None), destination_filter)
        .limit(1)
    )
    if active_rule is not None:
        raise HTTPException(409, "Destination is used by an active split rule")


def _validate_rule(
    session: Session, user: User, rule: SplitRuleInput, update_id: UUID | None = None
) -> None:
    if rule.wallet_id is not None:
        _owned(session, Wallet, user, rule.wallet_id)
    if rule.beneficiary_id is not None:
        _owned(session, Beneficiary, user, rule.beneficiary_id)
    if rule.status == "active":
        status = session.scalar(select(User.kyc_status).where(User.id == user.id))
        if status != "verified":
            raise HTTPException(403, "Complete KYC before activating rules")
    target = SplitRule.wallet_id == rule.wallet_id if rule.wallet_id else SplitRule.beneficiary_id == rule.beneficiary_id
    duplicate = _owned_rows(SplitRule, user).where(target)
    if update_id is not None:
        duplicate = duplicate.where(SplitRule.id != update_id)
    if session.scalar(duplicate.limit(1)) is not None:
        raise HTTPException(409, "Reconfigure the existing rule for this destination")
    if rule.percentage_bps is not None and rule.status == "active":
        statement = select(func.coalesce(func.sum(SplitRule.percentage_bps), 0)).where(
            SplitRule.user_id == user.id, SplitRule.archived_at.is_(None), SplitRule.status == "active"
        )
        if update_id is not None:
            statement = statement.where(SplitRule.id != update_id)
        if session.scalar(statement) + rule.percentage_bps > 10000:
            raise HTTPException(409, "Active percentage rules cannot exceed 10000 basis points")


@router.get("/me", response_model=UserView, tags=["identity"])
def me(user: CurrentUser):
    return user


@router.put("/me/profile", response_model=UserView, tags=["identity"])
def update_profile(body: ProfileInput, user: CurrentUser, session: DB):
    _lock_user(session, user)
    session.refresh(user)
    changes = {field: value for field, value in body.model_dump().items() if getattr(user, field) != value}
    for field, value in changes.items():
        setattr(user, field, value)
    if changes and is_admin_subject(user.auth_subject):
        session.add(Job(kind="admin_profile_audit", reference=str(uuid4()), status="done",
                        payload={"actor_id": str(user.id), "changed_fields": sorted(changes)}))
    session.commit()
    return user


@router.put("/me/notification-preferences", response_model=UserView, tags=["identity"])
def update_preferences(body: Preferences, user: CurrentUser, session: DB):
    _lock_user(session, user)
    user.notification_preferences = body.model_dump()
    session.commit()
    return user


@router.post("/wallets", response_model=WalletView, status_code=201, tags=["wallets"])
def create_wallet(body: WalletInput, user: CurrentUser, session: DB):
    wallet = Wallet(user_id=user.id, **body.model_dump())
    session.add(wallet)
    session.commit()
    return wallet


@router.get("/wallets", response_model=Page[WalletView], tags=["wallets"])
def list_wallets(user: CurrentUser, session: DB, after: UUID | None = None, limit: PageSize = 50):
    rows, next_cursor = _page(session, Wallet, user, after, limit)
    return {"items": [_wallet_view(session, wallet) for wallet in rows], "next_cursor": next_cursor}


def _wallet_view(session, wallet):
    key = f"wallet:{wallet.id}"
    balance = int(session.scalar(select(func.coalesce(func.sum(case(
        (Journal.credit_account == key, Journal.amount_kobo),
        (Journal.debit_account == key, -Journal.amount_kobo), else_=0,
    )), 0)).where(Journal.user_id == wallet.user_id)))
    rule_id = session.scalar(select(SplitRule.id).where(
        SplitRule.user_id == wallet.user_id, SplitRule.wallet_id == wallet.id, SplitRule.archived_at.is_(None),
    ).limit(1))
    result = WalletView.model_validate(wallet)
    result.balance_kobo = balance
    result.target_progress_bps = balance * 10000 // wallet.target_kobo if wallet.target_kobo else None
    result.split_rule_id = rule_id
    return result


@router.get("/wallets/{item_id}", response_model=WalletView, tags=["wallets"])
def read_wallet(item_id: UUID, user: CurrentUser, session: DB):
    return _wallet_view(session, _owned(session, Wallet, user, item_id))


@router.put("/wallets/{item_id}", response_model=WalletView, tags=["wallets"])
def update_wallet(item_id: UUID, body: WalletInput, user: CurrentUser, session: DB):
    _lock_user(session, user)
    wallet = _owned(session, Wallet, user, item_id)
    for field, value in body.model_dump().items():
        setattr(wallet, field, value)
    session.commit()
    return _wallet_view(session, wallet)


@router.delete("/wallets/{item_id}", status_code=204, tags=["wallets"])
def archive_wallet(item_id: UUID, user: CurrentUser, session: DB):
    _lock_user(session, user)
    wallet = _owned(session, Wallet, user, item_id)
    _assert_unused_destination(session, user, SplitRule.wallet_id == wallet.id)
    pending = session.scalar(select(TransferIntent.id).where(
        TransferIntent.user_id == user.id, TransferIntent.destination_id == wallet.id,
        TransferIntent.destination_kind == "wallet",
        TransferIntent.status.not_in(("settled", "failed", "reversed")),
    ).limit(1))
    if pending or _wallet_view(session, wallet).balance_kobo:
        raise HTTPException(409, "Wallet has a balance or pending activity")
    return _archive(session, wallet)


@router.post("/beneficiaries", response_model=BeneficiaryView, status_code=201, tags=["beneficiaries"])
def create_beneficiary(body: BeneficiaryInput, user: CurrentUser, session: DB):
    beneficiary = Beneficiary(user_id=user.id, **body.model_dump())
    session.add(beneficiary)
    session.commit()
    return BeneficiaryView.from_record(beneficiary)


@router.get("/beneficiaries", response_model=Page[BeneficiaryView], tags=["beneficiaries"])
def list_beneficiaries(
    user: CurrentUser, session: DB, after: UUID | None = None, limit: PageSize = 50
):
    rows, next_cursor = _page(session, Beneficiary, user, after, limit)
    return {"items": [BeneficiaryView.from_record(row) for row in rows], "next_cursor": next_cursor}


@router.get("/beneficiaries/{item_id}", response_model=BeneficiaryDetail, tags=["beneficiaries"])
def read_beneficiary(item_id: UUID, user: CurrentUser, session: DB):
    beneficiary = _owned(session, Beneficiary, user, item_id)
    rule_id = session.scalar(select(SplitRule.id).where(
        SplitRule.user_id == user.id, SplitRule.beneficiary_id == beneficiary.id, SplitRule.archived_at.is_(None),
    ).limit(1))
    return BeneficiaryDetail(
        **BeneficiaryView.from_record(beneficiary).model_dump(),
        created_at=beneficiary.created_at,
        split_rule_id=rule_id,
    )


@router.put("/beneficiaries/{item_id}", response_model=BeneficiaryView, tags=["beneficiaries"])
def update_beneficiary(item_id: UUID, body: BeneficiaryUpdate, user: CurrentUser, session: DB):
    _lock_user(session, user)
    beneficiary = _owned(session, Beneficiary, user, item_id)
    for field, value in body.model_dump().items():
        setattr(beneficiary, field, value)
    session.commit()
    return BeneficiaryView.from_record(beneficiary)


@router.delete("/beneficiaries/{item_id}", status_code=204, tags=["beneficiaries"])
def archive_beneficiary(item_id: UUID, user: CurrentUser, session: DB):
    _lock_user(session, user)
    beneficiary = _owned(session, Beneficiary, user, item_id)
    _assert_unused_destination(session, user, SplitRule.beneficiary_id == beneficiary.id)
    return _archive(session, beneficiary)


@router.post("/split-rules", response_model=SplitRuleView, status_code=201, tags=["split rules"])
def create_split_rule(body: SplitRuleInput, user: CurrentUser, session: DB):
    _lock_user(session, user)
    _validate_rule(session, user, body)
    rule = SplitRule(user_id=user.id, **body.model_dump())
    session.add(rule)
    rearm_auto_cycles(session, user.id, trigger_reference=f"rules:{uuid4()}")
    session.commit()
    return rule


@router.get("/split-rules", response_model=Page[SplitRuleView], tags=["split rules"])
def list_split_rules(
    user: CurrentUser, session: DB, after: UUID | None = None, limit: PageSize = 50,
    status: Literal["draft", "active", "paused"] | None = None,
):
    order = (SplitRule.priority, SplitRule.created_at, SplitRule.id)
    statement = _owned_rows(SplitRule, user).order_by(*order).limit(limit + 1)
    if status is not None:
        statement = statement.where(SplitRule.status == status)
    if after is not None:
        anchor = _owned(session, SplitRule, user, after)
        statement = statement.where(tuple_(*order) > (anchor.priority, anchor.created_at, anchor.id))
    rows = list(session.scalars(statement))
    return {"items": rows[:limit], "next_cursor": rows[limit - 1].id if len(rows) > limit else None}


@router.get("/split-rules/{item_id}", response_model=SplitRuleView, tags=["split rules"])
def read_split_rule(item_id: UUID, user: CurrentUser, session: DB):
    return _owned(session, SplitRule, user, item_id)


@router.put("/split-rules/{item_id}", response_model=SplitRuleView, tags=["split rules"])
def update_split_rule(item_id: UUID, body: SplitRuleInput, user: CurrentUser, session: DB):
    _lock_user(session, user)
    rule = _owned(session, SplitRule, user, item_id)
    _validate_rule(session, user, body, update_id=rule.id)
    values = body.model_dump()
    eligibility_changed = any(
        getattr(rule, field) != value for field, value in values.items() if field != "name"
    )
    for field, value in values.items():
        setattr(rule, field, value)
    if eligibility_changed:
        rearm_auto_cycles(session, user.id, trigger_reference=f"rules:{uuid4()}")
    session.commit()
    return rule


@router.delete("/split-rules/{item_id}", status_code=204, tags=["split rules"])
def archive_split_rule(item_id: UUID, user: CurrentUser, session: DB):
    _lock_user(session, user)
    rule = _owned(session, SplitRule, user, item_id)
    rule.archived_at = datetime.now(UTC)
    rearm_auto_cycles(session, user.id, trigger_reference=f"rules:{uuid4()}")
    session.commit()
    return Response(status_code=204)
