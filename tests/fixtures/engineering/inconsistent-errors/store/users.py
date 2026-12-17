from store.errors import NotFound

USERS = {}


def get_user(user_id):
    try:
        return USERS[user_id]
    except KeyError:
        raise NotFound(f"user {user_id}") from None
