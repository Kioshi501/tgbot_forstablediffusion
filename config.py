import os
import json
from typing import Set

def load_env():
    """Загрузка переменных окружения из файлов"""
    env_files = ['.env', 'token.env', '.env.local']
    
    for env_path in env_files:
        if os.path.exists(env_path):
            print(f"📁 Найден файл конфигурации: {env_path}")
            with open(env_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        os.environ[key.strip()] = value.strip()
            return
    
    print("⚠️ Файл конфигурации не найден (.env, token.env, .env.local)")

class BanManager:
    """Управление забаненными пользователями"""
    
    def __init__(self, banned_users_file: str = "banned_users.json"):
        self.banned_users_file = banned_users_file
        self.banned_users: Set[int] = self.load_banned_users()
    
    def load_banned_users(self) -> Set[int]:
        """Загрузка списка забаненных пользователей"""
        if os.path.exists(self.banned_users_file):
            try:
                with open(self.banned_users_file, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                    if not content:
                        return set()
                    data = json.loads(content)
                    banned_set = set(data.get('banned_users', []))
                    print(f"📁 Загружено {len(banned_set)} забаненных пользователей")
                    return banned_set
            except json.JSONDecodeError as e:
                print(f"❌ Ошибка декодирования JSON в файле banned_users.json: {e}")
                return set()
            except Exception as e:
                print(f"❌ Ошибка загрузки файла банов: {e}")
                return set()
        else:
            print("📁 Файл banned_users.json не существует, создается пустой список")
            return set()
    
    def save_banned_users(self):
        """Сохранение списка забаненных пользователей"""
        try:
            import datetime
            data = {
                'banned_users': list(self.banned_users),
                'last_updated': datetime.datetime.now().isoformat()
            }
            with open(self.banned_users_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"Сохранено {len(self.banned_users)} забаненных пользователей")
        except Exception as e:
            print(f"Ошибка сохранения файла банов: {e}")
    
    def ban_user(self, user_id: int):
        """Забанить пользователя"""
        self.banned_users.add(user_id)
        self.save_banned_users()
    
    def unban_user(self, user_id: int):
        """Разбанить пользователя"""
        self.banned_users.discard(user_id)
        self.save_banned_users()
    
    def is_banned(self, user_id: int) -> bool:
        """Проверить, забанен ли пользователь"""
        return user_id in self.banned_users