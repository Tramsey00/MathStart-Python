import {readFileSync} from "node:fs";
import {resolve} from "node:path";

export function runtimeDto(root) {
  const read = path => JSON.parse(readFileSync(resolve(root, "specs/api/schemas", path), "utf8"));
  const dto = read("dto-v1.schema.json");
  const additions = read("practice-dto-v1.addendum.json");
  for (const [name, fields] of Object.entries(additions)) {
    const properties = dto.$defs[name].properties;
    if (Object.keys(fields).some(field => Object.hasOwn(properties, field))) {
      throw new Error("Practice DTO fields overwrite " + name);
    }
    Object.assign(properties, fields);
  }
  for (const [name, schema] of Object.entries(attemptHistoryContract(root).$defs)) {
    if (Object.hasOwn(dto.$defs, name)) throw new Error("Attempt history schema overrides " + name);
    dto.$defs[name] = schema;
  }
  Object.assign(dto.$defs, read('practice-flow-v2.schema.json').$defs);
  const guided = read('adaptive-v1.addendum.json');
  for (const name of ['DiagnosticSession', 'PracticeSession']) {
    dto.$defs[name].properties.results = guided.results;
    dto.$defs[name].required.push('results');
  }
  dto.$defs.PracticeCreateRequest.properties.origin_exercise_id = guided.origin_exercise_id;
  Object.assign(dto.$defs, guided.$defs);
  return dto;
}

export function attemptHistoryContract(root) {
  return JSON.parse(readFileSync(resolve(root, "specs/api/schemas/attempt-history-v1.addendum.json"), "utf8"));
}
