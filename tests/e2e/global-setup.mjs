import { ensureHomeAssistant } from "./ha-runtime.mjs";

export default async function globalSetup() {
  await ensureHomeAssistant();
}
