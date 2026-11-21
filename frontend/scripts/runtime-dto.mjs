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
  return dto;
}
