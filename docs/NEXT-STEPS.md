# Next steps

Read [STATUS.md](STATUS.md) and [Anvil's next steps](https://github.com/medevilunknown/ANVIL/blob/main/docs/NEXT-STEPS.md) first.

1. Confirm the Vercel project uses root directory `blog`, then set the public address in `site/build.py` and rebuild. Until then the sitemap, feed and social previews are not generated.
2. Continue [RFC 0006](rfcs/0006-memory.md), the heap and who owns memory. Functions that take arrays of any length work. `print` allocates nothing. `new`, one owner, `move` and freeing work, and `@deny(alloc)` is checked. Next are arrays of any length inside structures, and an application that reads input of any size. The open questions of [RFC 0004](rfcs/0004-calling-c.md) are the ones about C.
3. Record Mend Bench again on the M2 while it is otherwise idle. The run of 28 December had other programs open.
4. Hold the first [usability sessions](../usability) with people who have not used Mend.
5. Repeat Mend Bench ([issue 5](https://github.com/medevilunknown/Mend/issues/5)) and experiment 002 on Linux x86-64 and keep the results as new files.
6. Publish the VS Code extension. The maintainer creates the publisher `medevilunknown` at https://marketplace.visualstudio.com/manage and uploads the file from `editors/vscode/package.py` there. Open VSX needs an Eclipse account, its publisher agreement and the `ovsx` tool. Then update the installation guide, the ecosystem page and the extension's README.
7. Update the ecosystem page when any number on it changes. [GitHub's rule](https://github.com/github-linguist/linguist/blob/main/CONTRIBUTING.md#language-extension-and-filename-usage-requirements) for recognising a language is 2,000 files from many independent repositories, so do not apply before that.
