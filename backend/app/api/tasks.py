from flask import Blueprint, g, jsonify, request

from ..extensions import db
from ..models import Event
from ..privacy import can_view, visible_events
from .auth import current_user, login_required, write_required
from .events import apply_payload

bp = Blueprint("tasks", __name__, url_prefix="/api/tasks")


def _tasks():
    query = visible_events(Event.query.filter_by(kind="task"), current_user())
    return query.order_by(Event.stop_date_time.is_(None), Event.stop_date_time).all()


def _find_task(task_id):
    task = db.session.get(Event, task_id)
    if not task or task.kind != "task" or not can_view(task, g.user):
        return None
    return task


@bp.get("")
@login_required
def list_tasks():
    status = request.args.get("status", "all")
    items = [t.to_dict() for t in _tasks()]
    if status == "open":
        items = [t for t in items if not t["is_done"]]
    elif status == "done":
        items = [t for t in items if t["is_done"]]
    return jsonify({"items": items})


@bp.post("")
@write_required
def create_task():
    data = request.get_json(silent=True) or {}
    if not (data.get("title") or "").strip():
        return jsonify({"error": "title is required"}), 400
    task = Event(kind="task")
    apply_payload(task, data)
    task.kind = "task"
    private = bool(data.get("private"))
    task.is_private = private
    task.owner_id = g.user.id if private else None
    db.session.add(task)
    db.session.commit()
    return jsonify({"task": task.to_dict()}), 201


@bp.put("/<int:task_id>")
@write_required
def update_task(task_id):
    task = _find_task(task_id)
    if not task:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(silent=True) or {}
    apply_payload(task, data)
    task.kind = "task"
    if "private" in data:
        private = bool(data.get("private"))
        if private:
            # Whoever turns a public task private becomes its author.
            if not task.is_private or task.owner_id is None:
                task.owner_id = g.user.id
        else:
            task.owner_id = None
        task.is_private = private
    db.session.commit()
    return jsonify({"task": task.to_dict()})


@bp.delete("/<int:task_id>")
@write_required
def delete_task(task_id):
    task = _find_task(task_id)
    if not task:
        return jsonify({"error": "not found"}), 404
    db.session.delete(task)
    db.session.commit()
    return jsonify({"ok": True})
