export const foundationPaths = ["/", "/materials", "/o-proekte/", "/kontakty/", "/account/", "/admin/"] as const;

export function debugRoutesEnabled(environment: string | undefined): boolean {
  return environment === "development";
}
