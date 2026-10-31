import { createHash } from "node:crypto";
import { statSync } from "node:fs";
const file = process.argv[2];
const st = statSync(file);
const parts = [String(st.mtimeMs), String(st.ctimeMs), String(st.size)];
const total = createHash("sha1").update("plugin-artifact\0");
for (const p of parts) total.update(`${Buffer.byteLength(p)}:` + p);
console.log("rev =", total.digest("hex").slice(0, 12));
