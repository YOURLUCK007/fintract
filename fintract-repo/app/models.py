"""SQLAlchemy ORM models — the FinTract database schema."""
from datetime import datetime, date

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Numeric, Index, BigInteger,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base
from .money import paise

CATEGORIES = [
    "Food", "Travel", "Shopping", "Bills", "Healthcare",
    "Entertainment", "Education", "Investments", "Others",
]


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Legacy accounts were automatically marked verified. Password inbox proof is separate.
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True)
    verification_token: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)

    # Financial profile used by the ML/advisor layer
    base_income: Mapped[float] = mapped_column("monthly_income", Numeric(18, 2, asdecimal=False), default=0.0)
    risk_tolerance: Mapped[int] = mapped_column(Integer, default=3)  # 1..5
    currency: Mapped[str] = mapped_column(String(8), default="INR")
    # Stripe subscription (optional premium tier)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    expenses: Mapped[list["Expense"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    goals: Mapped[list["Goal"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    assets: Mapped[list["Asset"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    liabilities: Mapped[list["Liability"]] = relationship(back_populates="user", cascade="all, delete-orphan")


    income_entries: Mapped[list["IncomeEntry"]] = relationship(cascade="all, delete-orphan")
    caps: Mapped[list["BudgetLimit"]] = relationship(cascade="all, delete-orphan")

    @property
    def recurring_income(self):
        return (paise(self.base_income or 0) + sum(e.cents for e in self.income_entries if e.recurring)) / 100

    @property
    def monthly_income(self):
        return (paise(self.recurring_income) + sum(e.cents for e in self.income_entries
                if not e.recurring and 0 <= (date.today() - e.received).days < 30)) / 100

    @monthly_income.setter
    def monthly_income(self, value):
        self.base_income = value

    @property
    def limits(self):
        return {c.category: c.cents for c in self.caps}


class IncomeEntry(Base):
    __tablename__ = "income_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    source: Mapped[str] = mapped_column(String(80))
    cents: Mapped[int] = mapped_column(BigInteger)
    recurring: Mapped[bool] = mapped_column(Boolean)
    received: Mapped[date] = mapped_column(Date)


class BudgetLimit(Base):
    __tablename__ = "budget_limits"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    category: Mapped[str] = mapped_column(String(40), primary_key=True)
    cents: Mapped[int] = mapped_column(BigInteger)


class PasswordReset(Base):
    """One live challenge per password account. No plaintext codes."""
    __tablename__ = "password_resets"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    code_digest: Mapped[str] = mapped_column(String(64))
    sent_at: Mapped[int] = mapped_column(Integer)
    attempts_left: Mapped[int] = mapped_column(Integer)


class LoginSession(Base):
    """The public ID identifies a sign-in. Authentication also requires a signed JWT."""
    __tablename__ = "login_sessions"

    id: Mapped[str] = mapped_column(String(48), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    method: Mapped[str] = mapped_column(String(16))
    device: Mapped[str] = mapped_column(String(64))
    signed_in_at: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[int] = mapped_column(Integer)
    revoked_at: Mapped[int | None] = mapped_column(Integer)
    user: Mapped["User"] = relationship()


class InboxVerification(Base):
    """One-time inbox proof. Keep the original table and existing Gmail proofs."""
    __tablename__ = "gmail_verifications"

    mailbox: Mapped[str] = mapped_column(String(64), primary_key=True)
    verified_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    code_digest: Mapped[str | None] = mapped_column(String(64))
    sent_at: Mapped[int] = mapped_column(Integer)
    attempts_left: Mapped[int] = mapped_column(Integer)


class Expense(Base):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(String(400), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(18, 2, asdecimal=False), nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="Others", index=True)
    spent_on: Mapped[date] = mapped_column(Date, default=date.today, index=True)
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=False)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="expenses")


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    emoji: Mapped[str] = mapped_column(String(8), default="🎯")
    target_amount: Mapped[float] = mapped_column(Numeric(18, 2, asdecimal=False), nullable=False)
    saved_amount: Mapped[float] = mapped_column(Numeric(18, 2, asdecimal=False), default=0.0)
    monthly_contribution: Mapped[float] = mapped_column(Numeric(18, 2, asdecimal=False), default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="goals")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40), default="info")  # overspend|bill|milestone|invest|info
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="notifications")


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), default="cash")  # cash|investment|property|gold|other
    value: Mapped[float] = mapped_column(Numeric(18, 2, asdecimal=False), default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="assets")


class Liability(Base):
    __tablename__ = "liabilities"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(40), default="loan")  # loan|credit_card|mortgage|other
    balance: Mapped[float] = mapped_column(Numeric(18, 2, asdecimal=False), default=0.0)
    monthly_payment: Mapped[float] = mapped_column(Numeric(18, 2, asdecimal=False), default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="liabilities")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(120))
    ip: Mapped[str] = mapped_column(String(64), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

Index("ix_expenses_owner_date_id", Expense.user_id, Expense.spent_on, Expense.id)
Index("ix_expenses_owner_category_date", Expense.user_id, Expense.category, Expense.spent_on)
