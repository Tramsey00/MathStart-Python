"""Training-only edition. Parameters and answer keys never come from the browser."""
from fractions import Fraction
from math import comb
from types import SimpleNamespace
from uuid import uuid5, NAMESPACE_URL

from backend.knowledge.vocabulary import LABELS
from backend.math_validation.bank_answers import normalize
from .bank import candidate
from .package import validate_row
from .reads import public_dto

EDITION = 'training-v1'


def fraction(a, b):
    value = Fraction(a, b)
    return f'{value.numerator}/{value.denominator}'


def problem(skill, grade, n):
    """Three distinct parameters per round, 3 <= n <= 26."""
    m = n+2
    if skill == 'admissible_roots':
        return (f'Реши уравнение (x² − {n*n})/(x − {n}) = 0.', -n,
                f'Числитель обращается в ноль при x = ±{n}. Знаменатель исключает {n}, остаётся −{n}.')
    if skill == 'angle_bisector':
        return (f'Луч делит угол {4*n}° пополам. Найди величину одной части в градусах.', 2*n,
                f'Биссектриса образует два равных угла. {4*n} : 2 = {2*n}.')
    if skill == 'arithmetic_laws':
        return (f'Сложи удобным способом {n+37} + {3*n} + {63-n}.', 100+3*n,
                f'Первое и последнее слагаемые дают 100. Прибавим {3*n}, получим {100+3*n}.')
    if skill == 'bernoulli_count':
        k = 3+n%2
        return (f'В {k} независимых испытаниях вероятность успеха в каждом равна 1/{n}. Какова вероятность ровно одного успеха? Ответ дай дробью.',
                fraction(k*(n-1)**(k-1), n**k),
                f'Есть {k} позиций для успеха. Умножим {k} на 1/{n} и на ({n-1}/{n}) в степени {k-1}. Получим {fraction(k*(n-1)**(k-1), n**k)}.', 'fraction')
    if skill == 'circle_line_system':
        return (f'Окружность x² + y² = {25*n*n} пересечена прямой y = {3*n}. Найди положительную абсциссу пересечения.', 4*n,
                f'После подстановки x² = {25*n*n} − {9*n*n} = {16*n*n}. Положительный корень равен {4*n}.')
    if skill == 'combine_like_terms':
        return (f'Приведи подобные слагаемые в выражении {m}a + {n+4}a − 3a. Запиши коэффициент при a.', 2*n+3,
                f'Сложим коэффициенты с учётом знаков. {m} + {n+4} − 3 = {2*n+3}.')
    if skill == 'common_height_ratio':
        return (f'Основания двух треугольников равны {n} и {m} см, высоты к ним одинаковы. Площадь первого равна {4*n} см². Найди площадь второго в см².',4*m,
                f'Площади относятся как основания. {4*n} : {n} · {m} = {4*m}.')
    if skill == 'conditional_draw':
        return (f'В коробке {n} синих и 2 белых шара. Дважды выбирают наугад по шару без возвращения. Найди вероятность двух белых шаров дробью.',
                fraction(2,m*(m-1)),f'Сначала вероятность 2/{m}, затем 1/{m-1}. Перемножим дроби.', 'fraction')
    if skill == 'coordinate_segment':
        return (f'Найди длину отрезка с концами (−2; 1) и ({3*n-2}; {4*n+1}).',5*n,
                f'Разности координат равны {3*n} и {4*n}. Длина равна √({9*n*n} + {16*n*n}) = {5*n}.')
    if skill == 'discrete_expectation':
        return (f'Случайная величина равна {n} с вероятностью 0,25 и {n+8} с вероятностью 0,75. Найди её математическое ожидание.',n+6,
                f'Сложим значения с их весами. ({n} + 3 · {n+8}) : 4 = {n+6}.')
    if skill == 'disjoint_sum':
        return (f'Из {n+8} равновероятных билетов 3 дают книгу, 5 других дают блокнот. Найди дробью вероятность любого из этих призов.',
                fraction(8,n+8), f'События несовместны. Благоприятны 3 + 5 = 8 билетов из {n+8}.','fraction')
    if skill == 'distributive_property':
        return (f'Вычисли, вынеся общий множитель, {n} · 67 − {n} · 47.',20*n,
                f'{n} · (67 − 47) = {n} · 20 = {20*n}.')
    if skill == 'equation_balance':
        return (f'Найди корень {m}x − {n} = {n}x + {n+6}.',n+3,
                f'Вычтем {n}x из обеих частей и прибавим {n}. Тогда 2x = {2*n+6}, x = {n+3}.')
    if skill == 'event_complement':
        return (f'В партии из {n+10} деталей {n} имеют дефект. Какова вероятность наугад выбрать исправную деталь? Ответ дай дробью.',
                fraction(10,n+10), f'Вычтем из единицы вероятность дефекта. 1 − {n}/{n+10} = 10/{n+10}.','fraction')
    if skill == 'expand_parentheses':
        return (f'Раскрой скобки в выражении −{n}(x − 4) + 7. Запиши свободный член.',4*n+7,
                f'После умножения получим −{n}x + {4*n} + 7. Свободный член равен {4*n+7}.')
    if skill == 'expression_value':
        return (f'Найди значение 6a + 4b при a = {n}, b = {m}.',6*n+4*m,
                f'Подставим значения. 6 · {n} + 4 · {m} = {6*n} + {4*m} = {6*n+4*m}.')
    if skill == 'fair_outcomes':
        return (f'Наугад выбирают одно из целых чисел от 1 до {3*n+1} включительно. Найди дробью вероятность получить кратное трём.',
                fraction(n,3*n+1),f'Подходят числа от 3 до {3*n} с шагом 3. Это {n} исходов из {3*n+1}.','fraction')
    if skill == 'fraction_equivalence':
        return (f'Запиши дробь 3/7 со знаменателем {7*n}. Чему равен числитель?',3*n,
                f'Знаменатель увеличили в {n} раз. Числитель станет 3 · {n} = {3*n}.')
    if skill == 'function_values' and grade == 10:
        return (f'При каком x функция y = √(2x + {n}) принимает значение {n}?', n*(n-1)//2,
                f'Возведём обе части в квадрат. 2x = {n*n} − {n}, поэтому x = {n*(n-1)//2}. Подкоренное выражение положительно.')
    if skill == 'function_values':
        return (f'Вычисли f(−{n}), если f(x) = x² + 3x − 2.', n*n-3*n-2,
                f'Подставим отрицательное число в скобках. (−{n})² − {3*n} − 2 = {n*n-3*n-2}.')
    if skill == 'integer_number_line':
        return (f'От точки −{m} на координатной прямой прошли {3*n} единиц вправо. Где остановились?',2*n-2,
                f'При движении вправо координата растёт. −{m} + {3*n} = {2*n-2}.')
    if skill == 'interval_sign':
        return (f'Реши неравенство (x − {n})(x + {m}) < 0. Запиши промежуток.',f'(-{m};{n})',
                f'Нули равны −{m} и {n}. Только между ними множители разных знаков. Границы исключаем.', 'interval')
    if skill == 'isosceles_base':
        return (f'Вершинный угол между равными сторонами треугольника равен {2*n+20}°. Найди угол при основании в градусах.',80-n,
                f'Два угла при основании равны. (180 − {2*n+20}) : 2 = {80-n}.')
    if skill == 'line_coefficients':
        return (f'Прямая y = kx + b проходит через (0; 3) и (2; {2*n+3}). Найди k.',n,
                f'Из первой точки b = 3. Тогда 2k = {2*n+3} − 3, k = {n}.')
    if skill == 'line_point':
        return (f'Точка с абсциссой −{n} лежит на прямой y = 4x + 5. Найди её ординату.',5-4*n,
                f'y = 4 · (−{n}) + 5 = {5-4*n}.')
    if skill == 'linear_one_step':
        return (f'Реши уравнение −7x = {7*n}.',-n,f'Разделим обе части на −7. Получим x = −{n}.')
    if skill == 'linear_parentheses':
        return (f'Реши уравнение 3(x − {n}) + 4 = {3*n+4}.',2*n,
                f'Вычтем 4 и разделим на 3. Из x − {n} = {n} получаем x = {2*n}.')
    if skill == 'mean_total':
        return (f'Среднее пяти чисел равно {m}. Сумма первых четырёх равна {4*n}. Найди пятое число.',n+10,
                f'Сумма пяти чисел равна 5 · {m} = {5*m}. Вычтем {4*n} и получим {n+10}.')
    if skill == 'negative_numbers':
        return (f'Температура была −{n} °C, затем понизилась на {m} °C. Запиши новую температуру числом.',-n-m,
                f'При похолодании вычитаем {m}. Получаем −{n} − {m} = −{n+m}.')
    if skill == 'nth_root':
        return (f'Найди кубический корень из числа −{n**3}.',-n,
                f'Куб отрицательного числа отрицателен. (−{n})³ = −{n**3}.')
    if skill == 'observed_frequency':
        return (f'За {n+20} бросков мяча в кольцо зафиксировали {n} попаданий. Запиши относительную частоту попаданий дробью.',
                fraction(n,n+20),f'Разделим число попаданий на число бросков. Получим {n}/{n+20}.','fraction')
    if skill == 'part_whole':
        return (f'Три пятых пути составляют {3*n} км. Найди длину пути в километрах.',5*n,
                f'Одна пятая равна {3*n} : 3 = {n} км. Весь путь равен {n} · 5 = {5*n} км.')
    if skill == 'power_domain':
        return (f'Найди область определения функции y = 1/√(x − {n}). Запиши промежуток.',f'({n};+∞)',
                f'Корень в знаменателе должен быть положительным. Поэтому x − {n} > 0, то есть x > {n}.','interval')
    if skill == 'principal_root':
        return (f'Вычисли √((−{m})²) − 2.',n,
                f'Арифметический корень из квадрата равен модулю. Получаем {m} − 2 = {n}.')
    if skill == 'pythagorean_length':
        return (f'Катеты прямоугольного треугольника равны {3*n} и {4*n} см. Найди гипотенузу в сантиметрах.',5*n,
                f'По теореме Пифагора квадрат гипотенузы равен {9*n*n} + {16*n*n} = {25*n*n}. Корень равен {5*n}.')
    if skill == 'quadratic_solve':
        return (f'Найди оба корня уравнения x² − {n+m}x + {n*m} = 0.',f'{n};{m}',
                f'Левая часть равна (x − {n})(x − {m}). Каждый множитель даёт один корень.', 'roots')
    if skill == 'radical_simplify' and grade == 10:
        return (f'Упрости √{2*n*n} + √{2*m*m}.',f'{n+m}√2',
                f'Вынесем квадраты за знак корня. {n}√2 + {m}√2 = {n+m}√2.', 'radical')
    if skill == 'radical_simplify':
        return (f'Вынеси множитель из-под корня √{3*n*n}.',f'{n}√3',
                f'Разложим подкоренное число. {3*n*n} = {n}² · 3, получаем {n}√3.', 'radical')
    if skill == 'rational_exponent':
        return (f'Вычисли ({n**3})^(2/3).',n*n,
                f'Извлечём кубический корень из {n**3}, затем возведём {n} в квадрат. Получим {n*n}.')
    if skill == 'sequence_terms':
        return (f'В арифметической прогрессии первый член равен {n}, разность равна −3. Найди {m}-й член.',n-3*(m-1),
                f'К первому члену прибавляем разность {m-1} раз. {n} − 3 · {m-1} = {n-3*(m-1)}.')
    if skill == 'set_intersection':
        return (f'Найди пересечение промежутков [−{m}; {n}] и (−{n}; {m}).',f'(-{n};{n}]',
                f'Общая часть начинается строго правее −{n} и заканчивается в точке {n} включительно.', 'interval')
    if skill == 'sign_rules_add_sub':
        return (f'Вычисли −{3*n} − (−{m}) + 4.',6-2*n,
                f'Заменим вычитание отрицательного числа сложением. −{3*n} + {m} + 4 = {6-2*n}.')
    if skill == 'sign_rules_mul_div':
        return (f'Вычисли (−{6*n}) : (−3) · (−2).',-4*n,
                f'Первое частное положительно и равно {2*n}. Умножим на −2, получим −{4*n}.')
    if skill == 'solution_boundary':
        return (f'Найди наименьшее целое решение неравенства 3x − 4 > {3*n-4}.',n+1,
                f'Прибавим 4 и разделим на 3. Получим x > {n}. Первое подходящее целое равно {n+1}.')
    if skill == 'system_elimination':
        return (f'Реши систему x + y = {n+m}, x − y = 2. Запиши пару (x; y).',f'{m};{n}',
                f'Сложим уравнения. 2x = {2*m}, поэтому x = {m}. Вычтем 2 и получим y = {n}.','pair')
    if skill == 'system_substitution':
        return (f'Реши систему y = 2x + 1, x + y = {3*n+1}. Запиши пару (x; y).',f'{n};{2*n+1}',
                f'Подставим выражение для y. 3x + 1 = {3*n+1}, откуда x = {n}, y = {2*n+1}.','pair')
    if skill == 'tangent_segments':
        return (f'Из точки A проведены касательные AB и AC к окружности. AB = {n} см, BC = {n+1} см. Найди периметр треугольника ABC в сантиметрах.',3*n+1,
                f'Касательные из одной точки равны, значит AC = {n}. Периметр равен {n} + {n} + {n+1} = {3*n+1}.')
    if skill == 'triangle_angles':
        return (f'Два угла треугольника равны {n+20}° и {n+40}°. Найди третий угол в градусах.',120-2*n,
                f'Из суммы углов вычтем известные. 180 − {n+20} − {n+40} = {120-2*n}.')
    if skill == 'triangle_base_height':
        return (f'Основание треугольника равно {2*n} см, высота к нему равна {m} см. Найди площадь в см².',n*m,
                f'Разделим произведение основания и высоты пополам. {2*n} · {m} : 2 = {n*m}.')
    if skill == 'unordered_selection':
        return (f'Из {n+3} участников выбирают двух дежурных без распределения ролей. Сколько есть вариантов?',comb(n+3,2),
                f'Упорядоченных пар {n+3} · {n+2}. Каждая пара встречается дважды, значит вариантов {comb(n+3,2)}.')
    if skill == 'vieta_relations':
        return (f'Один из корней x² − {n+m}x + {n*m} = 0 равен {n}. Найди второй по теореме Виета.',m,
                f'Сумма корней равна {n+m}. Второй корень равен {n+m} − {n} = {m}.')
    if skill == 'word_model':
        return (f'В библиотеку привезли {n} пачек по 12 книг. В читальный зал отдали {m} книг. Сколько книг осталось?',12*n-m,
                f'Всего привезли {12*n} книг. После передачи осталось {12*n} − {m} = {12*n-m}.')
    raise ValueError('Unknown training skill')


def variant(skill, grade, slot, round_number, topic):
    n = 3 + (round_number * 3 + slot * 7) % 24
    statement, answer, step, *form = problem(skill, grade, n)
    mode = 'solution' if slot == 1 else 'answer'
    suffix = '-' + form[0] if form else ''
    code = f'tr_{grade}_{skill}_{slot}_{n}'
    row = dict(code=code, version=1, topic=topic['slug'], primary=skill, secondary=[],
               schema=f'practice-retry-{mode}{suffix}-v1', difficulty=3 if slot else 2,
               provenance=EDITION+'/'+code, statement=statement, answer=str(answer),
               variants=[], solution=[step], card={'title': LABELS[skill][0]},
               catalogue={'grade':f'{grade}-klass', 'url':topic['url']})
    validate_row(row, edition=True)
    public, private, _ = candidate(row, {skill: skill})
    normalize(public['public_schema']['answer_form'], private['answer_key'])
    eid = uuid5(NAMESPACE_URL, EDITION+'/'+code+'/'+topic['slug'])
    vid = uuid5(eid, public['digest'])
    dto = public_dto(SimpleNamespace(id=eid, version_id=vid, code=code, topic_id=topic['id'],
                                     slug=topic['slug'], **public), [skill])
    return dict(vid=str(vid), result=None, exercise=dto, answer=private['answer_key'],
                steps=private['canonical_solution'], submissions=[])
