# PARALLAX

A cortex map of a [Hermes Agent](https://hermes-agent.nousresearch.com/docs) install. Skills,
memory entries, user facts, project directories, cron jobs, services and profiles, drawn as one
graph you can drag, click and filter.

I built it for two jobs. Hygiene, so I can see what is dead, dormant or duplicated. And the more
interesting one, noticing which pieces of the install already play together.

![The cortex map](examples/parallax.png)

## What it reads

All of it read-only, from a Hermes home and a directory of projects:

| Source | Becomes |
|---|---|
| `$HERMES_HOME/skills/**/SKILL.md` | skill nodes, marked enabled or disabled from `config.yaml` |
| `$HERMES_HOME/skills/.usage.json` | use counts, last used, ghost records |
| `$HERMES_HOME/memories/*.md` | memory and user fact nodes |
| `$HERMES_HOME/cron/jobs.json` | cron job nodes |
| `$HERMES_HOME/state.db`, the curator ledger | first seen dates and change events |
| children of `$PARALLAX_ROOT` | project directory and loose artefact nodes |
| `systemctl --user` | service nodes, and the directory each one serves |

Nothing is written outside this directory. Missing files are not an error, you just get a thinner
map.

## Quick start

Python 3.10 or newer. It runs on Linux, macOS and Windows, and CI runs the suite on all three.
Service nodes need `systemctl`, so on macOS and Windows the rest of the map still builds without
them.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

PARALLAX_ROOT=~/code .venv/bin/python scripts/extract.py
.venv/bin/python scripts/render.py
```

Two steps, two files. `extract.py` writes `parallax-data.json`. `render.py` inlines `web/` and
that JSON into a single `parallax.html` with no CDN, no framework and no network calls. The page
is a build artefact, so re-run both after a cleanup pass rather than editing it.

If the result looks empty, `python scripts/extract.py --check` prints what every source
contributed and exits non-zero when there is nothing to map. Usually that means `HERMES_HOME` or
`PARALLAX_ROOT` points somewhere without skills or projects in it.

To see a page without touching your own install, run `python examples/build_example.py`. It
builds one from a synthetic home and project tree.

Want it on demand? `scripts/serve.py --port 8735` binds loopback and re-extracts when the data is
older than `PARALLAX_TTL`, so opening the page is the refresh. Add `?refresh=1` to force it. The
server serves the page and its JSON and refuses everything else, including the checkout it lives
in.

Tests: `.venv/bin/pytest -q`

## Configuration

Nothing about a particular machine is compiled in.

| Variable | Default | Meaning |
|---|---|---|
| `PARALLAX_ROOT` | `~/projects` | directory whose children become project nodes |
| `PARALLAX_UNIT_GLOB` | unset | systemd user unit glob to map, e.g. `'myapp*'`. Unset maps every unit whose `ExecStart` or `WorkingDirectory` sits inside `PARALLAX_ROOT` |
| `HERMES_HOME` | `~/.hermes` | the Hermes home to read |
| `PARALLAX_SINCE` | 30 days back | first date on the time slider |
| `PARALLAX_STATE_KNOWN_FROM` | unset | the date from which enabled state is trustworthy, usually the day `config.yaml` entered version control. Unset means always known |
| `PARALLAX_TTL` | `300` | seconds before `serve.py` re-extracts on the next request |
| `PARALLAX_ALLOWED_HOSTS` | unset | hostnames the server accepts besides loopback, comma separated. Set it when a tunnel or proxy presents its own Host header |

## Using it

| Control | What it does |
|---|---|
| hover | dims everything except that node's neighbours |
| click | dossier: use count, last used, first seen, lens, links, and why this link exists |
| double click | locks the selection so neighbours stay lit while you read |
| drag, scroll | move a node, pan, zoom |
| pinch, double tap | the same two, on touch |
| lens buttons | All, Disabled, Dormant, Uncharted, Removed |
| time slider | replay the map day by day over the configured window |

## What the lenses mean

Disabled is a decision you made. It comes from `skills.disabled` in `config.yaml`, `enabled:
false` on a cron job, or a service that is neither enabled nor timer driven.

Dormant means tracked, still enabled and unused for 14 days. A candidate, not a verdict.

Uncharted means there is no usage record at all. That is a hole in the telemetry rather than
evidence of disuse, and some of those skills are probably in constant use with a counter that
never gets written.

Removed is a usage record with no file behind it. Ghosts of skills you deleted.

## How the edges get made

Two classes, drawn differently. Measured edges have a literal mention behind them, and the
matched line is stored so you can read it when you click. Inferred edges come from TF-IDF
similarity and are dashed. A dashed line is a guess, so do not plan around it.

Directory nodes sit next to whatever refers to them. Six measured sources feed those edges:

| Source | Edge | Example |
|---|---|---|
| a skill body naming the directory | skill to dir | a receipts skill naming `receipts/` |
| the directory's own docs naming another project by path | dir to dir | a handoff note naming `~/code/other-project` |
| the directory's own docs citing a skill by path | dir to skill | `.hermes/skills/.../SKILL.md` |
| a shared name | dir to skill | `model-3d/` and `model-3d-reconstruction` |
| a unit's `ExecStart` or `WorkingDirectory`, or a cron script | service or job to dir | `weekly_digest.py` to `digest/` |
| a memory fact naming the directory | fact to dir | a note mentioning `mic-gate` |

A directory with none of that evidence sits on the outer belt. That means nothing in the install
names it, which is a finding about your files rather than a rendering bug. An empty directory
lands there too, and is usually worth deleting.

## What the map cannot tell you

The time slider replays change, not usage. `.usage.json` keeps a counter and one `last_used_at`,
not a history. What you see is what was created, edited or switched off, taken from the curator
ledger, tool calls in `state.db`, and file mtimes.

Enabled state is only known from the date you set. Before `PARALLAX_STATE_KNOWN_FROM` the slider
shows `state assumed`, so do not read a decision you made later into an earlier day.

## Publishing a snapshot

`parallax-data.json` and `parallax.html` contain whatever the install holds: memory text,
absolute paths, hostnames, project names. They are the deliverable on your own machine and
private material on anyone else's. Both are gitignored here for that reason.

## Files

```
parallax.html                     built page
parallax-data.json                extracted nodes, edges, islands, metadata
web/page.html style.css app.js    page sources, inlined at build time
scripts/settings.py               root, hermes home, unit scope, dates, all from the environment
scripts/sources.py                read-only readers, usage key folding, ghost detection
scripts/history.py                first seen and change events
scripts/lenses.py                 disabled, dormant, uncharted, removed
scripts/edges.py                  measured edges with provenance, plus similarity
scripts/islands.py                island geometry
scripts/anchors.py                satellite anchoring and the orphan belt
scripts/extract.py                assembles the JSON, and --check reports sources
scripts/render.py                 inlines web/ and the JSON into one file
scripts/serve.py                  loopback server, re-extracts when stale
examples/build_example.py         a page from a synthetic install
tests/                            the suite, including snapshot invariants
```

## License

MIT. See [LICENSE](LICENSE).
