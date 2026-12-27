# Next steps

Read [STATUS.md](STATUS.md) and [Anvil's next steps](https://github.com/medevilunknown/ANVIL/blob/main/docs/NEXT-STEPS.md) first.

1. Confirm the Vercel project uses root directory `blog`, then set the public address in `site/build.py` and rebuild. Until then the sitemap, feed and social previews are not generated.
2. Decide on [RFC 0002](rfcs/0002-arrays-and-structures.md), arrays and structures ([issue 6](https://github.com/medevilunknown/Mend/issues/6)), then build its first step in Anvil.
3. Record Mend Bench again on the M2 while it is otherwise idle. The published run was made before calls were checked.
4. Hold the first [usability sessions](../usability) with people who have not used Mend.
5. Repeat Mend Bench ([issue 5](https://github.com/medevilunknown/Mend/issues/5)) and experiment 002 on Linux x86-64 and keep the results as new files.
6. Publish the VS Code extension. The maintainer creates the publisher `medevilunknown` at https://marketplace.visualstudio.com/manage and uploads the file from `editors/vscode/package.py` there. Open VSX needs an Eclipse account, its publisher agreement and the `ovsx` tool. Then update the installation guide, the ecosystem page and the extension's README.
7. In Anvil, say what to install when there is no C compiler. Today the message is `[Errno 2] No such file or directory: 'cc'`.
8. Update the ecosystem page when any number on it changes. [GitHub's rule](https://github.com/github-linguist/linguist/blob/main/CONTRIBUTING.md#language-extension-and-filename-usage-requirements) for recognising a language is 2,000 files from many independent repositories, so do not apply before that.
