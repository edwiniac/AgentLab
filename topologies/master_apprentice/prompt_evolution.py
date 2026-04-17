"""
Intra-run prompt evolution — the new primitive for Master-Apprentice.

The Apprentice's system prompt is a mutable document that accumulates
learned rules across iterations within a single run. The Master reads
the Apprentice's output, identifies what was wrong or missing, and
produces a diff of rule additions/removals.

The Apprentice must restate each new rule in its own words before
applying it — preventing blind agreement (the 'yes-and' failure mode
where the Apprentice acknowledges feedback without internalising it).

To prevent prompt bloat, the rule set is periodically compressed:
semantically duplicate rules are merged, and rules that have been
consistently applied are collapsed into a single generalisation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_RULES = 20          # compress when this many rules are accumulated
COMPRESS_THRESHOLD = 15  # trigger compression at this count


@dataclass
class LearnedRule:
    id: int
    rule: str
    source_iteration: int
    times_applied: int = 0

    def __str__(self) -> str:
        return f"[Rule {self.id}] {self.rule}"


@dataclass
class PromptEvolutionState:
    """
    Mutable state representing the Apprentice's evolving system prompt.

    base_prompt:   the fixed, non-evolving part (role description, constraints)
    learned_rules: rules added by the Master over the run
    iteration:     current iteration number (for labelling new rules)
    """
    base_prompt: str
    learned_rules: list[LearnedRule] = field(default_factory=list)
    iteration: int = 0
    _next_rule_id: int = 0

    def add_rules(self, rules: list[str]) -> list[LearnedRule]:
        """Add new rules. Returns the added rules."""
        added = []
        for rule in rules:
            rule = rule.strip()
            if not rule:
                continue
            lr = LearnedRule(
                id=self._next_rule_id,
                rule=rule,
                source_iteration=self.iteration,
            )
            self._next_rule_id += 1
            self.learned_rules.append(lr)
            added.append(lr)
        return added

    def remove_rule(self, rule_id: int) -> bool:
        before = len(self.learned_rules)
        self.learned_rules = [r for r in self.learned_rules if r.id != rule_id]
        return len(self.learned_rules) < before

    def mark_applied(self, rule_id: int) -> None:
        for r in self.learned_rules:
            if r.id == rule_id:
                r.times_applied += 1

    def should_compress(self) -> bool:
        return len(self.learned_rules) >= COMPRESS_THRESHOLD

    def compress(self, compressed_rules: list[str]) -> None:
        """Replace current rules with a compressed set. Called after Master synthesises."""
        self.learned_rules = []
        self._next_rule_id = 0
        self.add_rules(compressed_rules)

    def current_prompt(self) -> str:
        """Build the full current system prompt."""
        if not self.learned_rules:
            return self.base_prompt
        rule_block = "\n".join(f"- {r.rule}" for r in self.learned_rules)
        return (
            f"{self.base_prompt}\n\n"
            f"## Rules learned so far (iteration {self.iteration})\n"
            f"{rule_block}"
        )

    def rules_summary(self) -> str:
        if not self.learned_rules:
            return "(no rules yet)"
        return "\n".join(str(r) for r in self.learned_rules)


def parse_master_feedback(text: str) -> tuple[list[str], list[int]]:
    """
    Parse Master's feedback response into (rules_to_add, rule_ids_to_remove).

    Expected format:
        ADD_RULE: <rule text>
        ADD_RULE: <rule text>
        REMOVE_RULE: <rule_id>
    """
    add_rules: list[str] = []
    remove_ids: list[int] = []
    for line in text.splitlines():
        l = line.strip()
        if l.upper().startswith("ADD_RULE:"):
            rule = l.split(":", 1)[1].strip()
            if rule:
                add_rules.append(rule)
        elif l.upper().startswith("REMOVE_RULE:"):
            try:
                rid = int(l.split(":", 1)[1].strip())
                remove_ids.append(rid)
            except ValueError:
                pass
    return add_rules, remove_ids


def parse_restatement(text: str) -> list[str]:
    """
    Extract rules the Apprentice restated in its own words.
    Format: UNDERSTOOD: <restatement>
    Returns a list of restatement strings (may be empty if Apprentice didn't restate).
    """
    restatements = []
    for line in text.splitlines():
        l = line.strip()
        if l.upper().startswith("UNDERSTOOD:"):
            restatements.append(l.split(":", 1)[1].strip())
    return restatements
