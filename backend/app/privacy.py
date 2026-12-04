"""Visibility rules for private content.

Only tasks can be private. A private task is visible to its author (the
person stored in ``Event.owner_id``) and to nobody else — admins get no
exception.
"""

from sqlalchemy import or_

from .models import Event


def visible_events(query, user):
    """Restrict an ``Event`` query to rows the given person may see."""
    if user is None:
        return query.filter(Event.is_private.is_(False))
    return query.filter(or_(Event.is_private.is_(False), Event.owner_id == user.id))


def can_view(event, user) -> bool:
    """True when the person may see the event/task."""
    if not event.is_private:
        return True
    return user is not None and event.owner_id == user.id
