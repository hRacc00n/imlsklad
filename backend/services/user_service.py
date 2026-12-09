from utils.file_loader import load_json, save_json
from utils.security import hash_password, is_password_hashed, verify_password


def get_all_users():
    """Получить всех пользователей"""
    return load_json('users.json')


def save_users(users):
    """Сохранить всех пользователей"""
    save_json('users.json', users)


def find_user_by_id(user_id):
    """Найти пользователя по ID"""
    users = get_all_users()
    for user in users:
        if user.get('id') == user_id:
            return user
    return None


def find_user_by_name(name):
    """Найти пользователя по имени"""
    users = get_all_users()
    for user in users:
        if user.get('name') == name:
            return user
    return None


def find_user_by_login_and_password(login, password):
    """
    Найти пользователя по логину и паролю.
    Если пароль в users.json ещё хранится в открытом виде —
    автоматически хэширует и сохраняет его при успешном входе.
    """
    if not login or not password:
        return None

    users = get_all_users()
    for i, user in enumerate(users):
        if user.get('login') == login:
            stored_password = user.get('password', '')
            if verify_password(stored_password, password):
                if not is_password_hashed(stored_password):
                    users[i]['password'] = hash_password(password)
                    save_users(users)
                return users[i]
            return None
    return None


def migrate_plaintext_passwords():
    """
    Однократно хэширует все пароли в users.json,
    которые ещё хранятся в открытом виде.
    """
    users = get_all_users()
    changed = False

    for user in users:
        stored_password = user.get('password', '')
        if stored_password and not is_password_hashed(stored_password):
            user['password'] = hash_password(stored_password)
            changed = True

    if changed:
        save_users(users)
        print('[SECURITY] Пароли в users.json успешно переведены в хэш')