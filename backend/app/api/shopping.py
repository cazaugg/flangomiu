from flask import Blueprint, jsonify, request
from sqlalchemy import func

from ..extensions import db
from ..models import ShoppingItem, ShoppingList, ShoppingTemplate
from .auth import login_required, write_required

bp = Blueprint("shopping", __name__, url_prefix="/api/shopping")

MAX_LIST_NAME = 120
MAX_ITEM_NAME = 255


def _error(message, status=400):
    return jsonify({"error": message}), status


def _clean_name(value):
    return (value or "").strip()


def _find_list(raw_id):
    try:
        list_id = int(raw_id)
    except (TypeError, ValueError):
        return None
    return db.session.get(ShoppingList, list_id)


def _list_name_taken(name, exclude_id=None):
    target = name.casefold()
    return any(
        shopping_list.id != exclude_id
        and shopping_list.name.casefold() == target
        for shopping_list in ShoppingList.query.all()
    )


def _next_list_position():
    current = db.session.query(func.max(ShoppingList.position)).scalar()
    return current + 1 if current is not None else 0


def _next_item_position(list_id):
    current = (
        db.session.query(func.max(ShoppingItem.position))
        .filter(ShoppingItem.list_id == list_id)
        .scalar()
    )
    return current + 1 if current is not None else 0


def _ensure_template(list_id, name):
    """Return the regular item for this list, creating it when needed."""
    target = name.casefold()
    for template in ShoppingTemplate.query.filter_by(list_id=list_id).all():
        if template.name.casefold() == target:
            return template
    template = ShoppingTemplate(list_id=list_id, name=name)
    db.session.add(template)
    db.session.flush()
    return template


def _template_dict(template):
    return template.to_dict() if template else None


def _validate_ids(raw_ids):
    if not isinstance(raw_ids, list):
        return None
    try:
        ids = [int(value) for value in raw_ids]
    except (TypeError, ValueError):
        return None
    if len(ids) != len(set(ids)):
        return None
    return ids


# --- Lists -----------------------------------------------------------------


@bp.post("/lists")
@write_required
def create_list():
    data = request.get_json(silent=True) or {}
    name = _clean_name(data.get("name"))
    if not name:
        return _error("name is required")
    if len(name) > MAX_LIST_NAME:
        return _error(f"name must be at most {MAX_LIST_NAME} characters")
    if _list_name_taken(name):
        return _error("a list with this name already exists")

    shopping_list = ShoppingList(name=name, position=_next_list_position())
    db.session.add(shopping_list)
    db.session.commit()
    return jsonify({"list": shopping_list.to_dict()}), 201


@bp.put("/lists/<int:list_id>")
@write_required
def update_list(list_id):
    shopping_list = db.session.get(ShoppingList, list_id)
    if not shopping_list:
        return _error("not found", 404)

    data = request.get_json(silent=True) or {}
    if "name" in data:
        name = _clean_name(data.get("name"))
        if not name:
            return _error("name is required")
        if len(name) > MAX_LIST_NAME:
            return _error(f"name must be at most {MAX_LIST_NAME} characters")
        if _list_name_taken(name, exclude_id=shopping_list.id):
            return _error("a list with this name already exists")
        shopping_list.name = name

    db.session.commit()
    return jsonify({"list": shopping_list.to_dict()})


@bp.delete("/lists/<int:list_id>")
@write_required
def delete_list(list_id):
    shopping_list = db.session.get(ShoppingList, list_id)
    if not shopping_list:
        return _error("not found", 404)
    # Items and templates are removed through the relationship cascade.
    db.session.delete(shopping_list)
    db.session.commit()
    return jsonify({"ok": True})


@bp.put("/lists/order")
@write_required
def reorder_lists():
    data = request.get_json(silent=True) or {}
    ids = _validate_ids(data.get("list_ids"))
    if ids is None:
        return _error("list_ids must be a list of unique ids")

    lists = {shopping_list.id: shopping_list for shopping_list in ShoppingList.query.all()}
    if any(list_id not in lists for list_id in ids):
        return _error("unknown list")

    ordered = [lists[list_id] for list_id in ids]
    supplied = set(ids)
    rest = [
        shopping_list
        for shopping_list in sorted(
            lists.values(), key=lambda item: (item.position or 0, item.id)
        )
        if shopping_list.id not in supplied
    ]
    for position, shopping_list in enumerate(ordered + rest):
        shopping_list.position = position

    db.session.commit()
    return jsonify({"lists": [item.to_dict() for item in ordered + rest]})


# --- Items -----------------------------------------------------------------


@bp.post("/items")
@write_required
def create_item():
    data = request.get_json(silent=True) or {}
    shopping_list = _find_list(data.get("list_id"))
    if not shopping_list:
        return _error("unknown list")

    name = _clean_name(data.get("name"))
    if not name:
        return _error("name is required")
    if len(name) > MAX_ITEM_NAME:
        return _error(f"name must be at most {MAX_ITEM_NAME} characters")

    item = ShoppingItem(
        list_id=shopping_list.id,
        name=name,
        quantity=(data.get("quantity") or "").strip()[:80],
        note=data.get("note") or "",
        position=_next_item_position(shopping_list.id),
        is_done=bool(data.get("is_done")),
        is_regular=bool(data.get("is_regular")),
    )
    db.session.add(item)
    db.session.flush()
    template = _ensure_template(shopping_list.id, name) if item.is_regular else None
    db.session.commit()
    return jsonify({"item": item.to_dict(), "template": _template_dict(template)}), 201


@bp.put("/items/<int:item_id>")
@write_required
def update_item(item_id):
    item = db.session.get(ShoppingItem, item_id)
    if not item:
        return _error("not found", 404)

    data = request.get_json(silent=True) or {}

    if data.get("list_id") is not None:
        target = _find_list(data.get("list_id"))
        if not target:
            return _error("unknown list")
        if target.id != item.list_id:
            # Resolve the destination position before changing list_id so
            # SQLAlchemy cannot flush the moved row into the max() query.
            next_position = _next_item_position(target.id)
            item.list_id = target.id
            item.position = next_position

    if "name" in data:
        name = _clean_name(data.get("name"))
        if not name:
            return _error("name is required")
        if len(name) > MAX_ITEM_NAME:
            return _error(f"name must be at most {MAX_ITEM_NAME} characters")
        item.name = name
    if "quantity" in data:
        item.quantity = (data.get("quantity") or "").strip()[:80]
    if "note" in data:
        item.note = data.get("note") or ""
    if "is_done" in data:
        item.is_done = bool(data.get("is_done"))
    if "is_regular" in data:
        item.is_regular = bool(data.get("is_regular"))

    template = _ensure_template(item.list_id, item.name) if item.is_regular else None
    db.session.commit()
    return jsonify({"item": item.to_dict(), "template": _template_dict(template)})


@bp.delete("/items/<int:item_id>")
@write_required
def delete_item(item_id):
    item = db.session.get(ShoppingItem, item_id)
    if not item:
        return _error("not found", 404)
    db.session.delete(item)
    db.session.commit()
    return jsonify({"ok": True})


@bp.put("/items/order")
@write_required
def reorder_items():
    data = request.get_json(silent=True) or {}
    shopping_list = _find_list(data.get("list_id"))
    if not shopping_list:
        return _error("unknown list")
    ids = _validate_ids(data.get("item_ids"))
    if ids is None:
        return _error("item_ids must be a list of unique ids")

    items = {
        item.id: item
        for item in ShoppingItem.query.filter_by(list_id=shopping_list.id).all()
    }
    if any(item_id not in items for item_id in ids):
        return _error("unknown item")

    ordered = [items[item_id] for item_id in ids]
    supplied = set(ids)
    rest = [
        item
        for item in sorted(items.values(), key=lambda entry: (entry.position or 0, entry.id))
        if item.id not in supplied
    ]
    for position, item in enumerate(ordered + rest):
        item.position = position

    db.session.commit()
    return jsonify({"items": [item.to_dict() for item in ordered + rest]})


# --- Templates -------------------------------------------------------------


@bp.get("/templates")
@login_required
def list_templates():
    query = ShoppingTemplate.query
    if request.args.get("list_id") is not None:
        shopping_list = _find_list(request.args.get("list_id"))
        if not shopping_list:
            return _error("unknown list")
        query = query.filter(ShoppingTemplate.list_id == shopping_list.id)
    templates = query.order_by(
        ShoppingTemplate.list_id, ShoppingTemplate.name, ShoppingTemplate.id
    ).all()
    return jsonify({"items": [template.to_dict() for template in templates]})


@bp.delete("/templates/<int:template_id>")
@write_required
def delete_template(template_id):
    template = db.session.get(ShoppingTemplate, template_id)
    if not template:
        return _error("not found", 404)
    db.session.delete(template)
    db.session.commit()
    return jsonify({"ok": True})


# --- Bundle -----------------------------------------------------------------


@bp.get("")
@login_required
def get_shopping():
    lists = ShoppingList.query.order_by(ShoppingList.position, ShoppingList.id).all()
    items = ShoppingItem.query.order_by(
        ShoppingItem.list_id, ShoppingItem.position, ShoppingItem.id
    ).all()
    templates = ShoppingTemplate.query.order_by(
        ShoppingTemplate.list_id, ShoppingTemplate.name, ShoppingTemplate.id
    ).all()
    return jsonify(
        {
            "lists": [shopping_list.to_dict() for shopping_list in lists],
            "items": [item.to_dict() for item in items],
            "templates": [template.to_dict() for template in templates],
        }
    )
