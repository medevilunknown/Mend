# Mend Build Notes

Use medevilunknown/Mend as the Vercel Git project. Select blog as Root Directory, Other as framework, no build or install command and leave Output Directory at the static root. Production tracks main. Confirm that the project belongs to the intended account. Check the preview for each change before promoting. Existing ChatGPT hosting is independent.

The site covers Mend and Anvil equally. Only describe a feature as available if it works in the pinned compiler.

The home page shows IR that the build script makes with the pinned compiler, so it changes when the pin does. blog/brand/anvil-pipeline.svg is a copy of brand/pipeline.svg in ANVIL. Update both when a stage changes.

Run python3 site/build.py after editing site/, docs/ or an example, and commit the output. Preview with python3 -m http.server 8080 --directory blog from the Mend repo and open http://localhost:8080/. Check a new article, the playground, the icon gallery and the mobile layout. Keep agent instructions and compiler files outside the served folder, except the copy the playground loads from assets/anvil.json.

Once the public address is confirmed, set SITE_URL in site/build.py and rebuild. That adds canonical links, the sitemap and the RSS feed.

For each new article pick a concrete question. Explain the intuition before technical details. Include a minimal runnable example, exact source revision, observed output, counterexamples and limitations. Publish measured results with raw data and reproduction commands. Clearly identify proposals and prototypes. Include regressions and failed experiments. Never publish private files or credentials.

Add the article to site/articles with the next number. The file name becomes its permanent URL. Lists on the site update themselves. A fenced mend block must be a complete program, and an output block after it must match what the program prints. Tests check both. Use mend-part for fragments. Preserve old URLs and data. memory.html, anvil.html and results.csv are handwritten and stay as published. Update site/pages/changelog.md. Verify repo links and rerun examples. Record deployment state separately from Git status.
