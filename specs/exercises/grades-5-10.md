# Практика 5–10 классов · выпуск grades-5-10-v1

[Issue #104](https://github.com/Tramsey00/MathStart-Python/issues/104) · [Сценарий v2.2](practice-pilot-v2.2.md) · [Порядок работы с банком](pilot-bank-n008.md)

Реестр для проверки поставки. Тексты, ключи, обе иллюстрации каждой задачи и авторские материалы входят в закрытые пакеты оператора. В Git передаётся только карта и код подготовки. В колонке ID страницы приведена локальная сверка host-dev. Публикация определяет ID в целевой базе заново по slug с проверкой класса, предмета, раздела и признака публикации.

| Класс | Тем | Только ответ | Ответ и решение | Из них совместимо с pilot-v1 |
|---|---:|---:|---:|---:|
| 5 | 7 | 11 | 10 | 0 |
| 6 | 7 | 11 | 10 | 21 |
| 7 | 15 | 17 | 12 | 4 |
| 8 | 15 | 17 | 12 | 0 |
| 9 | 15 | 17 | 12 | 0 |
| 10 | 7 | 11 | 10 | 0 |
| Всего | 66 | 84 | 66 | 25 |

## Подготовка и границы

Оператору нужны согласованный файл `specs/exercises/proposed-bank-grades-5-10.md` и шесть файлов в соседнем каталоге `figures/proposed-bank/`. Хранить отдельно от публичного репозитория и поставки UI. Из корня подготовленного checkout с активным окружением Python:

```powershell
python -m backend.assessment.prepare_grades
python -m backend.assessment.cli preview --package var/private/practice-5-10/full.json
python -m backend.assessment.cli preview --package var/private/practice-5-10/compatible.json
```

- Полный пакет имеет SHA-256 `e8018afb9f6127a211bb2d1c47d7692f44770d4bf2cc582df64bf92a6a9703b3`. Только для просмотра. Из 46 кодов 6 уже входят в pilot-v1. Ещё 40 требуют отдельного решения по Knowledge и Progress. Активация вместе со всеми десятью текущими навыками дала бы 50 активных навыков и изменила бы среднее в N015. Простого добавления строк в БД недостаточно из-за ограничений R03.
- Совместимый пакет имеет SHA-256 `16180328bdd026e4889caa5dcdcdc0eed70488c98b7845128490ab466503b9c8`. На 9 темах он даёт 14 заданий «Только ответ» и 11 «Ответ и решение». На 7-algebra-10 входит только b7d2. После отдельного подтверждения SHA оператор в контексте нужной БД использует `backend.assessment.cli publish --package var/private/practice-5-10/compatible.json --reviewed-sha256 <подтверждённый SHA>` через Python с ключом `-m`. Этот формат, как пилотный срез, выполняет импорт и публикацию в одной транзакции. При установке совместимого пакета перед будущим расширением потребуется повторная сверка архива.
- [29 версий к архивированию](grades-5-10-archive.json) перечислены точно. Заменяются только темы 6-math-9, 15, 16, 20 и 21. Состав старой выдачи должен совпасть целиком. Старые версии сохраняются для ссылок попыток. Для новых ID выбран номер 1. История и начисления не переносятся между ID.
- Режим определяет редактор. Сложность назначена по редакционной эвристике до отдельного предметного согласования. У коротких задач уровень 2, у задач с решением 3, у шести итоговых 4. При зачёте учитывается только PRIMARY. Дополнительные связи остаются в реестре и пакете.
- Для целых сохранена проверка пилота. Для остальных форм сервер проверяет ограниченную запись без вычисления произвольных выражений. Неподдерживаемый формат, нулевой знаменатель и несокращённая дробь при обязательном сокращении возвращают ошибку формата до фиксации попытки. Порядок пары существенен. Набор двух корней и объединение допускают перестановку частей. Ввод границ и значений через точку с запятой.
- Опубликованные версии читаются через список упражнений темы. Для гостя заголовок X-Practice-Available показывает наличие раздела без выдачи оцениваемых карточек. Схема условия входит в practice_card.figure. Схема решения хранится внутри закрытой validation_spec и доступна только вместе с answer_help.revealed по записи Exposure соответствующего владельца и версии. Формат иллюстрации — alt и SVG в base64 для img.
- Для 9-algebra-5, 9-algebra-9, 9-algebra-16, 9-algebra-17 и 10-algebra-6…12 используется #lesson-practice. Исходная самопроверка сохраняет #practice.

## Карта выпуска

О обозначает «Только ответ», Р — «Ответ и решение». В последней колонке «да» означает включение в совместимый пакет, «нет» — ожидание решения по навыку.

| Страница | ID страницы | Задание | Режим | Форма | Основной навык | Дополнительные | Совместимо |
|---|---:|---|---|---|---|---|---|
| /materials/5-math-1 | 14 | b5a1@1 | О | integer | expression_value | — | нет |
| /materials/5-math-1 | 14 | b5a2@1 | Р | integer | expression_value | — | нет |
| /materials/5-math-1 | 14 | b5a3@1 | О | integer | word_model | — | нет |
| /materials/5-math-4 | 17 | b5b1@1 | Р | integer | arithmetic_laws | — | нет |
| /materials/5-math-4 | 17 | b5b2@1 | О | integer | arithmetic_laws | — | нет |
| /materials/5-math-4 | 17 | b5b3@1 | Р | integer | arithmetic_laws | — | нет |
| /materials/5-math-6 | 19 | b5c1@1 | О | integer | word_model | — | нет |
| /materials/5-math-6 | 19 | b5c2@1 | Р | integer | word_model | — | нет |
| /materials/5-math-6 | 19 | b5c3@1 | О | integer | arithmetic_laws | — | нет |
| /materials/5-math-7 | 20 | b5d1@1 | Р | integer | expression_value | — | нет |
| /materials/5-math-7 | 20 | b5d2@1 | О | integer | expression_value | — | нет |
| /materials/5-math-7 | 20 | b5d3@1 | Р | integer | word_model | — | нет |
| /materials/5-math-12 | 25 | b5e1@1 | О | fraction | part_whole | — | нет |
| /materials/5-math-12 | 25 | b5e2@1 | Р | integer | word_model | — | нет |
| /materials/5-math-12 | 25 | b5e3@1 | О | fraction | part_whole | — | нет |
| /materials/5-math-13 | 26 | b5f1@1 | Р | reduced | fraction_equivalence | — | нет |
| /materials/5-math-13 | 26 | b5f2@1 | О | integer | fraction_equivalence | — | нет |
| /materials/5-math-13 | 26 | b5f3@1 | Р | integer | fraction_equivalence | — | нет |
| /materials/5-math-18 | 31 | b5g1@1 | О | integer | part_whole | — | нет |
| /materials/5-math-18 | 31 | b5g2@1 | Р | integer | part_whole | — | нет |
| /materials/5-math-18 | 31 | b5g3@1 | О | reduced | fraction_equivalence | — | нет |
| /materials/6-math-9 | 57 | b6a1@1 | О | integer | integer_number_line | — | да |
| /materials/6-math-9 | 57 | b6a2@1 | Р | integer | integer_number_line | — | да |
| /materials/6-math-9 | 57 | b6a3@1 | О | integer | negative_numbers | — | да |
| /materials/6-math-10 | 58 | b6b1@1 | Р | integer | negative_numbers | — | да |
| /materials/6-math-10 | 58 | b6b2@1 | О | integer | negative_numbers | — | да |
| /materials/6-math-10 | 58 | b6b3@1 | Р | integer | integer_number_line | — | да |
| /materials/6-math-12 | 60 | b6c1@1 | О | integer | integer_number_line | — | да |
| /materials/6-math-12 | 60 | b6c2@1 | Р | integer | sign_rules_add_sub | — | да |
| /materials/6-math-12 | 60 | b6c3@1 | О | integer | sign_rules_add_sub | — | да |
| /materials/6-math-15 | 63 | b6d1@1 | Р | integer | sign_rules_add_sub | — | да |
| /materials/6-math-15 | 63 | b6d2@1 | О | integer | sign_rules_add_sub | — | да |
| /materials/6-math-15 | 63 | b6d3@1 | Р | integer | sign_rules_add_sub | — | да |
| /materials/6-math-16 | 64 | b6e1@1 | О | integer | sign_rules_mul_div | — | да |
| /materials/6-math-16 | 64 | b6e2@1 | Р | integer | sign_rules_mul_div | — | да |
| /materials/6-math-16 | 64 | b6e3@1 | О | integer | sign_rules_mul_div | — | да |
| /materials/6-math-20 | 68 | b6f1@1 | Р | integer | expand_parentheses | — | да |
| /materials/6-math-20 | 68 | b6f2@1 | О | integer | expand_parentheses | — | да |
| /materials/6-math-20 | 68 | b6f3@1 | Р | integer | expand_parentheses | — | да |
| /materials/6-math-21 | 69 | b6g1@1 | О | integer | sign_rules_mul_div | — | да |
| /materials/6-math-21 | 69 | b6g2@1 | Р | integer | expand_parentheses | — | да |
| /materials/6-math-21 | 69 | b6g3@1 | О | integer | sign_rules_add_sub | — | да |
| /materials/7-algebra-4 | 80 | b7a1@1 | О | integer | equation_balance | — | да |
| /materials/7-algebra-4 | 80 | b7a2@1 | Р | integer | equation_balance | — | да |
| /materials/7-algebra-4 | 80 | b7a3@1 | О | integer | equation_balance | — | да |
| /materials/7-algebra-7 | 83 | b7b1@1 | Р | integer | line_point | — | нет |
| /materials/7-algebra-7 | 83 | b7b2@1 | О | integer | line_point | — | нет |
| /materials/7-algebra-7 | 83 | b7b3@1 | Р | integer | line_point | — | нет |
| /materials/7-algebra-8 | 84 | b7c1@1 | О | integer | line_point | — | нет |
| /materials/7-algebra-8 | 84 | b7c2@1 | Р | integer | line_coefficients | — | нет |
| /materials/7-algebra-8 | 84 | b7c3@1 | О | integer | line_coefficients | — | нет |
| /materials/7-algebra-10 | 86 | b7d1@1 | Р | integer | line_coefficients | — | нет |
| /materials/7-algebra-10 | 86 | b7d2@1 | О | integer | equation_balance | — | да |
| /materials/7-algebra-10 | 86 | b7d3@1 | Р | integer | line_coefficients | — | нет |
| /materials/7-algebra-12 | 88 | b7e1@1 | О | integer | system_substitution | — | нет |
| /materials/7-algebra-12 | 88 | b7e2@1 | Р | pair | system_substitution | — | нет |
| /materials/7-algebra-12 | 88 | b7e3@1 | О | integer | system_substitution | — | нет |
| /materials/7-algebra-13 | 89 | b7f1@1 | Р | pair | system_elimination | — | нет |
| /materials/7-algebra-13 | 89 | b7f2@1 | О | integer | system_elimination | — | нет |
| /materials/7-algebra-13 | 89 | b7f3@1 | Р | integer | system_elimination | — | нет |
| /materials/7-algebra-14 | 90 | b7g1@1 | О | integer | system_substitution | — | нет |
| /materials/7-algebra-14 | 90 | b7g2@1 | Р | integer | system_elimination | — | нет |
| /materials/7-algebra-14 | 90 | b7g3@1 | О | integer | system_substitution | — | нет |
| /materials/8-algebra-10 | 161 | b8a1@1 | О | integer | principal_root | — | нет |
| /materials/8-algebra-10 | 161 | b8a2@1 | Р | integer | principal_root | — | нет |
| /materials/8-algebra-10 | 161 | b8a3@1 | О | integer | principal_root | — | нет |
| /materials/8-algebra-15 | 166 | b8b1@1 | Р | integer | principal_root | — | нет |
| /materials/8-algebra-15 | 166 | b8b2@1 | О | integer | radical_simplify | — | нет |
| /materials/8-algebra-15 | 166 | b8b3@1 | Р | integer | radical_simplify | — | нет |
| /materials/8-algebra-16 | 167 | b8c1@1 | О | radical | radical_simplify | — | нет |
| /materials/8-algebra-16 | 167 | b8c2@1 | Р | integer | radical_simplify | — | нет |
| /materials/8-algebra-16 | 167 | b8c3@1 | О | integer | radical_simplify | — | нет |
| /materials/8-algebra-18 | 169 | b8d1@1 | Р | roots | quadratic_solve | — | нет |
| /materials/8-algebra-18 | 169 | b8d2@1 | О | integer | quadratic_solve | — | нет |
| /materials/8-algebra-18 | 169 | b8d3@1 | Р | roots | quadratic_solve | — | нет |
| /materials/8-algebra-19 | 170 | b8e1@1 | О | integer | admissible_roots | — | нет |
| /materials/8-algebra-19 | 170 | b8e2@1 | Р | integer | quadratic_solve | — | нет |
| /materials/8-algebra-19 | 170 | b8e3@1 | О | integer | admissible_roots | — | нет |
| /materials/8-algebra-22 | 173 | b8f1@1 | Р | integer | vieta_relations | — | нет |
| /materials/8-algebra-22 | 173 | b8f2@1 | О | integer | vieta_relations | — | нет |
| /materials/8-algebra-22 | 173 | b8f3@1 | Р | integer | vieta_relations | — | нет |
| /materials/8-algebra-23 | 174 | b8g1@1 | О | integer | admissible_roots | — | нет |
| /materials/8-algebra-23 | 174 | b8g2@1 | Р | integer | admissible_roots | — | нет |
| /materials/8-algebra-23 | 174 | b8g3@1 | О | integer | vieta_relations | — | нет |
| /materials/9-algebra-1 | 218 | b9a1@1 | О | integer | interval_sign | — | нет |
| /materials/9-algebra-1 | 218 | b9a2@1 | Р | interval | interval_sign | — | нет |
| /materials/9-algebra-1 | 218 | b9a3@1 | О | integer | solution_boundary | — | нет |
| /materials/9-algebra-3 | 220 | b9b1@1 | Р | interval | solution_boundary | — | нет |
| /materials/9-algebra-3 | 220 | b9b2@1 | О | integer | interval_sign | — | нет |
| /materials/9-algebra-3 | 220 | b9b3@1 | Р | integer | solution_boundary | — | нет |
| /materials/9-algebra-5 | 222 | b9c1@1 | О | integer | set_intersection | — | нет |
| /materials/9-algebra-5 | 222 | b9c2@1 | Р | union | set_intersection | — | нет |
| /materials/9-algebra-5 | 222 | b9c3@1 | О | integer | interval_sign | — | нет |
| /materials/9-algebra-9 | 226 | b9d1@1 | Р | interval | set_intersection | — | нет |
| /materials/9-algebra-9 | 226 | b9d2@1 | О | integer | function_values | — | нет |
| /materials/9-algebra-9 | 226 | b9d3@1 | Р | integer | solution_boundary | — | нет |
| /materials/9-algebra-11 | 228 | b9e1@1 | О | integer | function_values | — | нет |
| /materials/9-algebra-11 | 228 | b9e2@1 | Р | integer | function_values | — | нет |
| /materials/9-algebra-11 | 228 | b9e3@1 | О | integer | function_values | — | нет |
| /materials/9-algebra-16 | 233 | b9f1@1 | Р | integer | sequence_terms | — | нет |
| /materials/9-algebra-16 | 233 | b9f2@1 | О | integer | sequence_terms | — | нет |
| /materials/9-algebra-16 | 233 | b9f3@1 | Р | integer | function_values | — | нет |
| /materials/9-algebra-17 | 234 | b9g1@1 | О | integer | sequence_terms | — | нет |
| /materials/9-algebra-17 | 234 | b9g2@1 | Р | integer | sequence_terms | — | нет |
| /materials/9-algebra-17 | 234 | b9g3@1 | О | integer | sequence_terms | — | нет |
| /materials/10-algebra-6 | 6 | b10a1@1 | О | integer | nth_root | — | нет |
| /materials/10-algebra-6 | 6 | b10a2@1 | Р | integer | nth_root | — | нет |
| /materials/10-algebra-6 | 6 | b10a3@1 | О | integer | power_domain | — | нет |
| /materials/10-algebra-7 | 7 | b10b1@1 | Р | integer | nth_root | — | нет |
| /materials/10-algebra-7 | 7 | b10b2@1 | О | integer | function_values | — | нет |
| /materials/10-algebra-7 | 7 | b10b3@1 | Р | integer | power_domain | — | нет |
| /materials/10-algebra-8 | 8 | b10c1@1 | О | integer | radical_simplify | — | нет |
| /materials/10-algebra-8 | 8 | b10c2@1 | Р | integer | radical_simplify | — | нет |
| /materials/10-algebra-8 | 8 | b10c3@1 | О | integer | nth_root | — | нет |
| /materials/10-algebra-9 | 9 | b10d1@1 | Р | integer | radical_simplify | — | нет |
| /materials/10-algebra-9 | 9 | b10d2@1 | О | integer | radical_simplify | — | нет |
| /materials/10-algebra-9 | 9 | b10d3@1 | Р | integer | radical_simplify | — | нет |
| /materials/10-algebra-10 | 10 | b10e1@1 | О | integer | rational_exponent | — | нет |
| /materials/10-algebra-10 | 10 | b10e2@1 | Р | integer | rational_exponent | — | нет |
| /materials/10-algebra-10 | 10 | b10e3@1 | О | integer | rational_exponent | — | нет |
| /materials/10-algebra-11 | 11 | b10f1@1 | Р | interval | power_domain | — | нет |
| /materials/10-algebra-11 | 11 | b10f2@1 | О | integer | function_values | — | нет |
| /materials/10-algebra-11 | 11 | b10f3@1 | Р | integer | rational_exponent | — | нет |
| /materials/10-algebra-12 | 12 | b10g1@1 | О | integer | function_values | — | нет |
| /materials/10-algebra-12 | 12 | b10g2@1 | Р | integer | function_values | — | нет |
| /materials/10-algebra-12 | 12 | b10g3@1 | О | integer | power_domain | — | нет |
| /materials/7-geometry-2 | 114 | b7geo1@1 | О | integer | angle_bisector | — | нет |
| /materials/7-geometry-6 | 118 | b7geo2@1 | О | integer | isosceles_base | — | нет |
| /materials/7-geometry-10 | 122 | b7geo3@1 | О | integer | triangle_angles | — | нет |
| /materials/7-geometry-12 | 124 | b7geo4@1 | Р | integer | triangle_angles | angle_bisector, isosceles_base | нет |
| /materials/7-statistics-9 | 133 | b7stat1@1 | О | integer | mean_total | — | нет |
| /materials/7-statistics-24 | 148 | b7stat2@1 | О | integer | observed_frequency | — | нет |
| /materials/7-statistics-25 | 149 | b7stat3@1 | О | integer | fair_outcomes | — | нет |
| /materials/7-statistics-27 | 151 | b7stat4@1 | Р | integer | observed_frequency | mean_total, fair_outcomes | нет |
| /materials/8-geometry-5 | 195 | b8geo1@1 | О | integer | triangle_base_height | — | нет |
| /materials/8-geometry-6 | 196 | b8geo2@1 | О | integer | pythagorean_length | — | нет |
| /materials/8-geometry-10 | 200 | b8geo3@1 | О | integer | tangent_segments | — | нет |
| /materials/8-geometry-12 | 202 | b8geo4@1 | Р | integer | tangent_segments | triangle_base_height, pythagorean_length | нет |
| /materials/8-statistics-10 | 212 | b8stat1@1 | О | integer | event_complement | — | нет |
| /materials/8-statistics-12 | 214 | b8stat2@1 | О | integer | disjoint_sum | — | нет |
| /materials/8-statistics-13 | 215 | b8stat3@1 | О | integer | conditional_draw | — | нет |
| /materials/8-statistics-15 | 217 | b8stat4@1 | Р | integer | conditional_draw | event_complement, disjoint_sum | нет |
| /materials/9-geometry-3 | 242 | b9geo1@1 | О | integer | coordinate_segment | — | нет |
| /materials/9-geometry-4 | 243 | b9geo2@1 | О | integer | circle_line_system | — | нет |
| /materials/9-geometry-7 | 246 | b9geo3@1 | О | integer | common_height_ratio | — | нет |
| /materials/9-geometry-12 | 251 | b9geo4@1 | Р | integer | circle_line_system | coordinate_segment, common_height_ratio | нет |
| /materials/9-statistics-3 | 254 | b9stat1@1 | О | integer | unordered_selection | — | нет |
| /materials/9-statistics-7 | 258 | b9stat2@1 | О | integer | bernoulli_count | — | нет |
| /materials/9-statistics-10 | 261 | b9stat3@1 | О | integer | discrete_expectation | — | нет |
| /materials/9-statistics-12 | 263 | b9stat4@1 | Р | integer | discrete_expectation | unordered_selection, bernoulli_count | нет |
