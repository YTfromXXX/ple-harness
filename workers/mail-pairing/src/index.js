import { handle } from "./lib.js";

export default {
  async email(message, env) {
    const status = await handle(message, env, { fetch: (u, i) => fetch(u, i), now: () => Math.floor(Date.now() / 1000), rand: (n) => crypto.getRandomValues(new Uint8Array(n)) });
    if (status !== "posted") console.log("mail-pairing:", status);      // a fixed status word only: never content, addresses or keys
  },
};
