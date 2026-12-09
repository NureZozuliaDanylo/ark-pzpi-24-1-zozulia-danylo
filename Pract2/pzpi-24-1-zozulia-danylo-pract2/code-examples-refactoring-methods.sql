/*
 * Практичне заняття №2
 * Дисципліна: «Аналіз та рефакторинг коду програмного забезпечення»
 * Тема: «Методи рефакторингу коду програмного забезпечення»
 * Виконав: Зозуля Данило, ПЗПІ-24-1
 *
 * Приклади коду з презентації: три методи рефакторингу з книги
 * Р. Мартіна «Чистий код», застосовані до SQL. Діалект: PostgreSQL.
 * Предметна область: база даних інтернет-магазину
 * (customers, orders, refunds).
 *
 * Для кожного методу наведено два фрагменти:
 *   ДО    - код до рефакторингу;
 *   ПІСЛЯ - код після рефакторингу (результат запиту не змінюється).
 *
 * Методи:
 *   1. Виділення функції (Extract Function)        - гл. 3, G5, G30
 *   2. Інкапсуляція умов (Encapsulate Conditionals) - G19, G28
 *   3. Іменовані константи (Named Constants)       - G25
 */


-- ======================================================================
-- Метод 1. Виділення функції: спільна логіка -> VIEW (слайди 4-5)
-- За: Р. Мартін «Чистий код», гл. 3 «Функції»; G5 «Дублювання», G30
--
-- Ознаки: той самий JOIN і WHERE скопійовано в кілька звітів; зміну
-- бізнес-правила доводиться вносити в кількох файлах.
-- Кроки: знайти повторюваний фрагмент -> винести у VIEW зі змістовною
-- назвою -> замінити копії на звернення до VIEW -> порівняти результати.
-- ======================================================================

-- ДО: правило «оплачений дохід» скопійовано у два звіти

-- reports/monthly_revenue.sql
SELECT
    DATE_TRUNC('month', o.order_date) AS month,
    SUM(o.order_total - COALESCE(r.refund_total, 0))
        AS revenue
FROM orders AS o
LEFT JOIN refunds AS r
    ON r.order_id = o.order_id
WHERE o.status = 'paid'
GROUP BY DATE_TRUNC('month', o.order_date);

-- reports/top_customers.sql
SELECT
    o.customer_id,
    SUM(o.order_total - COALESCE(r.refund_total, 0))
        AS revenue
FROM orders AS o
LEFT JOIN refunds AS r
    ON r.order_id = o.order_id
WHERE o.status = 'paid'
GROUP BY o.customer_id;

-- ПІСЛЯ: правило описане один раз у представленні

-- views/paid_order_revenue.sql
CREATE VIEW paid_order_revenue AS
SELECT
    o.order_id,
    o.customer_id,
    o.order_date,
    o.order_total - COALESCE(r.refund_total, 0)
        AS net_revenue
FROM orders AS o
LEFT JOIN refunds AS r
    ON r.order_id = o.order_id
WHERE o.status = 'paid';

-- reports/monthly_revenue.sql
SELECT
    DATE_TRUNC('month', order_date) AS month,
    SUM(net_revenue) AS revenue
FROM paid_order_revenue
GROUP BY DATE_TRUNC('month', order_date);

-- reports/top_customers.sql
SELECT
    customer_id,
    SUM(net_revenue) AS revenue
FROM paid_order_revenue
GROUP BY customer_id;


-- ======================================================================
-- Метод 2. Інкапсуляція умов: умова читається як речення (слайди 6-7)
-- За: Р. Мартін «Чистий код», G28 «Інкапсулюйте умови»,
--     G19 «Пояснювальні змінні»
--
-- Ознаки: WHERE на десяток рядків із вкладеними підзапитами; той самий
-- підзапит до orders повторюється двічі.
-- Кроки: порахувати проміжні значення один раз у CTE -> кожну частину
-- умови винести в стовпець-прапорець -> у фінальному WHERE лишити лише
-- назви прапорців -> перевірити, що набір клієнтів не змінився.
-- ======================================================================

-- ДО: reports/loyal_customers.sql
SELECT
    c.customer_id,
    c.email
FROM customers AS c
WHERE c.registered_at < CURRENT_DATE - 365
    AND (
        SELECT COUNT(*)
        FROM orders AS o
        WHERE o.customer_id = c.customer_id
            AND o.status = 3
    ) >= 5
    AND (
        SELECT SUM(o.order_total)
        FROM orders AS o
        WHERE o.customer_id = c.customer_id
            AND o.status = 3
    ) > 20000;

-- ПІСЛЯ: reports/loyal_customers.sql
WITH customer_stats AS (
    SELECT
        customer_id,
        COUNT(*) AS delivered_orders,
        SUM(order_total) AS delivered_total
    FROM orders
    WHERE status = 3
    GROUP BY customer_id
),
loyalty_check AS (
    SELECT
        c.customer_id,
        c.email,
        c.registered_at < CURRENT_DATE - 365 AS is_long_term,
        s.delivered_orders >= 5 AS is_frequent_buyer,
        s.delivered_total > 20000 AS is_big_spender
    FROM customers AS c
    INNER JOIN customer_stats AS s
        ON s.customer_id = c.customer_id
)
SELECT
    customer_id,
    email
FROM loyalty_check
WHERE is_long_term
    AND is_frequent_buyer
    AND is_big_spender;


-- ======================================================================
-- Метод 3. Магічні числа -> ENUM і таблиця правил (слайди 8-9)
-- За: Р. Мартін «Чистий код», G25 «Замінюйте магічні числа
--     іменованими константами»
--
-- Ознаки: status = 3 - треба шукати, який це статус; пороги 365, 5,
-- 20000 «зашиті» в запит; щоб змінити правило лояльності, треба правити
-- SQL-код.
-- Кроки: числові коди статусів замінити на ENUM -> бізнес-пороги
-- перенести в таблицю правил -> підключити таблицю правил до запиту
-- й прибрати числа -> переконатися, що результат не змінився.
-- ======================================================================

/*
ДО: reports/loyal_customers.sql після методу 2 (див. вище), магічні значення:

    WHERE status = 3  -- 3 - це який статус?
    c.registered_at < CURRENT_DATE - 365 AS is_long_term,  -- чому 365?
    s.delivered_orders >= 5 AS is_frequent_buyer,
    s.delivered_total > 20000 AS is_big_spender
*/

-- ПІСЛЯ: статуси мають імена, пороги зберігаються в таблиці правил

CREATE TYPE order_status AS ENUM
    ('new', 'paid', 'shipped', 'delivered', 'cancelled');

CREATE TABLE loyalty_rules (
    min_membership_days  INTEGER        NOT NULL,  -- 365
    min_delivered_orders INTEGER        NOT NULL,  -- 5
    min_delivered_total  NUMERIC(10, 2) NOT NULL   -- 20000
);

-- reports/loyal_customers.sql
WITH customer_stats AS (
    SELECT
        customer_id,
        COUNT(*) AS delivered_orders,
        SUM(order_total) AS delivered_total
    FROM orders
    WHERE status = 'delivered'
    GROUP BY customer_id
),
loyalty_check AS (
    SELECT
        c.customer_id,
        c.email,
        c.registered_at < CURRENT_DATE - r.min_membership_days
            AS is_long_term,
        s.delivered_orders >= r.min_delivered_orders AS is_frequent_buyer,
        s.delivered_total > r.min_delivered_total AS is_big_spender
    FROM customers AS c
    INNER JOIN customer_stats AS s
        ON s.customer_id = c.customer_id
    CROSS JOIN loyalty_rules AS r
)
SELECT
    customer_id,
    email
FROM loyalty_check
WHERE is_long_term
    AND is_frequent_buyer
    AND is_big_spender;

-- Правило лояльності тепер змінюється одним UPDATE у таблиці
-- loyalty_rules, без правки запитів, а замість числа 3 у коді стоїть
-- зрозуміле слово 'delivered'.


-- ======================================================================
-- Перевірка: поведінка не змінилась (слайд 10)
-- За: Р. Мартін «Чистий код», гл. 9 «Модульні тести»
--
-- Що перевіряємо: EXCEPT в обидва боки (жодного зайвого чи втраченого
-- рядка); однакову кількість рядків до і після; EXPLAIN ANALYZE (запит
-- не став помітно повільнішим). Перевірка - після кожного методу,
-- а не одна в кінці. Нижче - перевірка методу 2.
-- ======================================================================

-- checks/compare_loyal.sql

-- 1. зберегти результат старої версії
CREATE TEMP TABLE loyal_before AS
SELECT
    c.customer_id,
    c.email
FROM customers AS c
WHERE c.registered_at < CURRENT_DATE - 365
    AND (
        SELECT COUNT(*)
        FROM orders AS o
        WHERE o.customer_id = c.customer_id
            AND o.status = 3
    ) >= 5
    AND (
        SELECT SUM(o.order_total)
        FROM orders AS o
        WHERE o.customer_id = c.customer_id
            AND o.status = 3
    ) > 20000;

-- 2. зберегти результат нової версії
CREATE TEMP TABLE loyal_after AS
WITH customer_stats AS (
    SELECT
        customer_id,
        COUNT(*) AS delivered_orders,
        SUM(order_total) AS delivered_total
    FROM orders
    WHERE status = 3
    GROUP BY customer_id
),
loyalty_check AS (
    SELECT
        c.customer_id,
        c.email,
        c.registered_at < CURRENT_DATE - 365 AS is_long_term,
        s.delivered_orders >= 5 AS is_frequent_buyer,
        s.delivered_total > 20000 AS is_big_spender
    FROM customers AS c
    INNER JOIN customer_stats AS s
        ON s.customer_id = c.customer_id
)
SELECT
    customer_id,
    email
FROM loyalty_check
WHERE is_long_term
    AND is_frequent_buyer
    AND is_big_spender;

-- 3. різниця в обидва боки
(SELECT customer_id, email FROM loyal_before
 EXCEPT
 SELECT customer_id, email FROM loyal_after)
UNION ALL
(SELECT customer_id, email FROM loyal_after
 EXCEPT
 SELECT customer_id, email FROM loyal_before);
-- 0 рядків -> результат однаковий

-- Рефакторинг без перевірки - це просто переписування коду. Мартін
-- наголошує: без тестів неможливо бути певним, що зміни нічого
-- не зламали.
