# Section labels

Only with `sections: yes`. After `detect` and `report` on a page folder:

```bash
uv run --project $R section-scan label $W/runs/01-<slug>
```

- One Claude Haiku request per page, through the `claude` command already logged in on this machine: no
  API key needed. About 10 seconds and a fraction of a cent per page.
- Haiku names each section from its screenshot, from a fixed list (`header`, `hero`, `services`,
  `testimonials`, `faq`, `contact`, `footer`…). There is no review step: the labels go on the board as
  they come.
- If labelling fails for a page, build the board anyway: its sections show their layout role (`flow`,
  `header`, `footer`) instead of a label. Say so in the report.
