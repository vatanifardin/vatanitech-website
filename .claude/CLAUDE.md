# Notes for Claude: vatanitech.com

**The to-do list and all the notes are in another repository, a private one:**
`vatanifardin/privacy-policies`, folder `website-notes/`. Read them before any
work here:

1. `website-notes/CLAUDE.md`: how the site is worked on, and the owner's rules;
2. `website-notes/TODO.md`: the owner's to-do list (tick and add items there);
3. `website-notes/README.md`: the documentation of the site.

How to get it:

- in a cloud session: add the repository `vatanifardin/privacy-policies` to the
  session (the tool `add_repo`), clone it, and open the folder;
- on the owner's computers: `~/Projects/privacy-policies` or
  `~/Developer/privacy-policies` (`git pull` first).

The build needs that repository too (the apps' privacy policies are in it). If
you cannot reach it, say so to the owner and stop: do not guess its rules.

Until you have read them, these hold:

- This repository is PUBLIC. Write no to-do items, findings, open problems or
  private details here: they go in the private one.
- A push to `main` publishes the website. Commit to `main` and push it only
  when the owner says yes. `git pull` first: a price robot commits to `main`.
- Never edit a built page by hand: `_tools/build.py` writes them.
