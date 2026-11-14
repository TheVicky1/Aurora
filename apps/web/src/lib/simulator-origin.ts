export function simulatorOrigin(): string {
  const url = new URL(process.env.SIMULATOR_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000");
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password ||
      url.pathname !== "/" || url.search || url.hash) {
    throw new Error("Invalid simulator origin configuration");
  }
  return url.origin;
}
