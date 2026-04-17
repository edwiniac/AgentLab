# WORKTREES.md — Worktree Layout Proposal

## The Proposal

One `main` worktree plus one worktree per topology, for a total of eight:

```
AgentLab/           ← main worktree (branch: main)
../topology-hierarchy/       (branch: topology/hierarchy)
../topology-swarm/           (branch: topology/swarm)
../topology-adversarial/     (branch: topology/adversarial)
../topology-market/          (branch: topology/market)
../topology-blackboard/      (branch: topology/blackboard)
../topology-interrupt/       (branch: topology/interrupt)
../topology-master-apprentice/  (branch: topology/master-apprentice)
```

---

## What `main` holds

```
main/
├── CLAUDE.md
├── ARCHITECTURE.md
├── TOPOLOGIES.md
├── WORKTREES.md
├── README.md
├── pyproject.toml
├── requirements.txt
├── core/               ← abstraction layer (load-bearing wall)
│   ├── agent.py
│   ├── message.py
│   ├── environment.py
│   ├── topology.py
│   ├── runtime.py
│   ├── router.py
│   ├── cost.py
│   └── eval/
├── meridian/           ← shared data substrate
│   ├── models.py
│   ├── substrate.py
│   └── seeds/
├── flagship/           ← capstone demo (ships last)
│   └── demo.py
└── results.db          ← shared SQLite eval store (gitignored)
```

`main` is the only worktree that touches `core/` and `meridian/`. No topology branch modifies either — they import them as a local package.

---

## What each topology worktree holds

```
topology-hierarchy/
├── topologies/
│   └── hierarchy/
│       ├── topology.py       ← implements Topology protocol
│       ├── agents.py         ← AgentDef instances for this topology
│       ├── metrics_plugin.py ← TopologyMetricsPlugin implementation
│       ├── demo.py           ← standalone runnable demo
│       ├── SPEC.md           ← contract, failure modes, native metrics
│       └── tests/
├── pyproject.toml            ← or just dev dependencies; imports core/ via path
└── README.md                 ← the 3-minute explainer for portfolio viewers
```

The topology worktree does not duplicate `core/` or `meridian/`. It references them via a relative path dependency (`../AgentLab/core`) or — once stable — a local editable install (`pip install -e ../AgentLab`).

---

## Why this structure

### Argument 1: Isolation enforces the thesis

The thesis claims topologies are distinct coordination primitives. If all topology implementations live in one directory on one branch, the *physical* code structure contradicts the *logical* claim. Separate worktrees make it structurally hard to let topology code bleed into other topologies — you have to deliberately check out the right branch to touch it.

This is not just aesthetics. When a reviewer looks at `topology-swarm/` in isolation, they see only Swarm code. There is no `hierarchy.py` sitting next to it tempting a copy-paste shortcut that would collapse Swarm into a hierarchy.

### Argument 2: Parallel development without rebase hell

The seven topologies are designed to be developed in parallel after `core/` stabilizes. With a single branch, two concurrent topology implementations will produce merge conflicts in `topologies/__init__.py`, shared test fixtures, and any accidental shared state. With separate worktrees, there are no shared files to conflict on.

### Argument 3: Core changes are a forcing function

When a topology branch needs to change `core/`, it cannot do so directly — it must open a PR against `main`. This is not bureaucracy; it is a load-bearing constraint. `core/` is the thesis contribution. Changes to it must be deliberate and reviewed, not sneaked in as a topology-specific fix.

### Argument 4: Clean eval baselines

Each topology's eval run writes to `results.db` in `main`. Because topology code lives on its own branch and `results.db` is gitignored, there is no risk of topology-specific artifacts polluting the shared results store. The store is the one place all topologies converge; everything else is isolated.

---

## Alternative considered: monorepo, no worktrees

**What it would look like**: All seven topology implementations in `topologies/hierarchy/`, `topologies/swarm/`, etc., all on `main`. One branch, one directory.

**Why rejected**: It technically satisfies the structural requirements but defeats the isolation goal. With all topologies visible simultaneously, the path of least resistance is to copy-paste coordination logic between them. The first sign of hierarchy-in-disguise is usually a helper function that "works for both Hierarchy and Adversarial" — which is exactly what the worktree isolation prevents.

More importantly: the portfolio viewer benefits from being able to `git checkout topology/swarm` and see *only Swarm*. Presenting seven topology implementations side-by-side in one directory asks the viewer to do the separation work that the repo structure should do for them.

---

## Alternative considered: one monorepo worktree per concern (not per topology)

**What it would look like**: `worktree-core`, `worktree-meridian`, `worktree-eval`, `worktree-topologies`, `worktree-flagship`.

**Why rejected**: This splits by *layer*, not by *topology*. It would put all seven topology implementations in one `worktree-topologies` branch, recreating the monorepo problem. The thesis requires topology isolation, not layer isolation.

---

## Dependency flow

```
main (core/, meridian/)
    ↑ PR required for core/ changes
    │
topology/hierarchy  ──┐
topology/swarm      ──┤
topology/adversarial──┤  all import core/ read-only
topology/market     ──┤  all write to results.db
topology/blackboard ──┤
topology/interrupt  ──┤
topology/master-apprentice ─┘
    ↑ all merge into main before flagship
    │
flagship/ (main branch, ships last)
```

---

## Setup commands

```bash
# Initialize repo and main worktree
git init AgentLab
cd AgentLab
git commit --allow-empty -m "chore: initialize repository"

# Create topology branches and worktrees
for topo in hierarchy swarm adversarial market blackboard interrupt master-apprentice; do
    git branch topology/$topo
    git worktree add ../topology-$topo topology/$topo
done

# Verify
git worktree list
```

---

## Merge strategy

Topology branches merge into `main` via PR when:
1. All topology-specific tests pass.
2. The `TopologyMetricsPlugin` is implemented and producing results.
3. The standalone `demo.py` runs end-to-end without errors.
4. `README.md` is written (the 3-minute explainer).

Topology branches are **never** merged into each other. Cross-topology comparison lives in `flagship/` on `main`.
