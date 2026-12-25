import hashlib
import itertools

from sqlalchemy.orm import Session

from app.modules.media.models import MediaItem

_counter = itertools.count(1)


def add_item(db: Session, name: str = "áo beige.jpg", **values: object) -> MediaItem:
    """A row straight into the table, without a file on disk."""
    n = next(_counter)
    item = MediaItem(
        **(
            {
                "sha256": hashlib.sha256(f"item-{n}".encode()).hexdigest(),
                "kind": "image",
                "format": "jpeg",
                "mime": "image/jpeg",
                "original_name": name,
                "name_key": name.lower(),
                "size_bytes": 1000 + n,
                "source": "upload",
            }
            | values
        )
    )
    db.add(item)
    db.commit()
    return item
