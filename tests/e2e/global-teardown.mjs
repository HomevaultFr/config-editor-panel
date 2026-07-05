import { stopHomeAssistant } from "./ha-runtime.mjs";

export default async function globalTeardown() {
  await stopHomeAssistant();
}
