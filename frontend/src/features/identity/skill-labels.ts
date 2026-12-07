const russianSkillNames: Readonly<Record<string, string>> = {
  integer_number_line: 'Целые числа на координатной прямой',
  negative_numbers: 'Отрицательные числа',
  sign_rules_add_sub: 'Правила знаков при сложении и вычитании',
  sign_rules_mul_div: 'Правила знаков при умножении и делении',
  distributive_property: 'Распределительное свойство',
  expand_parentheses: 'Раскрытие скобок',
  combine_like_terms: 'Приведение подобных слагаемых',
  equation_balance: 'Равносильные преобразования уравнений',
  linear_one_step: 'Линейные уравнения в одно действие',
  linear_parentheses: 'Линейные уравнения со скобками',
};

export function skillLabel(code: string, storedName: string) {
  return Object.hasOwn(russianSkillNames, code) ? russianSkillNames[code] : storedName;
}
