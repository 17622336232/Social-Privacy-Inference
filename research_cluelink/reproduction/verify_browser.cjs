// Optional offline projection test. Node built-ins only. Run from any directory.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const html = fs.readFileSync(path.join(__dirname,"Sol500.html"),"utf8");
const corpus = html.split('<script type="application/json" id="corpus">')[1].split("</script>")[0];
const script = html.split("<script>")[1].split("</script>")[0];
const manifest = JSON.parse(fs.readFileSync(path.join(__dirname,
    "../direction_correction_20261208/sol500/dataset/SHA256SUMS.json")));
const context = vm.createContext({document:{getElementById:id=>({textContent:corpus})}});
vm.runInContext(script.slice(0, script.indexOf("function el(")), context);
let count=0;
for (const p of JSON.parse(corpus).world.profiles) {
    for (const mode of ["Home", "Full"]) {
        const key = "public/views/" + p.person_id + "/" + mode.toLowerCase() + ".json";
        const view = context.project(p.person_id, mode);
        const digest = createHash("sha256").update(JSON.stringify(view,null,2)+"\n").digest("hex");
        assert.equal(digest,manifest[key],key);
        count++;
    }
}
assert.equal(count,1000);
console.log("Verified all "+count+" browser projections against the public SHA-256 manifest.");
