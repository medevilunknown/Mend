---
url: /mend/ecosystem/
title: Ecosystem
description: Who uses Mend, what exists for it and what has to happen before GitHub recognises it. Counted by hand.
kind: document
---
# Ecosystem

Mend is new, and these numbers say so. We count them by hand and change this page when they change.

| | 27 December 2026 |
| --- | --- |
| Projects outside our two repositories | None that we know of |
| People outside the project who wrote a Mend program | None that we know of |
| Packages | One, for [CSV](https://github.com/medevilunknown/Mend/tree/main/shared). `mendlang add` [copies it into a program](/mend/docs/#packages), from a folder or a Git repository. There is no list of packages by others. A program can also have [several files](/mend/docs/#modules) and import a [small library](https://github.com/medevilunknown/Mend/tree/main/lib) |
| Compiler releases | None. You run it [from the source](/mend/install/) |
| VS Code extension | [Built from the source](/mend/install/#4-errors-and-colours-in-vs-code), not on the Marketplace |
| Benchmarks | [Three small programs against C](/benchmarks/) |

We do not track you, so the compiler cannot tell us how often it is used.

## Made something?

[Tell us](https://github.com/medevilunknown/Mend/issues/new) and we will list it here. It can be small. You can also put this in your README:

<p><img src="/brand/badge.svg" alt="Written in Mend" width="136" height="24"></p>

```text
[![Written in Mend](https://raw.githubusercontent.com/medevilunknown/Mend/main/blog/brand/badge.svg)](https://github.com/medevilunknown/Mend)
```

## Recognition by GitHub

GitHub shows a language in its statistics once it is in a list called Linguist. Its [rules](https://github.com/github-linguist/linguist/blob/main/CONTRIBUTING.md#language-extension-and-filename-usage-requirements) ask for at least 2,000 files from the last year, without forks, spread over many people’s repositories. Files by the language’s own authors may not count.

Until then GitHub treats `.mend` files as plain text. We will apply when other people use Mend that much. Filling repositories with files to reach the number would miss the point, and the reviewers look for it.

## What can be built today

A Mend program can have several files. It can calculate with whole numbers and fractions, and work with lists of any length. It reads and writes files. So small command line tools are possible, such as one that [sorts lines](https://github.com/medevilunknown/Mend/tree/main/apps/sort) or [sums up a CSV file](https://github.com/medevilunknown/Mend/tree/main/apps/summary). Mend cannot use the network yet, so a web server or a game is out of reach. The [roadmap](/roadmap/) has the order in which that changes.
