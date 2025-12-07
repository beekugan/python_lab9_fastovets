import psycopg2
from faker import Faker
import random
from datetime import date, timedelta
from prettytable import PrettyTable

# Налаштування підключення
DB_CONFIG = {
    'dbname': 'rental_db',
    'user': 'user',
    'password': 'password',
    'host': 'localhost',
    'port': '5432'
}

fake = Faker('uk_UA') # Генеруємо українські дані

def get_connection():
    return psycopg2.connect(**DB_CONFIG)

def create_tables(cursor):
    print("--- Створення таблиць ---")
    
    # 1. Орендарі (Tenants)
    cursor.execute("""
        DROP TABLE IF EXISTS rentals;
        DROP TABLE IF EXISTS premises;
        DROP TABLE IF EXISTS tenants;

        CREATE TABLE tenants (
            tenant_id SERIAL PRIMARY KEY,
            company_name VARCHAR(100) NOT NULL,
            manager VARCHAR(100),
            phone VARCHAR(20)
        );
    """)

    # 2. Приміщення (Premises)
    # decoration: звичайне, поліпшене, євро
    cursor.execute("""
        CREATE TABLE premises (
            room_number INT PRIMARY KEY,
            area DECIMAL(10, 2) NOT NULL,
            price_per_m2 DECIMAL(10, 2) NOT NULL,
            floor INT,
            has_phone BOOLEAN DEFAULT FALSE,
            decoration VARCHAR(20) CHECK (decoration IN ('звичайне', 'поліпшене', 'євро'))
        );
    """)

    # 3. Оренда (Rentals)
    # purpose: офіс, кіоск, склад
    cursor.execute("""
        CREATE TABLE rentals (
            contract_number SERIAL PRIMARY KEY,
            start_date DATE NOT NULL,
            duration_days INT NOT NULL,
            purpose VARCHAR(20) CHECK (purpose IN ('офіс', 'кіоск', 'склад')),
            tenant_id INT REFERENCES tenants(tenant_id),
            room_number INT REFERENCES premises(room_number)
        );
    """)

def populate_data(cursor):
    print("--- Генерація даних ---")
    
    # 1. Заповнюємо Орендарів (5 записів)
    tenant_ids = []
    for _ in range(5):
        cursor.execute(
            "INSERT INTO tenants (company_name, manager, phone) VALUES (%s, %s, %s) RETURNING tenant_id",
            (fake.company(), fake.name(), fake.phone_number())
        )
        tenant_ids.append(cursor.fetchone()[0])

    # 2. Заповнюємо Приміщення (11 записів)
    room_numbers = []
    decorations = ['звичайне', 'поліпшене', 'євро']
    
    for i in range(1, 12):
        room_num = 100 + i
        cursor.execute("""
            INSERT INTO premises (room_number, area, price_per_m2, floor, has_phone, decoration)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            room_num,
            round(random.uniform(20.0, 150.0), 2),
            round(random.uniform(100.0, 500.0), 2),
            random.randint(1, 5),
            random.choice([True, False]),
            random.choice(decorations)
        ))
        room_numbers.append(room_num)

    # 3. Заповнюємо Договори оренди (11 записів)
    purposes = ['офіс', 'кіоск', 'склад']
    
    for _ in range(11):
        cursor.execute("""
            INSERT INTO rentals (start_date, duration_days, purpose, tenant_id, room_number)
            VALUES (%s, %s, %s, %s, %s)
        """, (
            fake.date_between(start_date='-1y', end_date='today'),
            random.randint(30, 365),
            random.choice(purposes),
            random.choice(tenant_ids),
            random.choice(room_numbers)
        ))

def execute_queries(cursor):
    print("\n--- Виконання запитів (Варіант 11) ---")

    def print_result(title, query, params=None):
        print(f"\n>>> {title}")
        cursor.execute(query, params)
        
        # Отримуємо назви колонок
        col_names = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        
        if not rows:
            print("Немає даних.")
            return

        table = PrettyTable()
        table.field_names = col_names
        for row in rows:
            table.add_row(row)
        print(table)

    # 1. Орендарі, які орендують під СКЛАД (сортування по фірмі)
    q1 = """
    SELECT DISTINCT t.company_name, t.manager, r.purpose
    FROM tenants t
    JOIN rentals r ON t.tenant_id = r.tenant_id
    WHERE r.purpose = 'склад'
    ORDER BY t.company_name;
    """
    print_result("1. Орендарі (мета: СКЛАД)", q1)

    # 2. Загальна орендна плата за приміщення (Обчислювальне поле)
    # Формула: Площа * Ціна за м2
    q2 = """
    SELECT room_number, area, price_per_m2, 
           (area * price_per_m2) as total_rent_price
    FROM premises;
    """
    print_result("2. Загальна вартість оренди кожного приміщення", q2)

    # 3. Загальна площа за типом оздоблення (Підсумковий запит)
    q3 = """
    SELECT decoration, SUM(area) as total_area
    FROM premises
    GROUP BY decoration;
    """
    print_result("3. Загальна площа по типах оздоблення", q3)

    # 4. Кінцева дата дії договору (Обчислювальне поле)
    # PostgreSQL дозволяє додавати дні (integer) до дати
    q4 = """
    SELECT contract_number, start_date, duration_days, 
           (start_date + duration_days * INTERVAL '1 day')::date as end_date
    FROM rentals;
    """
    print_result("4. Дата закінчення договорів", q4)

    # 5. Перехресний запит (Кількість приміщень: Оздоблення vs Призначення)
    # Це складний запит. Ми рахуємо, скільки приміщень з певним оздобленням здано під офіс, кіоск, склад.
    q5 = """
    SELECT 
        p.decoration,
        COUNT(*) FILTER (WHERE r.purpose = 'офіс') as office_count,
        COUNT(*) FILTER (WHERE r.purpose = 'кіоск') as kiosk_count,
        COUNT(*) FILTER (WHERE r.purpose = 'склад') as warehouse_count
    FROM premises p
    JOIN rentals r ON p.room_number = r.room_number
    GROUP BY p.decoration;
    """
    print_result("5. Перехресний запит (Оздоблення vs Призначення)", q5)

    # 6. Запит з параметром (Приміщення за типом оздоблення)
    selected_decoration = 'євро' # Параметр
    q6 = """
    SELECT * FROM premises WHERE decoration = %s;
    """
    print_result(f"6. Всі приміщення з оздобленням '{selected_decoration}'", q6, (selected_decoration,))

def main():
    try:
        conn = get_connection()
        conn.autocommit = True 
        cursor = conn.cursor()
        
        create_tables(cursor)
        populate_data(cursor)
        execute_queries(cursor)
        
        cursor.close()
        conn.close()
        print("\nРобота завершена успішно.")
    except Exception as e:
        print(f"Помилка: {e}")

if __name__ == "__main__":
    main()