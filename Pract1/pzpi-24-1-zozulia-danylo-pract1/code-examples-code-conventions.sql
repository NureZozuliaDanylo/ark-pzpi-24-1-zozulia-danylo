/*
 * Практичне заняття №1
 * Дисципліна: «Аналіз та рефакторинг коду програмного забезпечення»
 * Тема: «Основні рекомендації написання коду для мови програмування SQL»
 * Виконав: Зозуля Данило, ПЗПІ-24-1
 *
 * Приклади коду з презентації. Діалект: PostgreSQL.
 * Предметна область: база даних інтернет-магазину
 * (customers, orders, order_items, products, order_archive).
 *
 * Для кожного правила наведено два фрагменти:
 *   ДО    - код, що порушує рекомендацію;
 *   ПІСЛЯ - той самий код, оформлений за рекомендацією.
 *
 * Джерела: SQL Style Guide (S. Holywell), Mozilla SQL Style Guide,
 * SQLFluff Rules Reference, PostgreSQL Documentation, OWASP.
 */


-- ======================================================================
-- Правило 01. Ключові слова - верхнім регістром (слайд 4)
-- За: SQL Style Guide: Reserved words; Mozilla: Reserved Words
-- ======================================================================

-- ДО: queries/paid_orders_report.sql
select customerName, Count(*) cnt
from Orders
Where status = 'paid'
group By customerName;

-- ПІСЛЯ: queries/paid_orders_report.sql
SELECT
    customer_name,
    COUNT(*) AS paid_orders
FROM orders
WHERE status = 'paid'
GROUP BY customer_name;

-- Верхній регістр відділяє синтаксис мови від імен і даних: каркас запиту
-- видно з першого погляду, а змішаний регістр (Count, Where) виглядає
-- як помилка.


-- ======================================================================
-- Правило 02. Іменування: snake_case, без префіксів (слайд 5)
-- За: SQL Style Guide: Naming conventions; Mozilla: Variable Names
-- ======================================================================

-- ДО
CREATE TABLE tblOrder (
    ID      INT,
    CustID  INT,
    "Order Date" DATE,
    sum     NUMERIC(10, 2),
    status_ VARCHAR(20)
);

-- ПІСЛЯ: schema/001_create_orders.sql
CREATE TABLE orders (
    order_id    INTEGER,
    customer_id INTEGER,
    order_date  DATE,
    order_total NUMERIC(10, 2),
    status      VARCHAR(20)
);

-- Без префікса tbl, camelCase і лапок; не зарезервоване слово (sum);
-- ім'я не закінчується на «_»; однакові суфікси _id, _date, _total
-- для однакових за змістом стовпців.


-- ======================================================================
-- Правило 03. Вирівнювання: один пункт - один рядок (слайд 6)
-- За: Mozilla: Left Align Root Keywords, Code Blocks, Commas, Boolean
-- ======================================================================

-- ДО
SELECT customer_id, first_name, last_name,
  email, city FROM customers WHERE
  is_active = TRUE AND (city =
  'Kharkiv' OR city = 'Kyiv') ORDER
  BY last_name;

-- ПІСЛЯ: queries/active_customers.sql
SELECT
    customer_id,
    first_name,
    last_name,
    email,
    city
FROM customers
WHERE
    is_active = TRUE
    AND city IN ('Kharkiv', 'Kyiv')
ORDER BY last_name;

-- Кореневі ключові слова з одного стовпчика, коми в кінці рядка, AND/OR
-- на початку: diff у Git показує рівно той стовпець чи умову, що змінились.


-- ======================================================================
-- Правило 04. Явний перелік стовпців замість SELECT * (слайд 7)
-- За: Mozilla: Be Explicit; SQLFluff AM04
-- ======================================================================

-- ДО: jobs/archive_orders.sql
INSERT INTO order_archive
SELECT *
FROM orders
WHERE order_date < '2025-01-01';

-- ПІСЛЯ: jobs/archive_orders.sql
INSERT INTO order_archive (order_id, customer_id, order_date, order_total)
SELECT
    order_id,
    customer_id,
    order_date,
    order_total
FROM orders
WHERE order_date < DATE '2025-01-01';

-- Після додавання стовпця в orders запит із * або впаде, або мовчки
-- запише дані не в ті стовпці; до того ж * тягне зайві дані з диска
-- й мережею.


-- ======================================================================
-- Правило 05. Явні JOIN замість з'єднання через кому (слайд 8)
-- За: Mozilla: Joins & Join Conditions; SQLFluff AM05
-- ======================================================================

-- ДО
SELECT c.first_name, o.order_id,
       o.order_total
FROM customers c, orders o
WHERE c.customer_id = o.customer_id
  AND o.status = 'paid';

-- ПІСЛЯ: queries/paid_orders_by_customer.sql
SELECT
    c.first_name,
    o.order_id,
    o.order_total
FROM customers AS c
INNER JOIN orders AS o
    ON c.customer_id = o.customer_id
WHERE o.status = 'paid';

-- Умова з'єднання стоїть в ON окремо від фільтрів WHERE; забута умова
-- в «комовому» з'єднанні непомітно дає декартів добуток.


-- ======================================================================
-- Правило 06. Змістовні псевдоніми з явним AS (слайд 9)
-- За: SQL Style Guide: Aliasing or correlations; Mozilla: Aliases
-- ======================================================================

-- ДО: queries/order_lines.sql
SELECT a.product_name, b.quantity * b.unit_price total
FROM products a
JOIN order_items b ON a.product_id = b.product_id;

-- ПІСЛЯ: queries/order_lines.sql
SELECT
    p.product_name,
    oi.quantity * oi.unit_price AS line_total
FROM products AS p
INNER JOIN order_items AS oi
    ON p.product_id = oi.product_id;

-- Holywell радить будувати псевдонім із перших літер слів
-- (order_items -> oi). Псевдоніми a, b, c нічого не кажуть, а «total»
-- без AS легко сплутати з пропущеною комою.


-- ======================================================================
-- Правило 07. CTE (WITH) замість вкладених підзапитів (слайд 10)
-- За: Mozilla: Nested Queries
-- ======================================================================

-- ДО
SELECT customer_id, total_spent
FROM (
    SELECT customer_id,
           SUM(order_total) AS total_spent
    FROM (
        SELECT *
        FROM orders
        WHERE status = 'paid'
    ) AS t1
    GROUP BY customer_id
) AS t2
WHERE total_spent > 10000;

-- ПІСЛЯ: reports/top_customers.sql
WITH paid_orders AS (
    SELECT
        customer_id,
        order_total
    FROM orders
    WHERE status = 'paid'
),
customer_spending AS (
    SELECT
        customer_id,
        SUM(order_total) AS total_spent
    FROM paid_orders
    GROUP BY customer_id
)
SELECT
    customer_id,
    total_spent
FROM customer_spending
WHERE total_spent > 10000;


-- ======================================================================
-- Правило 08. NULL: IS NULL і NOT EXISTS (слайд 11)
-- За: PostgreSQL Docs: Comparison Operators; SQLFluff CV05
-- ======================================================================

-- ДО
SELECT customer_id
FROM customers
WHERE email = NULL;  -- завжди 0 рядків

SELECT customer_id
FROM customers
WHERE customer_id NOT IN (
    SELECT customer_id
    FROM orders  -- є NULL -> 0 рядків
);

-- ПІСЛЯ: queries/customers_without_orders.sql
SELECT customer_id
FROM customers
WHERE email IS NULL;

SELECT c.customer_id
FROM customers AS c
WHERE NOT EXISTS (
    SELECT 1
    FROM orders AS o
    WHERE o.customer_id = c.customer_id
);

-- Порівняння з NULL через «=» дає UNKNOWN, а не TRUE, тому рядки
-- не повертаються; NOT IN з NULL у підзапиті «з'їдає» весь результат,
-- NOT EXISTS - ні.


-- ======================================================================
-- Правило 09. Параметризовані запити замість конкатенації (слайд 12)
-- За: OWASP: SQL Injection Prevention Cheat Sheet
-- Приклад наведено мовою Python (код застосунку, що звертається до БД).
-- ======================================================================

/*
ДО: app/repositories/orders.py

    query = "SELECT order_id, order_total FROM orders " \
            "WHERE customer_id = " + customer_id
    cursor.execute(query)  # customer_id = "1 OR 1=1" -> усі замовлення

ПІСЛЯ: app/repositories/orders.py

    query = """
        SELECT
            order_id,
            order_total
        FROM orders
        WHERE customer_id = %s
    """
    cursor.execute(query, (customer_id,))
*/

-- Значення передається драйверу окремо від тексту запиту, тож рядок
-- «1 OR 1=1» лишається даними, а не кодом. Текст запиту теж оформлюємо
-- за тими самими правилами.


-- ======================================================================
-- Правило 10. Коментар пояснює «чому» (слайд 13)
-- За: SQL Style Guide: Comments; Constraints and keys
-- ======================================================================

-- ДО: schema/002_create_order_items.sql
CREATE TABLE order_items (
    order_id INTEGER,
    product_id INTEGER,
    quantity INTEGER,  -- кількість
    unit_price NUMERIC(10, 2)
);

-- ПІСЛЯ: schema/002_create_order_items.sql
/* Ціна копіюється з products у момент покупки,
   щоб зміна прайсу не змінювала старі замовлення. */
CREATE TABLE order_items (
    order_id   INTEGER        NOT NULL REFERENCES orders (order_id),
    product_id INTEGER        NOT NULL REFERENCES products (product_id),
    quantity   INTEGER        NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL,
    PRIMARY KEY (order_id, product_id),
    CONSTRAINT order_items_quantity_positive CHECK (quantity > 0)
);


-- ======================================================================
-- Автоматична перевірка: SQLFluff (слайд 14)
-- За: SQLFluff: Rules Reference
-- ======================================================================

/*
Правила SQLFluff, що покривають доповідь:
    CP01       - ключові слова в одному регістрі
    AL01       - явний AS для псевдонімів таблиць
    AM04       - невідома кількість стовпців (SELECT *)
    AM05       - тип JOIN вказано явно
    CV05       - порівняння з NULL через IS / IS NOT
    LT01-LT14  - пробіли, відступи, довжина рядка

Файл конфігурації .sqlfluff:

    [sqlfluff]
    dialect = postgres
    max_line_length = 80

    [sqlfluff:rules:capitalisation.keywords]
    capitalisation_policy = upper

Термінал:

    $ sqlfluff lint queries/
    L:   1 | P:   1 | CP01 | Keywords must be
                             consistently upper case.
    $ sqlfluff fix queries/

Хук pre-commit запускає sqlfluff lint перед кожним комітом, а той самий
крок у CI не пропускає запити, що порушують домовленості команди.
*/
