import fs from "node:fs";
import assert from "node:assert/strict";
const files = fs.readdirSync("dist/assets").filter((n) => n.endsWith(".js"));
assert(files.length && !fs.existsSync("dist/training"));
for (const name of files) {
  const text = fs.readFileSync("dist/assets/" + name,"utf8");
  assert(!/DEMO_SECRET|#simulator|patient simulator|copy Meera|type S and|type P and|DB_PASSWORD|postgresql:\/\/|ACCOUNT_INBOX|private-mail|training inbox|operator@example\.test|REVIEWER_ADDRESS/i.test(text), "Training instruction or credential marker in "+name);
}
console.log("Production asset scan passed",files.length,"JS chunks");
