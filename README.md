# PARALLAX — a cortex map of a Hermes Agent install

One page that shows everything a [Hermes Agent](https://hermes-agent.nousresearch.com/docs)
install holds — skills, memory, user facts, project directories, cron jobs, services and
profiles — as an explorable graph. It is built for two jobs: **hygiene** (what is dead,
dormant or duplicated) and **creative review** (what plays together, and what could be built
next).

Named for the shift you see when the same object is viewed from a different position: the
same install, seen from above instead of one file at a time.

![The cortex map](examples/parallax.png)

## What it reads

Read-only, from a Hermes home and a directory of projects:

| Source | Becomes |
|---|---|
| `$HERMES_HOME/skills/**/SKILL.md` | skill nodes, marked enabled or disabled by `config.yaml` |
| `$HERMES_HOME/skills/.usage.json` | use counts, last used, ghost records |
| `$HERMES_HOME/memories/*.md` | memory and user-fact nodes |
| `$HERMES_HOME/cron/jobs.json` | cron job nodes |
| `$HERMES_HOME/state.db`, the curator ledger | first-seen and change events |
| immediate children of `$PARALLAX_ROOT` | project directory and loose artefact nodes |
| `systemctl --user` | service nodes, plus the directory each one serves |

Nothing is written outside this directory. A fresh install with no ledger, memories, cron
jobs or profiles maps to an empty page rather than an error.

## Quick start

Python 3.10 or newer. Developed and tested on Linux; the service half of the map needs
`systemctl --user`, and on macOS or Windows everything else still builds (you just get no
service nodes). Say which root you want, or it looks at `~/projects`.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

PARALLAX_ROOT=~/code .venv/bin/python scripts/extract.py   # read the install
.venv/bin/python scripts/render.py                         # build the page
.venv/bin/python scripts/serve.py --port 8735              # or just open parallax.html
```

`extract.py` writes `parallax-data.json`; `render.py` inlines `web/` and that JSON into a
single self-contained `parallax.html` — no CDN, no framework, no network requests. Run both
after any cleanup pass: the page is a build artefact, never hand-edited.

Want to see it without touching your own install? `python examples/build_example.py` builds a
page from a synthetic Hermes home and project tree.

Tests: `.venv/bin/pytest -q`

## Configuration

Everything machine-specific comes from the environment, so nothing is compiled in.

| Variable | Default | Meaning |
|---|---|---|
| `PARALLAX_ROOT` | `~/projects` | directory whose immediate children are project nodes |
| `PARALLAX_UNIT_GLOB` | *(unset)* | systemd user-unit glob to map, e.g. `'myapp*'`. Unset maps every unit whose `ExecStart` or `WorkingDirectory` points inside `PARALLAX_ROOT` |
| `HERMES_HOME` | `~/.hermes` | the Hermes home to read |
| `PARALLAX_SINCE` | 30 days back | first date on the time slider |
| `PARALLAX_STATE_KNOWN_FROM` | *(unset)* | the date from which enabled/disabled state is trustworthy, usually the day `config.yaml` entered version control. Unset means "always known" |
| `PARALLAX_TTL` | `300` | seconds before `serve.py` re-extracts on the next request |

## Serving it

`serve.py` is a loopback static server that re-extracts when the data is older than
`PARALLAX_TTL`, so opening the page is itself the refresh; `?refresh=1` forces a rebuild. Bind
it to `127.0.0.1` and put whatever tunnel or reverse proxy you already run in front of it. The
page needs no other backend.

## Using it

| Control | What it does |
|---|---|
| hover | dims everything except that node's neighbours |
| click | dossier: uses, last used, first seen, lens, links, and *why this link exists* |
| double-click | **locks** the selection — neighbours stay lit while you read and move around |
| drag / scroll | move a node, pan, zoom |
| pinch / double-tap (touch) | zoom, and lock a node |
| lens buttons | All · Disabled · Dormant · Uncharted · Removed |
| time slider | replay the map day by day over the configured window |

## What the lenses mean

- **Disabled** — an explicit decision: `config.yaml → skills.disabled`, cron `enabled: false`,
  or a service that is neither enabled nor timer-driven.
- **Dormant** — tracked, still enabled, unused for 14 days. A candidate.
- **Uncharted** — **no usage record exists**. That is a gap in the telemetry, not evidence of
  disuse; those skills may be in constant use with the counter never written.
- **Removed** — a usage record with no file on disk. Ghosts of deleted skills.

## How edges are made

Edges come in two classes and are drawn differently: **measured** (a document literally names
a directory, unit, script or another skill — the matched line is stored and shown when you
click the edge) and **inferred** (TF-IDF similarity, dashed). Never treat the dashed ones as
facts.

A directory is a satellite, so it sits next to whatever references it. Six measured sources
feed those edges, each keeping the matched line as its receipt:

| Source | Edge | Example |
|---|---|---|
| a skill body naming the directory | skill → dir | a receipts skill naming `receipts/` |
| the directory's own docs naming another project by path | dir → dir | a handoff note naming `~/code/other-project` |
| the directory's own docs citing a skill by path | dir → skill | `.hermes/skills/…/SKILL.md` |
| a name match: directory and skill share the name | dir → skill | `model-3d/` ↔ `model-3d-reconstruction` |
| a unit's `ExecStart`/`WorkingDirectory`, or a cron script | service / job → dir | `weekly_digest.py` → `digest/` |
| a memory fact naming the directory | fact → dir | a note mentioning `mic-gate` |

A directory with no such evidence stays on the outer belt as "no recorded relationship". That
is a finding, not a rendering fault: nothing in the install names it. An empty directory gets
the same treatment, and is worth deleting outright.

## Two honest caveats

1. **The time slider replays change, not usage.** `.usage.json` keeps a counter and one
   `last_used_at`, not a history. What the slider shows is what was created, edited and
   switched off, taken from the curator ledger, tool calls in `state.db`, and file mtimes.
2. **Disabled state is only known from the date you set.** Before `PARALLAX_STATE_KNOWN_FROM`,
   the slider shows `state assumed` — do not read a pre-existing decision into those dates.

## A note on publishing a built page

`parallax-data.json` and `parallax.html` contain whatever the install holds: memory text,
absolute paths, hostnames, project names. They are the deliverable for your own machine and
private material for anyone else's. Both are gitignored here for that reason.

## Files

```
parallax.html            built page (the deliverable)
parallax-data.json       extracted nodes, edges, islands, meta
web/page.html|style.css|app.js   page sources
scripts/settings.py      project root, hermes home, unit scope, dates — from the environment
scripts/sources.py       read-only readers (usage-key folding, ghost detection)
scripts/history.py       first-seen and change events
scripts/lenses.py        disabled / dormant / uncharted / removed
scripts/edges.py         measured edges with provenance, plus similarity
scripts/islands.py       deterministic island geometry
scripts/anchors.py       satellite anchoring and the orphan belt
scripts/extract.py       assembles the JSON
scripts/render.py        inlines web/ + JSON into one file
scripts/serve.py         loopback server that re-extracts when stale
examples/build_example.py  builds a page from a synthetic install
tests/                   the suite, including snapshot invariants
```

## License

MIT. See [LICENSE](LICENSE).
