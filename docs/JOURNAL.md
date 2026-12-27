# Mend Build Notes

Use medevilunknown/Mend as the Vercel Git project. Select blog as Root Directory, Other as framework, no build or install command and leave Output Directory at the static root. Production tracks main. Confirm that the project belongs to the intended account. Check the preview for each change before promoting. Existing ChatGPT hosting is independent.

Preview with python3 -m http.server 8080 --directory blog from the Mend repo. Open http://localhost:8080/. Check the first two articles, icon gallery, downloads and mobile layout. Keep agent instructions and compiler files outside the served folder.

For each new article pick a concrete question. Explain the intuition before technical details. Include a minimal runnable example, exact source revision, observed output, counterexamples and limitations. Publish measured results with raw data and reproduction commands. Clearly identify proposals and prototypes. Include regressions and failed experiments. Never publish private files or credentials.

Add the article as a stable HTML file in blog. Add the newest entry first in blog/index.html. Preserve old URLs and data. Verify both repo links and rerun examples. Record deployment state separately from Git status.
