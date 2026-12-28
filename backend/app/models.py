import re
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

ROLES = ("admin", "write", "read")
MIN_PASSWORD_LENGTH = 8

picture_event = db.Table(
    "picture_event",
    db.Column("picture_id", db.Integer, db.ForeignKey("picture.id"), primary_key=True),
    db.Column("event_id", db.Integer, db.ForeignKey("event.id"), primary_key=True),
    db.Column("position", db.Integer, default=0),
)

people_event = db.Table(
    "people_event",
    db.Column("person_id", db.Integer, db.ForeignKey("person.id"), primary_key=True),
    db.Column("event_id", db.Integer, db.ForeignKey("event.id"), primary_key=True),
)

pin_tag = db.Table(
    "pin_tag",
    db.Column("pin_id", db.Integer, db.ForeignKey("pin.id"), primary_key=True),
    db.Column("tag_id", db.Integer, db.ForeignKey("tag.id"), primary_key=True),
)

pin_people = db.Table(
    "pin_people",
    db.Column("pin_id", db.Integer, db.ForeignKey("pin.id"), primary_key=True),
    db.Column("person_id", db.Integer, db.ForeignKey("person.id"), primary_key=True),
)


IMMICH_PATH_PREFIX = "immich:"


class Picture(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    path = db.Column(db.String(512), nullable=False)
    thumb_path = db.Column(db.String(512), nullable=True)
    description = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.now)

    @property
    def is_immich(self):
        """True for pictures that reference an Immich asset instead of a local file.

        Local files are always stored as "<uuid>.<ext>", so the "immich:"
        prefix on path cannot collide with an uploaded file name.
        """
        return (self.path or "").startswith(IMMICH_PATH_PREFIX)

    @property
    def immich_asset_id(self):
        if not self.is_immich:
            return None
        return self.path[len(IMMICH_PATH_PREFIX):]

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "url": f"/api/pictures/{self.id}/file",
            "thumb": f"/api/pictures/{self.id}/thumb",
        }


class Person(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, default="")
    birthday = db.Column(db.Date, nullable=True)
    picture_id = db.Column(db.Integer, db.ForeignKey("picture.id"), nullable=True)
    picture = db.relationship("Picture", foreign_keys=[picture_id])

    # Optional login: a person without these fields has no account.
    username = db.Column(db.String(80), unique=True, nullable=True)
    password_hash = db.Column(db.String(255), nullable=True)
    role = db.Column(db.String(16), nullable=True)  # admin / write / read

    @property
    def has_login(self):
        return bool(self.username and self.password_hash)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)

    def account_dict(self):
        return {"username": self.username, "role": self.role} if self.has_login else None

    def summary(self):
        return {"id": self.id, "username": self.username, "name": self.name}

    def to_dict(self, with_account=False):
        data = {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "birthday": self.birthday.isoformat() if self.birthday else None,
            "picture": self.picture.to_dict() if self.picture else None,
        }
        if with_account:
            data["account"] = self.account_dict()
        return data

    def to_account_dict(self):
        """Payload for auth/me and login: the person plus its account fields."""
        data = self.to_dict()
        data["username"] = self.username
        data["role"] = self.role
        return data


class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    kind = db.Column(db.String(32), nullable=False, default="event")
    description = db.Column(db.Text, default="")
    location = db.Column(db.String(255), default="")
    start_date_time = db.Column(db.DateTime, nullable=True)
    stop_date_time = db.Column(db.DateTime, nullable=True)
    all_day = db.Column(db.Boolean, default=False)
    cover_picture_id = db.Column(db.Integer, db.ForeignKey("picture.id"), nullable=True)
    # Private tasks are visible only to their owner (the author).
    is_private = db.Column(db.Boolean, default=False, nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey("person.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    cover = db.relationship("Picture", foreign_keys=[cover_picture_id])
    people = db.relationship("Person", secondary=people_event, backref="events")
    pictures = db.relationship(
        "Picture",
        secondary=picture_event,
        backref="events",
        order_by=picture_event.c.position,
    )

    @property
    def is_done(self):
        ref = self.stop_date_time or self.start_date_time
        return bool(ref and ref < datetime.now())

    def to_dict(self):
        pictures = [pic.to_dict() for pic in self.pictures]
        return {
            "id": self.id,
            "title": self.title,
            "kind": self.kind,
            "description": self.description or "",
            "location": self.location or "",
            "start": self.start_date_time.isoformat() if self.start_date_time else None,
            "stop": self.stop_date_time.isoformat() if self.stop_date_time else None,
            "all_day": bool(self.all_day),
            "is_done": self.is_done,
            "private": bool(self.is_private),
            "cover": self.cover.to_dict() if self.cover else None,
            "picture_count": len(pictures),
            "people": [p.to_dict() for p in self.people],
            "pictures": pictures,
        }


class Tag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)

    def to_dict(self):
        return {"id": self.id, "name": self.name}


class Pin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    author = db.Column(db.String(255), default="")
    text = db.Column(db.Text, default="")
    image_id = db.Column(db.Integer, db.ForeignKey("picture.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    image = db.relationship("Picture", foreign_keys=[image_id])
    tags = db.relationship("Tag", secondary=pin_tag, backref="pins", order_by=Tag.name)
    people = db.relationship(
        "Person",
        secondary=pin_people,
        backref="assigned_pins",
        order_by="Person.name",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "author": self.author or "",
            "text": self.text or "",
            "image": self.image.to_dict() if self.image else None,
            "tags": [tag.to_dict() for tag in self.tags],
            "people": [person.to_dict() for person in self.people],
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Subject(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, default="")
    position = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    entries = db.relationship(
        "Knowledge",
        backref="subject",
        cascade="all, delete-orphan",
        order_by="Knowledge.updated_at.desc()",
    )

    def to_dict(self, with_entries=False):
        data = {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "position": self.position or 0,
            "entry_count": len(self.entries),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if with_entries:
            data["entries"] = [entry.to_dict(summary=True) for entry in self.entries]
        return data


class Knowledge(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subject.id"), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    content = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    def excerpt(self, length=200):
        text = re.sub(r"[#>*_`\[\]()!|~\-]+", " ", self.content or "")
        text = re.sub(r"\s+", " ", text).strip()
        return text[:length] + ("…" if len(text) > length else "")

    def to_dict(self, summary=False):
        data = {
            "id": self.id,
            "subject_id": self.subject_id,
            "title": self.title,
            "excerpt": self.excerpt(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if summary:
            data["subject_name"] = self.subject.name if self.subject else ""
        else:
            data["content"] = self.content or ""
            data["subject"] = self.subject.to_dict() if self.subject else None
        return data


class ShoppingList(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    position = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    items = db.relationship(
        "ShoppingItem",
        backref="shopping_list",
        cascade="all, delete-orphan",
        order_by="ShoppingItem.position",
    )
    templates = db.relationship(
        "ShoppingTemplate",
        backref="shopping_list",
        cascade="all, delete-orphan",
        order_by="ShoppingTemplate.name",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "position": self.position or 0,
            "item_count": len(self.items),
            "open_count": sum(1 for item in self.items if not item.is_done),
            "template_count": len(self.templates),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ShoppingItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    list_id = db.Column(
        db.Integer, db.ForeignKey("shopping_list.id"), nullable=False
    )
    name = db.Column(db.String(255), nullable=False)
    quantity = db.Column(db.String(80), default="")
    note = db.Column(db.Text, default="")
    position = db.Column(db.Integer, default=0, nullable=False)
    is_done = db.Column(db.Boolean, default=False, nullable=False)
    is_regular = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    def to_dict(self):
        return {
            "id": self.id,
            "list_id": self.list_id,
            "list_name": self.shopping_list.name if self.shopping_list else "",
            "name": self.name,
            "quantity": self.quantity or "",
            "note": self.note or "",
            "position": self.position or 0,
            "is_done": bool(self.is_done),
            "is_regular": bool(self.is_regular),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class ShoppingTemplate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    list_id = db.Column(
        db.Integer, db.ForeignKey("shopping_list.id"), nullable=False
    )
    name = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)

    def to_dict(self):
        return {
            "id": self.id,
            "list_id": self.list_id,
            "list_name": self.shopping_list.name if self.shopping_list else "",
            "name": self.name,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
