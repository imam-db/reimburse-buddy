// Reads `wrangler containers list|instances --json` on stdin and prints one field, for the deploy workflow's
// verify step (no jq needed). Usage: node deploy-json.js <app|main> <field> <default>
//   app  -> the "reimburse-buddy-appcontainer" application in a containers list
//   main -> the instance named "main" in a containers instances list
const [which, field, fallback = ""] = process.argv.slice(2);
const name = which === "app" ? "reimburse-buddy-appcontainer" : "main";
let raw = "";
process.stdin.on("data", (d) => (raw += d)).on("end", () => {
  let items = [];
  try {
    items = JSON.parse(raw);
  } catch {
    items = [];
  }
  const item = Array.isArray(items) ? items.find((x) => x && x.name === name) : undefined;
  const value = item ? item[field] : undefined;
  console.log(value === undefined || value === null ? fallback : value);
});
