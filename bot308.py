import datetime
import time
import re
import requests
from bs4 import BeautifulSoup
import telebot
import urllib3
import os
from dotenv import load_dotenv

# Автоматически загружаем переменные
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '.env'))

# Отключаем предупреждения об отсутствии SSL-сертификата в консоли
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.environ.get("BOT_TOKEN")
CHAT_ID = os.environ.get("CHAT_ID")
URL = "https://guns.ru"
BASE_URL = "https://guns.ru"

# Интервал проверки в секундах (5 минут)
CHECK_INTERVAL = 14400 

# Ретроспективный период для первой выгрузки (меняйте здесь дату вручную)
START_DATE = datetime.datetime(2026, 5, 15) 

bot = telebot.TeleBot(BOT_TOKEN)

def clean_and_parse_date(text):
    """Парсер дат для форума Guns.ru."""
    try:
        match = re.search(r'(\d{1,4})[-.](\d{1,2})[-.](\d{1,4})', text)
        if match:
            p1, p2, p3 = match.group(1), match.group(2), match.group(3)
            if len(p1) == 4:
                return datetime.datetime(int(p1), int(p2), int(p3))
            elif len(p3) == 4:
                return datetime.datetime(int(p3), int(p2), int(p1))
    except Exception:
        pass
    return None

def get_topic_creation_date(topic_url):
    """Находит дату создания темы с обходом SSL."""
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        # ДОБАВЛЕНО: verify=False для игнорирования ошибок SSL
        response = requests.get(topic_url, headers=headers, timeout=12, verify=False)
        response.encoding = 'windows-1251'
        
        if response.status_code != 200:
            return None
            
        soup = BeautifulSoup(response.text, 'html.parser')
        for element in soup.find_all(['span', 'td', 'div']):
            text = element.get_text(strip=True)
            if '2026' in text:
                parsed_dt = clean_and_parse_date(text)
                if parsed_dt:
                    return parsed_dt
    except Exception:
        pass
    return None

def get_topics():
    """Сбор всех актуальных тем с обходом SSL."""
    topics = []
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        # ДОБАВЛЕНО: verify=False для игнорирования ошибок SSL
        response = requests.get(URL, headers=headers, timeout=15, verify=False)
        response.encoding = 'windows-1251' 
        
        if response.status_code != 200:
            print(f"[{datetime.datetime.now()}] Ошибка загрузки списка: статус {response.status_code}")
            return topics

        soup = BeautifulSoup(response.text, 'html.parser')
        all_links = soup.find_all('a', href=True)
        
        for link in all_links:
            href = link['href']
            if '/forummessage/187/' in href:
                title = link.get_text(strip=True)
                if not title or len(title) < 4 or 'страницы' in title or 'edit' in href: 
                    continue
                    
                full_url = href if href.startswith('http') else BASE_URL + href
                if {'url': full_url, 'title': title} not in topics:
                    topics.append({'url': full_url, 'title': title})
                    
        topics.reverse()
    except Exception as e:
        print(f"[{datetime.datetime.now()}] Ошибка парсинга главной страницы: {e}")
    return topics

def main():
    print(f"[{datetime.datetime.now()}] Инициализация бота...")
    welcome_text = "🤖 Бот-мониторинг Guns.ru успешно запущен!"
    
    # Безопасная отправка приветствия (не падает, если нет сети)
    try:
        bot.send_message(CHAT_ID, welcome_text)
    except Exception as e:
        print(f" Предупреждение: Telegram недоступен. Бот начнет сбор локально. ({e})")
    print(welcome_text)

    # 1. Ретроспективный сбор
    print(f"[{datetime.datetime.now()}] Сбор ссылок с проверкой дат (цель: с {START_DATE.strftime('%d.%m.%Y')})...")
    all_current_topics = get_topics()
    
    sent_topics = set()
    valid_initial_count = 0
    
    print(f"Всего найдено ссылок для проверки: {len(all_current_topics)}")
    
    for topic in all_current_topics:
        print(f"Проверяю тему: {topic['title'][:40]}...")
        creation_date = get_topic_creation_date(topic['url'])
        
        if creation_date is not None and creation_date >= START_DATE:
            date_str_log = creation_date.strftime('%Y-%m-%d')
            message = f"📌 *{topic['title']}*\n📅 Создано: {date_str_log}\n🔗 {topic['url']}"
            
            try:
                bot.send_message(CHAT_ID, message, parse_mode="Markdown")
                sent_topics.add(topic['url'])
                valid_initial_count += 1
                print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Ссылка отправлена: {topic['title']}")
                time.sleep(2)
            except Exception as e:
                print(f"Ошибка отправки сообщения (возможно нет сети): {e}")
                # Все равно добавляем в отправленные, чтобы не дублировать при восстановлении сети
                sent_topics.add(topic['url'])
        else:
            sent_topics.add(topic['url'])
            
    try:
        bot.send_message(CHAT_ID, f"✅ Первоначальная выгрузка завершена. Всего отправлено: {valid_initial_count}")
    except:
        pass
    
    # 2. Режим дежурства
    try:
        bot.send_message(CHAT_ID, "⏳ Бот перешел в режим дежурства. Ожидание новых тем...")
    except:
        pass
    print(f"[{datetime.datetime.now()}] Бот на дежурстве...")
    
    while True:
        try:
            time.sleep(CHECK_INTERVAL)
            current_check_topics = get_topics()
            
            for topic in current_check_topics:
                if topic['url'] not in sent_topics:
                    message = f"🔔 *Появилась новая тема!*\n\n*{topic['title']}*\n🔗 {topic['url']}"
                    try:
                        bot.send_message(CHAT_ID, message, parse_mode="Markdown")
                        sent_topics.add(topic['url'])
                        print(f"[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Отправлена НОВАЯ ссылка: {topic['title']}")
                    except Exception as e:
                        print(f"Ошибка отправки новой темы: {e}")
        except Exception as e:
            print(f"Ошибка в цикле дежурства: {e}")

if __name__ == "__main__":
    while True:
        try:
            main()
        except KeyboardInterrupt:
            print(f"\n[{datetime.datetime.now()}] 🛑 Работа чат-бота завершена.")
            break
        except Exception as e:
            print(f"Критический сбой сети: {e}. Перезапуск через 15 сек...")
            time.sleep(15)