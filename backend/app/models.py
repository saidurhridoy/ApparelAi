from sqlalchemy import (Column, Integer, String, Float, Boolean, DateTime, ForeignKey,
                        Text, JSON, LargeBinary)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

class Organization(Base):
    __tablename__ = "organizations"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    type = Column(String, default="factory")  # factory, buying_house, individual
    created_at = Column(DateTime, server_default=func.now())
    users = relationship("User", back_populates="organization")
    products = relationship("Product", back_populates="organization")

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)
    role = Column(String, default="individual")  # individual, factory_admin, merchandiser, designer, team_member, super_admin
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)
    is_active = Column(Boolean, default=True)
    locale = Column(String, default="en")
    created_at = Column(DateTime, server_default=func.now())
    organization = relationship("Organization", back_populates="users")
    products = relationship("Product", back_populates="owner")
    subscriptions = relationship("Subscription", back_populates="user")

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    garment_type = Column(String, nullable=True)  # polo, tshirt, shirt, trouser, etc.
    description = Column(Text, nullable=True)
    status = Column(String, default="draft")  # draft, review, approved
    revision = Column(Integer, default=1)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)
    ai_analysis = Column(JSON, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    owner = relationship("User", back_populates="products")
    organization = relationship("Organization", back_populates="products")
    techpack = Column(JSON, nullable=True)  # structured tech pack: cutting, sewing, materials
    measurements = relationship("Measurement", back_populates="product", cascade="all, delete-orphan")
    bom_items = relationship("BOMItem", back_populates="product", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="product", cascade="all, delete-orphan")

class Measurement(Base):
    __tablename__ = "measurements"
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    point_of_measure = Column(String, nullable=False)
    size = Column(String, nullable=True)
    value_cm = Column(Float, nullable=True)
    tolerance_cm = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    product = relationship("Product", back_populates="measurements")

class BOMItem(Base):
    __tablename__ = "bom_items"
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    item_type = Column(String, nullable=False)  # fabric, trim, button, thread, label, packaging
    name = Column(String, nullable=False)
    specification = Column(Text, nullable=True)
    quantity_per_unit = Column(Float, nullable=True)
    unit = Column(String, nullable=True)
    product = relationship("Product", back_populates="bom_items")

class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    doc_type = Column(String, nullable=False)  # techpack_pdf, costing_excel, bom_excel, measurement_excel
    title = Column(String, nullable=False)
    file_path = Column(String, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    product = relationship("Product", back_populates="documents")

class Subscription(Base):
    __tablename__ = "subscriptions"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    plan = Column(String, default="free")
    status = Column(String, default="active")
    created_at = Column(DateTime, server_default=func.now())
    user = relationship("User", back_populates="subscriptions")

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String, nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class Feedback(Base):
    """Instant, no-login-required feedback. Deliberately minimal PII.

    `user_id` is set when the sender happens to be signed in; `contact` is only
    stored if the sender chooses to leave an email so we can reply.
    """
    __tablename__ = "feedback"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    name = Column(String, nullable=True)
    contact = Column(String, nullable=True)          # optional email for a reply
    category = Column(String, default="general")     # general, bug, idea, pricing, complaint, praise
    rating = Column(Integer, nullable=True)          # 1..5, optional
    message = Column(Text, nullable=False)
    page = Column(String, nullable=True)             # which screen they were on
    status = Column(String, default="new")           # new, read, resolved
    created_at = Column(DateTime, server_default=func.now())
    user = relationship("User")


class DocumentFile(Base):
    """Durable copy of a generated file.

    Serverless hosts (Vercel) have a read-only filesystem apart from /tmp, and /tmp is
    per-instance and wiped between invocations. Keeping the bytes in the database means a
    document the user generated is still downloadable later, with no extra service.
    `documents.file_path` remains the fast path when a real disk/volume is available.
    """
    __tablename__ = "document_files"
    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    content_type = Column(String, nullable=False)
    size_bytes = Column(Integer, nullable=True)
    data = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
