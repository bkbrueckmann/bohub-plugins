from app.models.personal import FavoriteItem

_FAVORITES: dict[str, FavoriteItem] = {}


def list_favorites() -> list[FavoriteItem]:
    return list(_FAVORITES.values())


def add_favorite(item: FavoriteItem) -> FavoriteItem:
    _FAVORITES[item.id] = item
    return item


def remove_favorite(item_id: str) -> bool:
    return _FAVORITES.pop(item_id, None) is not None


def reset_favorites() -> None:
    _FAVORITES.clear()
