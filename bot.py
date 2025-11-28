import os
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes
from deep_translator import GoogleTranslator

from config import load_env, BanManager
from configs.logger_config import setup_logging
from configs.rate_limiter import RateLimiter
from configs.bot_handlers import BotHandlers
from configs.generation_engine import GenerationEngine
from configs.api_utils import APIUtils
from configs.notification_system import NotificationSystem
from configs.lora_manager import LoraManager

import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')


class StableDiffusionWebUIBot:
    def __init__(self, telegram_token, webui_url="http://127.0.0.1:7860/"):
        # Инициализация логгера в первую очередь
        self.logger = setup_logging()

        self.telegram_token = telegram_token
        self.webui_url = webui_url.rstrip('/')
        self.api_url = f"{self.webui_url}/sdapi/v1"
        self.logger_bot_token = os.getenv("LOGGER_BOT_TOKEN")
        self.log_chat_id = os.getenv("LOG_CHAT_ID")
        self.admin_password = os.getenv("ADMIN_PASSWORD", "admin123")
        self.image_save_path = "generated_images"

        # Инициализация менеджера банов
        self.ban_manager = BanManager()

        # Инициализация ограничителя запросов
        self.rate_limiter = RateLimiter(max_requests=5, cooldown_minutes=10)

        os.makedirs(self.image_save_path, exist_ok=True)
        self.authorized_users = set()

        # Инициализация логгера для отправки логов
        if self.logger_bot_token and self.log_chat_id:
            self.logger_app = Application.builder().token(self.logger_bot_token).build()
        else:
            self.logger_app = None
            self.logger.warning("Логирование не настроено: отсутствует LOGGER_BOT_TOKEN или LOG_CHAT_ID")

        # Инициализация переводчика
        try:
            self.translator = GoogleTranslator(source='auto', target='en')
            self.logger.info("Переводчик успешно инициализирован")
        except Exception as e:
            self.logger.error(f"Ошибка инициализации переводчика: {e}")
            self.translator = None

        # Инициализация системы уведомлений
        self.notification_system = NotificationSystem(self)

        # Инициализация обработчиков (после системы уведомлений)
        self.handlers = BotHandlers(self)

        # Инициализация движка генерации
        self.generation_engine = GenerationEngine(self)

        # Инициализация API утилит
        self.api_utils = APIUtils(self)

        # Инициализация LoRA Manager
        self.lora_manager = LoraManager(self)
        self.logger.info("LoRA Manager успешно инициализирован")

    # Делегирование методов к соответствующим модулям
    def check_webui_status(self):
        return self.api_utils.check_webui_status()

    async def get_current_model(self):
        return await self.api_utils.get_current_model()

    async def get_models_list(self):
        return await self.api_utils.get_models_list()

    async def change_model(self, model_info):
        return await self.api_utils.change_model(model_info)

    def is_authorized(self, user_id: int):
        return self.api_utils.is_authorized(user_id)

    async def send_log(self, message: str, log_type: str = "INFO"):
        return await self.api_utils.send_log(message, log_type)

    async def process_generation_request(self, update, prompt):
        return await self.generation_engine.process_generation_request(update, prompt)

    def run(self):
        """Запуск бота"""
        application = Application.builder().token(self.telegram_token).build()

        # Сохраняем ссылку на application для системы уведомлений
        self.application = application

        async def post_init(application):
            await self.generation_engine.start_queue_processor()

            application.post_init = post_init

        # Регистрация обработчиков команд
        application.add_handler(CommandHandler("start", self.handlers.start))
        application.add_handler(CommandHandler("help", self.handlers.help_command))
        application.add_handler(CommandHandler("g", self.handlers.generate_image))
        application.add_handler(CommandHandler("auth", self.handlers.auth_command))
        application.add_handler(CommandHandler("logout", self.handlers.logout_command))
        application.add_handler(CommandHandler("status", self.handlers.status_command))
        application.add_handler(CommandHandler("models", self.handlers.models_command))
        application.add_handler(CommandHandler("setmodel", self.handlers.setmodel_command))
        application.add_handler(CommandHandler("ban", self.handlers.ban_command))
        application.add_handler(CommandHandler("unban", self.handlers.unban_command))
        application.add_handler(CommandHandler("banlist", self.handlers.banlist_command))
        application.add_handler(CommandHandler("cancel", self.handlers.cancel_command))
        application.add_handler(CommandHandler("pending", self.handlers.pending_command))

        # Команды системы уведомлений
        application.add_handler(CommandHandler("notify", self.notification_system.send_notification_command))
        application.add_handler(CommandHandler("users", self.notification_system.get_users_stats_command))

        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.lora_manager.handle_lora_url))
        application.add_handler(CallbackQueryHandler(self.lora_manager.handle_callback))


        # Команды множественной генерации
        for i in range(2, 11):
            application.add_handler(CommandHandler(f"gx{i}", self.handlers.generate_multiple_command))

        # Обработчик текстовых сообщений (включает проверку CivitAI ссылок)
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handlers.handle_text_message))
        application.add_error_handler(self.handlers.error_handler)

        self.logger.info("Запуск Telegram бота для WebUI...")

        # Используем встроенный механизм python-telegram-bot
        try:
            application.run_polling(allowed_updates=Update.ALL_TYPES)
        except KeyboardInterrupt:
            self.logger.info("Получен сигнал остановки")
        except Exception as e:
            self.logger.error(f"Ошибка при запуске бота: {e}")
            raise


def main():
    load_env()

    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")

    if not telegram_token:
        print("❌ Не найден TELEGRAM_BOT_TOKEN")
        print("\n🔧 Способы установки токенов:")
        print("1. Создайте файл .env в папке с ботом:")
        print("   TELEGRAM_BOT_TOKEN=ваш_основной_токен_здесь")
        print("   LOGGER_BOT_TOKEN=ваш_логгер_токен_здесь")
        print("   LOG_CHAT_ID=идентификатор_чата_для_логов")
        print("   ADMIN_PASSWORD=ваш_пароль_для_админ_команд")
        print("\n2. Установите через командную строку:")
        print("   set TELEGRAM_BOT_TOKEN=ваш_токен")
        print("   set LOGGER_BOT_TOKEN=ваш_логгер_токен")
        print("   set LOG_CHAT_ID=идентификатор_чата")
        print("   set ADMIN_PASSWORD=ваш_пароль")
        print("   python bot.py")
        print("\n3. Или отредактируйте код, вставив токены напрямую")

        token_input = input("Введите TELEGRAM_BOT_TOKEN: ").strip()
        if token_input:
            telegram_token = token_input
        else:
            return

    # Упрощенная проверка токена
    try:
        # Простая проверка формата токена
        if ':' not in telegram_token or len(telegram_token.split(':')) != 2:
            print("❌ Неверный формат токена")
            return
        print("✅ Формат токена корректен")
    except Exception as e:
        print(f"❌ Ошибка при проверке токена: {e}")
        return

    logger_token = os.getenv("LOGGER_BOT_TOKEN")
    log_chat_id = os.getenv("LOG_CHAT_ID")
    admin_password = os.getenv("ADMIN_PASSWORD")

    if not logger_token or not log_chat_id:
        print("⚠️ ПРЕДУПРЕЖДЕНИЕ: Не настроено логирование")
        print("Добавьте в .env файл:")
        print("LOGGER_BOT_TOKEN=токен_бота_для_логов")
        print("LOG_CHAT_ID=id_чата_для_логов")

    if not admin_password:
        print("⚠️ ПРЕДУПРЕЖДЕНИЕ: Используется пароль по умолчанию (admin123)")
        print("Добавьте в .env файл:")
        print("ADMIN_PASSWORD=ваш_безопасный_пароль")

    bot = StableDiffusionWebUIBot(
        telegram_token=telegram_token,
        webui_url="http://127.0.0.1:7860"
    )

    print("🚀 Запуск бота...")
    print(f"🔑 Пароль для админ команд: {bot.admin_password}")
    print("📋 Админ команды: /status, /models, /setmodel, /notify, /users")
    print("🎨 LoRA команды: /loras, /pendingloras (для админов)")
    print("🔗 Вставьте ссылку с CivitAI для загрузки LoRA")
    print("🔐 Для доступа используйте: /auth <пароль>")
    print(f"🖥️ Сервер: {bot.webui_url}")
    print("⌨️ Нажмите Ctrl+C для остановки")

    bot.run()


if __name__ == "__main__":
    main()