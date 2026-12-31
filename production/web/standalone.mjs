// Build a self-contained interactive file without changing the app's dist directory.
import { build } from "vite";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import { join } from "node:path";
import { format } from "prettier";

const temp = await mkdtemp(join(process.cwd(), ".medloop-"));
const opts = {
  mode: "demo",
  logLevel: "error",
  configFile: false,
  envFile: false,
};
try {
  const { output } = await build({ ...opts, build: { write: false } });
  function asset(suffix) {
    const file = output.find((x) => x.fileName.endsWith(suffix));
    if (!file) throw Error("Expected Vite asset " + suffix);
    return file;
  }
  const asData = (file, mime) =>
    "data:" + mime + ";base64," + Buffer.from(file.source).toString("base64");
  const icon = asData(asset(".svg"), "image/svg+xml");
  const photo = asset(".webp");
  let css = asset(".css").source.toString();
  for (const f of output.filter((f) => f.fileName.endsWith(".ttf"))) {
    css = css.replaceAll("/" + f.fileName, asData(f, "font/ttf"));
  }
  const bundle = asset(".js").code;
  const path = "/" + photo.fileName;
  const quoted = ["`", "'", '"']
    .map((q) => q + path + q)
    .find((x) => bundle.includes(x));
  if (!quoted) throw Error("Expected a bundled photograph");
  const js = bundle
    .replaceAll(quoted, "medloopEmbeddedPhoto")
    .replaceAll("</script", "<\\/script");
  // Pre-render the actual page so static HTML readers can see its content too.
  const ssr = await build({
    ...opts,
    build: { ssr: "web/Public.tsx", outDir: temp, copyPublicDir: false },
  });
  const entry = ssr.output.find((f) => f.isEntry);
  const { Landing } = await import(pathToFileURL(join(temp, entry.fileName)));
  const page = renderToStaticMarkup(
    createElement(Landing, { plan: [], hash: "", demo: true }),
  )
    .replace(/<link\b[^>]+>/g, "")
    .replace(/<img src="[^"]*"/, '<img src="PHOTO_URI"');
  if (!page.includes("PHOTO_URI"))
    throw Error("Could not render the sample page.");
  const body = await format(page, {
    parser: "html",
    printWidth: 110,
    htmlWhitespaceSensitivity: "css",
  });
  const notices = (
    await Promise.all(
      [
        "web/Manrope-LICENSE.txt",
        ...["react", "react-dom", "scheduler", "lucide-react"].map(
          (x) => "node_modules/" + x + "/LICENSE",
        ),
      ].map((p) => readFile(p, "utf8")),
    )
  ).join("\n\n");
  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MedLoop · Medicine refills</title>
<link rel="icon" href="${icon}">
<style>${css}</style>
</head>
<body>
<noscript><p class="wrap">Open this file in a browser with JavaScript enabled to try the interactive examples.</p></noscript>
<div id="root">
${body.replace("PHOTO_URI", asData(photo, "image/webp"))}
</div>
<script type="module">
const medloopEmbeddedPhoto = document.querySelector(".delivery-photo").src;
${js}
</script>
<script type="text/plain" id="third-party-licences">${notices}</script>
</body>
</html>`;
  await writeFile("MedLoop.html", html);
  console.log("Created MedLoop.html");
} finally {
  await rm(temp, { recursive: true, force: true });
}
