"use strict";

// ═══════════════════════════════════════════════════════
//  INCIDENT TIMELINE DATA  (Page 1)
// ═══════════════════════════════════════════════════════
const TIMELINE = [
  { ts:"02:47:03", cls:"c-critical", flash:true,  svc:"api-gateway",        evt:"OOM kill detected — pod restarted",                detail:"Memory utilisation: 98.7% → kernel terminated process" },
  { ts:"02:47:31", cls:"c-alert",    flash:false, svc:"monitoring",          evt:"Alert ALT-2024-001 fired",                          detail:"memory.utilization > 95% sustained for 3 consecutive minutes" },
  { ts:"02:49:14", cls:"c-critical", flash:true,  svc:"api-gateway",        evt:"Second OOM kill — restart loop confirmed",          detail:"Pod restart count: 3 in under 2 minutes. CrashLoopBackOff imminent." },
  { ts:"02:51:22", cls:"c-critical", flash:false, svc:"auth-service",       evt:"Cascade failure — 503s propagating downstream",    detail:"auth-service depends on api-gateway connection pool; timeouts accumulating" },
  { ts:"02:52:07", cls:"c-page",     flash:false, svc:"oncall-system",      evt:"@infra-oncall paged via PagerDuty",                  detail:"SLA breach threshold crossed: error rate > 5% for > 5 minutes" },
  { ts:"02:53:41", cls:"c-status",   flash:false, svc:"incident-commander", evt:"IC online — P1 declared, war room opened",          detail:"All-hands escalation. Customers notified within 10 minutes." },
  { ts:"02:55:00", cls:"c-incident", flash:false, svc:"system",             evt:"INC-2024-001 opened — Severity P1",                  detail:"Coordinator: @infra-lead. Estimated impact: 12% of ingestion API traffic." },
  { ts:"02:58:33", cls:"c-analysis", flash:false, svc:"engineering",        evt:"Root cause hypothesis: v2.1.4 memory leak",         detail:"Connection pool manager — unbounded allocation under sustained load" },
  { ts:"03:00:47", cls:"c-action",   flash:false, svc:"engineering",        evt:"Rollback to v2.1.3 initiated",                      detail:"kubectl set image deployment/api-gateway api-gateway=registry/api-gateway:2.1.3" },
  { ts:"03:12:15", cls:"c-recovery", flash:false, svc:"api-gateway",        evt:"api-gateway healthy — error rate dropping",         detail:"Memory: 34%. Restart count: 0. Traffic restored to full capacity." },
  { ts:"03:22:44", cls:"c-resolved", flash:false, svc:"all-services",       evt:"All services nominal — P1 resolved",                detail:"Total duration: 35 minutes 41 seconds. Post-mortem scheduled." },
];

// ═══════════════════════════════════════════════════════
//  SVG DIAGRAM BUILDERS
// ═══════════════════════════════════════════════════════
function mkArrow(id, color) {
  return `<marker id="${id}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 1.5L8.5 5L0 8.5z" fill="${color}"/></marker>`;
}

const SVGS = {
  interrupt: `<svg viewBox="0 0 420 200" xmlns="http://www.w3.org/2000/svg">
  <defs>${mkArrow('ab','#4f8ef7')}${mkArrow('ag','#3dd68c')}${mkArrow('ar','#e05555')}</defs>
  <text x="65" y="14" text-anchor="middle" fill="#2e3850" font-family="monospace" font-size="9" letter-spacing="1">PRIORITY QUEUE</text>
  <!-- P1 (urgent) -->
  <rect x="10" y="20" width="110" height="30" rx="4" fill="#1a0808" stroke="#e05555" stroke-width="1.5"/>
  <circle cx="24" cy="35" r="5" fill="#e05555" opacity=".85"/>
  <text x="75" y="40" text-anchor="middle" fill="#e05555" font-family="monospace" font-size="10" font-weight="500">P1 · OOM Alert</text>
  <!-- P2 -->
  <rect x="10" y="58" width="110" height="28" rx="4" fill="#0e1118" stroke="#2e3850" stroke-width="1"/>
  <circle cx="24" cy="72" r="5" fill="#f5a623" opacity=".35"/>
  <text x="75" y="77" text-anchor="middle" fill="#2e3850" font-family="monospace" font-size="10">P2 · Disk Warn</text>
  <!-- P3 -->
  <rect x="10" y="93" width="110" height="28" rx="4" fill="#0e1118" stroke="#1c2235" stroke-width="1"/>
  <circle cx="24" cy="107" r="5" fill="#2e3850" opacity=".5"/>
  <text x="75" y="112" text-anchor="middle" fill="#1c2235" font-family="monospace" font-size="10">P3 · SSL Renew</text>
  <!-- preemption note -->
  <text x="65" y="140" text-anchor="middle" fill="#e05555" font-family="monospace" font-size="8" opacity=".6">P1 preempts queue</text>
  <!-- Arrow P1 → Dispatcher -->
  <line x1="120" y1="35" x2="175" y2="68" stroke="#4f8ef7" stroke-width="1.5" marker-end="url(#ab)"/>
  <!-- Dispatcher -->
  <circle cx="203" cy="80" r="30" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.5"/>
  <text x="203" y="76" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="9">TRIAGE</text>
  <text x="203" y="89" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="9">NURSE</text>
  <!-- Arrow → IC -->
  <line x1="233" y1="63" x2="295" y2="38" stroke="#3dd68c" stroke-width="1.5" marker-end="url(#ag)"/>
  <!-- Arrow → Resolver -->
  <line x1="233" y1="97" x2="295" y2="122" stroke="#3dd68c" stroke-width="1.5" marker-end="url(#ag)"/>
  <!-- IC -->
  <circle cx="320" cy="28" r="24" fill="#0d1a12" stroke="#3dd68c" stroke-width="1.5"/>
  <text x="320" y="24" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="9">INCIDENT</text>
  <text x="320" y="36" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="9">CMDR</text>
  <!-- Resolver -->
  <circle cx="320" cy="132" r="24" fill="#0d1a12" stroke="#3dd68c" stroke-width="1.5"/>
  <text x="320" y="128" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="9">RESOLVER</text>
  <text x="320" y="140" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="9">AGENT</text>
  <!-- debounce label -->
  <rect x="160" y="154" width="106" height="18" rx="3" fill="#0e1118" stroke="#1c2235"/>
  <text x="213" y="167" text-anchor="middle" fill="#56647c" font-family="monospace" font-size="9">DEBOUNCE 2s</text>
</svg>`,

  swarm: `<svg viewBox="0 0 420 200" xmlns="http://www.w3.org/2000/svg">
  <defs>${mkArrow('ab','#4f8ef7')}${mkArrow('am','#a78bfa')}${mkArrow('ag','#3dd68c')}</defs>
  <!-- Environment box -->
  <rect x="140" y="60" width="140" height="80" rx="6" fill="#100a1a" stroke="#a78bfa" stroke-width="1.5" stroke-dasharray="5,3"/>
  <text x="210" y="96" text-anchor="middle" fill="#a78bfa" font-family="monospace" font-size="9">ENVIRONMENT</text>
  <text x="210" y="109" text-anchor="middle" fill="#a78bfa" font-family="monospace" font-size="9">pheromone trails</text>
  <!-- Pheromone dots -->
  <circle cx="175" cy="82" r="2" fill="#a78bfa" opacity=".5"/>
  <circle cx="195" cy="78" r="2" fill="#a78bfa" opacity=".6"/>
  <circle cx="220" cy="85" r="2" fill="#a78bfa" opacity=".4"/>
  <circle cx="240" cy="76" r="3" fill="#a78bfa" opacity=".8"/>
  <circle cx="255" cy="90" r="2" fill="#a78bfa" opacity=".5"/>
  <!-- Scout agents (perimeter) -->
  <circle cx="50"  cy="50"  r="20" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.5"/>
  <text x="50"  y="47"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">SCOUT</text>
  <text x="50"  y="57"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">api-gw</text>
  <circle cx="50"  cy="150" r="20" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.5"/>
  <text x="50"  y="147" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">SCOUT</text>
  <text x="50"  y="157" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">auth-svc</text>
  <!-- Scouts point INTO environment -->
  <line x1="70"  y1="58"  x2="138" y2="84"  stroke="#4f8ef7" stroke-width="1.3" marker-end="url(#ab)"/>
  <line x1="70"  y1="143" x2="138" y2="116" stroke="#4f8ef7" stroke-width="1.3" marker-end="url(#ab)"/>
  <!-- NO DIRECT MESSAGES marker -->
  <line x1="50" y1="70" x2="50" y2="130" stroke="#e05555" stroke-width="1" stroke-dasharray="3,3" opacity=".5"/>
  <text x="14" y="103" text-anchor="middle" fill="#e05555" font-family="monospace" font-size="7" transform="rotate(-90,14,103)" opacity=".7">NO MESSAGES</text>
  <!-- Analyst reads FROM environment -->
  <circle cx="370" cy="100" r="22" fill="#0d1a12" stroke="#3dd68c" stroke-width="1.5"/>
  <text x="370" y="97"  text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="9">ANALYST</text>
  <text x="370" y="109" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="9">density≥3</text>
  <line x1="280" y1="100" x2="346" y2="100" stroke="#3dd68c" stroke-width="1.5" marker-end="url(#ag)"/>
  <text x="313" y="95" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="8" opacity=".7">reacts to</text>
</svg>`,

  adversarial: `<svg viewBox="0 0 420 200" xmlns="http://www.w3.org/2000/svg">
  <defs>${mkArrow('ar','#e05555')}${mkArrow('ag','#3dd68c')}${mkArrow('ap','#a78bfa')}${mkArrow('aw','#f5a623')}</defs>
  <!-- Prosecution -->
  <circle cx="80" cy="130" r="32" fill="#1a0808" stroke="#e05555" stroke-width="1.5"/>
  <text x="80" y="126" text-anchor="middle" fill="#e05555" font-family="monospace" font-size="9">PROSECU-</text>
  <text x="80" y="138" text-anchor="middle" fill="#e05555" font-family="monospace" font-size="9">TION</text>
  <!-- Defence -->
  <circle cx="340" cy="130" r="32" fill="#081a0d" stroke="#3dd68c" stroke-width="1.5"/>
  <text x="340" y="126" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="9">DEFENCE</text>
  <!-- NO DIRECT LINE (crossed out) -->
  <line x1="113" y1="130" x2="308" y2="130" stroke="#e05555" stroke-width="1" stroke-dasharray="4,4" opacity=".25"/>
  <text x="210" y="125" text-anchor="middle" fill="#e05555" font-family="monospace" font-size="9" opacity=".6">✕</text>
  <text x="210" y="142" text-anchor="middle" fill="#e05555" font-family="monospace" font-size="7" opacity=".5">NO DIRECT COMM</text>
  <!-- Judge (top center) -->
  <circle cx="210" cy="45" r="30" fill="#110d1a" stroke="#a78bfa" stroke-width="2"/>
  <text x="210" y="41" text-anchor="middle" fill="#a78bfa" font-family="monospace" font-size="9">JUDGE</text>
  <text x="210" y="53" text-anchor="middle" fill="#a78bfa" font-family="monospace" font-size="8">render_verdict</text>
  <!-- Arrows both sides → judge -->
  <line x1="107" y1="108" x2="183" y2="68" stroke="#e05555" stroke-width="1.5" marker-end="url(#ar)"/>
  <line x1="313" y1="108" x2="237" y2="68" stroke="#3dd68c" stroke-width="1.5" marker-end="url(#ag)"/>
  <!-- Judge → Verdict -->
  <line x1="210" y1="75" x2="210" y2="158" stroke="#a78bfa" stroke-width="1.5" stroke-dasharray="4,3" marker-end="url(#ap)"/>
  <rect x="175" y="160" width="70" height="22" rx="4" fill="#110d1a" stroke="#a78bfa" stroke-width="1"/>
  <text x="210" y="175" text-anchor="middle" fill="#a78bfa" font-family="monospace" font-size="9">VERDICT</text>
</svg>`,

  'master-apprentice': `<svg viewBox="0 0 420 200" xmlns="http://www.w3.org/2000/svg">
  <defs>${mkArrow('aa','#f5a623')}${mkArrow('ac','#38bdf8')}${mkArrow('ag','#3dd68c')}</defs>
  <!-- Master -->
  <circle cx="210" cy="45" r="30" fill="#1a1108" stroke="#f5a623" stroke-width="2"/>
  <text x="210" y="41" text-anchor="middle" fill="#f5a623" font-family="monospace" font-size="9">MASTER</text>
  <text x="210" y="53" text-anchor="middle" fill="#f5a623" font-family="monospace" font-size="8">ADD_RULE / REMOVE</text>
  <!-- Apprentice -->
  <circle cx="210" cy="140" r="30" fill="#081218" stroke="#38bdf8" stroke-width="2"/>
  <text x="210" y="136" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="9">APPRENTICE</text>
  <text x="210" y="148" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="8">UNDERSTOOD:</text>
  <!-- Arrow Master → Apprentice (feedback) -->
  <line x1="198" y1="75" x2="198" y2="110" stroke="#f5a623" stroke-width="1.5" marker-end="url(#aa)"/>
  <text x="175" y="97" text-anchor="middle" fill="#f5a623" font-family="monospace" font-size="8" opacity=".8">feedback</text>
  <!-- Arrow Apprentice → Master (restatement) -->
  <line x1="222" y1="110" x2="222" y2="75" stroke="#38bdf8" stroke-width="1.5" marker-end="url(#ac)"/>
  <text x="248" y="97" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="8" opacity=".8">restatement</text>
  <!-- Self-loop on Apprentice (prompt rewrite) -->
  <path d="M 235 140 Q 310 140 310 175 Q 310 190 260 188 Q 230 186 228 168" fill="none" stroke="#38bdf8" stroke-width="1.3" stroke-dasharray="4,3" marker-end="url(#ac)"/>
  <text x="320" y="160" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="8" opacity=".75">REWRITES</text>
  <text x="320" y="172" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="8" opacity=".75">OWN PROMPT</text>
  <!-- Output -->
  <rect x="80" y="160" width="70" height="22" rx="4" fill="#0d1a12" stroke="#3dd68c" stroke-width="1"/>
  <text x="115" y="175" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="9">OUTPUT</text>
  <line x1="185" y1="155" x2="153" y2="164" stroke="#3dd68c" stroke-width="1.3" marker-end="url(#ag)"/>
</svg>`,

  blackboard: `<svg viewBox="0 0 420 200" xmlns="http://www.w3.org/2000/svg">
  <defs>${mkArrow('ab','#4f8ef7')}${mkArrow('ap','#a78bfa')}${mkArrow('ag','#3dd68c')}</defs>
  <!-- Central board -->
  <rect x="148" y="68" width="124" height="64" rx="6" fill="#110d1a" stroke="#a78bfa" stroke-width="2"/>
  <text x="210" y="92" text-anchor="middle" fill="#a78bfa" font-family="monospace" font-size="9" font-weight="500">BLACKBOARD</text>
  <text x="210" y="104" text-anchor="middle" fill="#a78bfa" font-family="monospace" font-size="8">APPEND-ONLY</text>
  <text x="210" y="116" text-anchor="middle" fill="#a78bfa" font-family="monospace" font-size="8">convergence threshold</text>
  <!-- KS agents (4 directions) -->
  <circle cx="60"  cy="100" r="22" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.5"/>
  <text x="60"  y="96"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">KS</text>
  <text x="60"  y="107" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="7">timeline</text>
  <circle cx="210" cy="22"  r="22" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.5"/>
  <text x="210" y="18"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">KS</text>
  <text x="210" y="29"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="7">security</text>
  <circle cx="360" cy="100" r="22" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.5"/>
  <text x="360" y="96"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">KS</text>
  <text x="360" y="107" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="7">perf</text>
  <circle cx="210" cy="175" r="22" fill="#0d1a12" stroke="#3dd68c" stroke-width="1.5"/>
  <text x="210" y="171" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="8">SYNTH</text>
  <text x="210" y="182" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="7">reads board</text>
  <!-- KS → board arrows -->
  <line x1="82"  y1="100" x2="146" y2="100" stroke="#4f8ef7" stroke-width="1.3" marker-end="url(#ab)"/>
  <line x1="210" y1="44"  x2="210" y2="66"  stroke="#4f8ef7" stroke-width="1.3" marker-end="url(#ab)"/>
  <line x1="338" y1="100" x2="274" y2="100" stroke="#4f8ef7" stroke-width="1.3" marker-end="url(#ab)"/>
  <!-- board → synthesizer -->
  <line x1="210" y1="132" x2="210" y2="151" stroke="#3dd68c" stroke-width="1.5" marker-end="url(#ag)"/>
</svg>`,

  hierarchy: `<svg viewBox="0 0 420 200" xmlns="http://www.w3.org/2000/svg">
  <defs>${mkArrow('ab','#4f8ef7')}${mkArrow('ag','#3dd68c')}${mkArrow('ad','#56647c')}</defs>
  <!-- Editor-in-Chief (top) -->
  <rect x="148" y="10" width="124" height="36" rx="6" fill="#0a1225" stroke="#4f8ef7" stroke-width="2"/>
  <text x="210" y="25" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="9" font-weight="500">EDITOR-IN-CHIEF</text>
  <text x="210" y="37" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">gatekeeper · approves</text>
  <!-- Vertical line down -->
  <line x1="210" y1="46" x2="210" y2="70" stroke="#1c2235" stroke-width="1.5"/>
  <!-- Horizontal bar -->
  <line x1="80" y1="70" x2="340" y2="70" stroke="#1c2235" stroke-width="1.5"/>
  <!-- Reporter 1 -->
  <circle cx="80"  cy="100" r="24" fill="#0a1225" stroke="#56647c" stroke-width="1.3"/>
  <text x="80"  y="97"  text-anchor="middle" fill="#56647c" font-family="monospace" font-size="8">REPORTER</text>
  <text x="80"  y="108" text-anchor="middle" fill="#56647c" font-family="monospace" font-size="7">section 1</text>
  <!-- Reporter 2 -->
  <circle cx="210" cy="100" r="24" fill="#0a1225" stroke="#56647c" stroke-width="1.3"/>
  <text x="210" y="97"  text-anchor="middle" fill="#56647c" font-family="monospace" font-size="8">REPORTER</text>
  <text x="210" y="108" text-anchor="middle" fill="#56647c" font-family="monospace" font-size="7">section 2</text>
  <!-- Reporter 3 -->
  <circle cx="340" cy="100" r="24" fill="#0a1225" stroke="#56647c" stroke-width="1.3"/>
  <text x="340" y="97"  text-anchor="middle" fill="#56647c" font-family="monospace" font-size="8">REPORTER</text>
  <text x="340" y="108" text-anchor="middle" fill="#56647c" font-family="monospace" font-size="7">section 3</text>
  <!-- Vertical connectors to reporters -->
  <line x1="80"  y1="70" x2="80"  y2="76" stroke="#1c2235" stroke-width="1.5" marker-end="url(#ad)"/>
  <line x1="210" y1="70" x2="210" y2="76" stroke="#1c2235" stroke-width="1.5" marker-end="url(#ad)"/>
  <line x1="340" y1="70" x2="340" y2="76" stroke="#1c2235" stroke-width="1.5" marker-end="url(#ad)"/>
  <!-- Fact-checker (collects from reporters, sends to editor) -->
  <rect x="148" y="142" width="124" height="28" rx="5" fill="#0d1a12" stroke="#3dd68c" stroke-width="1.5"/>
  <text x="210" y="154" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="8">FACT-CHECKER</text>
  <text x="210" y="164" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="7">PASS / FAIL each claim</text>
  <!-- Reporters → Fact-checker -->
  <line x1="80"  y1="124" x2="155" y2="145" stroke="#56647c" stroke-width="1.2" marker-end="url(#ad)"/>
  <line x1="210" y1="124" x2="210" y2="140" stroke="#56647c" stroke-width="1.2" marker-end="url(#ad)"/>
  <line x1="340" y1="124" x2="265" y2="145" stroke="#56647c" stroke-width="1.2" marker-end="url(#ad)"/>
  <!-- Fact-checker → Editor (back up, curved) -->
  <path d="M 148 156 Q 60 156 60 28 Q 60 10 147 18" fill="none" stroke="#3dd68c" stroke-width="1.3" stroke-dasharray="4,3" marker-end="url(#ag)"/>
  <text x="38" y="92" fill="#3dd68c" font-family="monospace" font-size="7" opacity=".7" transform="rotate(-90,38,92)">approved draft</text>
</svg>`,

  market: `<svg viewBox="0 0 420 200" xmlns="http://www.w3.org/2000/svg">
  <defs>${mkArrow('ab','#4f8ef7')}${mkArrow('ag','#3dd68c')}${mkArrow('aa','#f5a623')}</defs>
  <!-- Task (center) -->
  <rect x="162" y="78" width="96" height="44" rx="6" fill="#100d08" stroke="#f5a623" stroke-width="2"/>
  <text x="210" y="97"  text-anchor="middle" fill="#f5a623" font-family="monospace" font-size="9" font-weight="500">TASK POOL</text>
  <text x="210" y="109" text-anchor="middle" fill="#f5a623" font-family="monospace" font-size="8">3 open tasks</text>
  <!-- Agent circles (5 around center) -->
  <circle cx="80"  cy="40"  r="22" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.3"/>
  <text x="80"  y="36"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">security</text>
  <text x="80"  y="47"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="7">agent</text>
  <circle cx="340" cy="40"  r="22" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.3"/>
  <text x="340" y="36"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">database</text>
  <text x="340" y="47"  text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="7">agent</text>
  <circle cx="50"  cy="140" r="22" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.3"/>
  <text x="50"  y="136" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">app</text>
  <text x="50"  y="147" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="7">agent</text>
  <circle cx="370" cy="140" r="22" fill="#0a1225" stroke="#4f8ef7" stroke-width="1.3"/>
  <text x="370" y="136" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="8">network</text>
  <text x="370" y="147" text-anchor="middle" fill="#4f8ef7" font-family="monospace" font-size="7">agent</text>
  <circle cx="210" cy="178" r="20" fill="#0a1225" stroke="#56647c" stroke-width="1.3"/>
  <text x="210" y="174" text-anchor="middle" fill="#56647c" font-family="monospace" font-size="7">generalist</text>
  <text x="210" y="184" text-anchor="middle" fill="#56647c" font-family="monospace" font-size="7">last resort</text>
  <!-- Bid arrows (dashed, with labels) -->
  <line x1="100" y1="52" x2="165" y2="90" stroke="#4f8ef7" stroke-width="1.2" stroke-dasharray="3,3" marker-end="url(#ab)"/>
  <text x="118" y="65" fill="#4f8ef7" font-family="monospace" font-size="8" opacity=".7">$50 · 0.9</text>
  <line x1="318" y1="52" x2="255" y2="90" stroke="#4f8ef7" stroke-width="1.2" stroke-dasharray="3,3" marker-end="url(#ab)"/>
  <text x="278" y="65" fill="#4f8ef7" font-family="monospace" font-size="8" opacity=".7">$80 · 0.5</text>
  <line x1="68"  y1="128" x2="165" y2="110" stroke="#4f8ef7" stroke-width="1.2" stroke-dasharray="3,3" marker-end="url(#ab)"/>
  <text x="88"  y="118" fill="#4f8ef7" font-family="monospace" font-size="8" opacity=".7">$40 · 0.9</text>
  <line x1="350" y1="128" x2="258" y2="110" stroke="#4f8ef7" stroke-width="1.2" stroke-dasharray="3,3" marker-end="url(#ab)"/>
  <!-- Winner arrow (solid, bold) -->
  <line x1="100" y1="52" x2="163" y2="90" stroke="#3dd68c" stroke-width="2.5" marker-end="url(#ag)"/>
  <rect x="60" y="15" width="44" height="14" rx="3" fill="#0d1a12" stroke="#3dd68c"/>
  <text x="82" y="26" text-anchor="middle" fill="#3dd68c" font-family="monospace" font-size="8">WINS ✓</text>
  <!-- Gini label -->
  <text x="280" y="185" text-anchor="middle" fill="#56647c" font-family="monospace" font-size="8">Gini coeff: 0.31 · tax: 5%</text>
</svg>`,
};

// ═══════════════════════════════════════════════════════
//  TOPOLOGY DATA  (Page 2)
// ═══════════════════════════════════════════════════════
const TOPOS = [
  {
    id:"interrupt", step:1, icon:"⚡", name:"Interrupt-driven", role:"ER Triage",
    tagline:"Priority preemption. Urgency overrides in-progress work.",
    contract:"Work items carry numeric priorities. The queue is ordered by urgency, not arrival time. A high-priority item preempts whatever is running; the preempted context is saved and resumed after.",
    primitive:"InterruptQueue with 2-second debounce (prevents alert storms from thrashing the system). SavedContext stores the environment state so paused work can be safely resumed without data loss.",
    weakness:"Cannot discover new solutions — only route existing work. Fails when priorities are ambiguous. Context thrashing under sustained burst load.",
    why:"The P1 alert had to displace everything else immediately. An incident commander and a resolver needed to be dispatched with priority ordering guaranteed. No other topology provides this."
  },
  {
    id:"swarm", step:2, icon:"🐜", name:"Swarm / Stigmergy", role:"Log Reconnaissance",
    tagline:"No messages. Agents leave pheromone trails; density triggers analysis.",
    contract:"Agents do not communicate directly. Instead they annotate a shared environment — 'pheromone trails' on suspicious log segments. When trail density exceeds a threshold, analyst agents activate and synthesise.",
    primitive:"Pheromone decay (15%/tick) prevents old signals from dominating. SCOUT_BATCH_SIZE=5 controls parallelism. The environment, not any agent, is the coordination medium.",
    weakness:"Cannot handle tasks that require sequential reasoning or direct negotiation. Emergent coordination is unreliable for low-data problems. Difficult to explain decisions after the fact.",
    why:"The log sea contains thousands of entries — no single agent can hold it all. Scouts fan out independently, mark anomalies, and the analyst follows density. It's the only topology that scales to this."
  },
  {
    id:"adversarial", step:3, icon:"⚖️", name:"Adversarial", role:"Remediation Debate",
    tagline:"Prosecution vs defence, never directly. Judge scores both sides before ruling.",
    contract:"Prosecution and defence are incentivised to defeat each other, not to agree. They submit arguments to the judge. The judge must call render_verdict — a structured scoring tool — before issuing any ruling.",
    primitive:"render_verdict tool forces side-by-side scoring (prosecution_strength, defense_strength, key points) before the verdict. Prevents recency bias. No direct channel between prosecution and defence.",
    weakness:"Expensive. Slow. Produces gridlock when both sides are equally strong. Not suitable for time-critical decisions or for problems with obvious correct answers.",
    why:"The proposed rollback could hide the root cause or fix it; the debate is genuinely contested. Blind agreement here is dangerous. The adversarial structure forces the judge to weigh both risks explicitly."
  },
  {
    id:"master-apprentice", step:4, icon:"🎓", name:"Master–Apprentice", role:"Write the Fix",
    tagline:"Apprentice rewrites its own system prompt. Rules accumulate within the run.",
    contract:"The master reviews the apprentice's output and emits ADD_RULE: and REMOVE_RULE: directives. The apprentice parses these, updates its own system prompt, restates the rules (UNDERSTOOD:), then attempts the task again.",
    primitive:"PromptEvolutionState: a mutable list of LearnedRule objects. parse_master_feedback() and parse_restatement() drive the evolution. After 15 rules, the prompt is compressed to prevent bloat.",
    weakness:"Rules from early iterations may conflict with later ones. The apprentice can learn wrong lessons. Prompt compression is lossy. Does not persist across different runs.",
    why:"Writing a correct connection pool fix requires understanding non-obvious constraints (timeout ordering, pool boundary tests). The apprentice needs to learn these rules, not just retry with the same prompt."
  },
  {
    id:"blackboard", step:5, icon:"🔬", name:"Blackboard", role:"Root Cause Synthesis",
    tagline:"No leader. Shared append-only state. Agents react to what others post.",
    contract:"Knowledge-source (KS) agents post findings to an append-only board. No agent coordinates the others. A synthesiser activates when the board converges — when contributions from a required set of domains are present.",
    primitive:"Convergence threshold: synthesis fires only when all required domains (timeline, performance, security, dependency) have posted. The board is append-only — no agent can retract another's finding.",
    weakness:"Convergence can stall if one domain's KS agent fails or hallucinates. No leader means no one is responsible for incomplete boards. Difficult to parallelize effectively on small problems.",
    why:"Root cause lives across four independent domains (timeline, performance, security, dependency chain). These experts should not be forced into a serial chain. Let them post independently and synthesise when complete."
  },
  {
    id:"hierarchy", step:6, icon:"📰", name:"Hierarchy", role:"Incident Report",
    tagline:"Strict top-down editorial chain. Single gatekeeper. Vertical communication only.",
    contract:"The editor delegates section assignments to reporters. Each reporter submits a draft. A fact-checker validates claims against source documents. The editor approves the final report. No horizontal communication.",
    primitive:"Single approval gate at the top. Kill-fee threshold (max revision rounds) prevents infinite loops. Fact-checker is restricted to structured output — never free prose — to prevent hallucinated verification.",
    weakness:"Editor bottleneck under high load. Vertical communication only means reporters cannot coordinate on cross-cutting concerns. A bad editor degrades the entire output.",
    why:"The incident report will be read by customers. It requires a strict quality bar, a clear approval authority, and a fact-check pass. No other topology gives you a named gatekeeper with veto power."
  },
  {
    id:"market", step:7, icon:"🏪", name:"Market / Auction", role:"Ticket Routing",
    tagline:"Agents bid virtual currency. The auction discovers the best specialist.",
    contract:"Each follow-up task is auctioned. Agents bid an amount of virtual currency and a confidence score. The auction scores bids as confidence × (base_value / (amount + base_value)), favouring high-confidence low-cost specialists.",
    primitive:"TAX_RATE=5% per round prevents monopoly. MIN_BID_CONFIDENCE=0.3 filters low-quality bids. Gini coefficient monitoring detects and penalises concentration of tasks in a single agent.",
    weakness:"Requires well-calibrated agents (confidence must be honest). Vulnerable to kamikaze bidding. Fails when all agents are generalists and capability signals are noisy.",
    why:"The follow-up tickets span different domains (security alert, DB validation, load test). Agent capability is uncertain. An auction lets agents self-select by expertise — the market discovers the right routing."
  },
];

// ═══════════════════════════════════════════════════════
//  NAVIGATION
// ═══════════════════════════════════════════════════════
function navigate(pageId) {
  document.querySelectorAll('.page').forEach(p => { p.classList.remove('active'); p.classList.add('hidden'); });
  document.querySelectorAll('.nav-link').forEach(b => b.classList.remove('active'));
  const pg = document.getElementById('page-' + pageId);
  if (pg) { pg.classList.remove('hidden'); pg.classList.add('active'); }
  const btn = document.querySelector(`.nav-link[data-page="${pageId}"]`);
  if (btn) btn.classList.add('active');
  window.scrollTo(0, 0);
  if (pageId === 'topologies' && !document.querySelector('.tps-item')) initTopologiesPage();
}

// ═══════════════════════════════════════════════════════
//  PAGE 1 — TIMELINE
// ═══════════════════════════════════════════════════════
function initCompanyPage() {
  const feed = document.getElementById('tl-feed');
  TIMELINE.forEach((ev, i) => {
    const entry = document.createElement('div');
    entry.className = 'tl-entry';
    entry.innerHTML = `
      <div class="tl-ts mono">${ev.ts}</div>
      <div class="tl-node ${ev.cls}${ev.flash ? ' flash' : ''}"></div>
      <div class="tl-body">
        <div class="tl-evt-row">
          <span class="tl-evt">${esc(ev.evt)}</span>
          <span class="tl-svc">${esc(ev.svc)}</span>
        </div>
        <div class="tl-detail">${esc(ev.detail)}</div>
      </div>`;
    feed.appendChild(entry);
    setTimeout(() => entry.classList.add('vis'), 80 + i * 120);
  });
}

// ═══════════════════════════════════════════════════════
//  PAGE 2 — TOPOLOGY EXPLORER
// ═══════════════════════════════════════════════════════
let _activeTopoIdx = 0;

function initTopologiesPage() {
  const sel = document.getElementById('tp-selector');
  TOPOS.forEach((t, i) => {
    const btn = document.createElement('button');
    btn.className = 'tps-item' + (i === 0 ? ' active' : '');
    btn.dataset.idx = i;
    btn.innerHTML = `
      <span class="tps-step">0${t.step}</span>
      <span class="tps-icon">${t.icon}</span>
      <span class="tps-texts">
        <div class="tps-name">${esc(t.name)}</div>
        <div class="tps-role">${esc(t.role)}</div>
      </span>`;
    btn.onclick = () => selectTopo(i);
    sel.appendChild(btn);
  });
  renderTopoDetail(0);
}

function selectTopo(idx) {
  _activeTopoIdx = idx;
  document.querySelectorAll('.tps-item').forEach((b, i) => b.classList.toggle('active', i === idx));
  renderTopoDetail(idx);
}

function renderTopoDetail(idx) {
  const t = TOPOS[idx];
  const detail = document.getElementById('tp-detail');
  detail.style.animation = 'none';
  void detail.offsetWidth;
  detail.style.animation = 'pgIn .2s ease';
  detail.innerHTML = `
    <div class="tpd-meta">
      <div class="tpd-step">Step ${t.step} of 7 in this incident</div>
      <div class="tpd-name">${esc(t.icon)} ${esc(t.name)}</div>
      <div class="tpd-tagline">${esc(t.tagline)}</div>
    </div>
    <div class="tpd-diagram">${SVGS[t.id] || ''}</div>
    <div class="tpd-grid">
      <div class="tpd-box">
        <div class="tpd-box-lbl">Coordination contract</div>
        <div class="tpd-box-txt">${esc(t.contract)}</div>
      </div>
      <div class="tpd-box">
        <div class="tpd-box-lbl">Unique primitive</div>
        <div class="tpd-box-txt">${esc(t.primitive)}</div>
      </div>
      <div class="tpd-box">
        <div class="tpd-box-lbl">What it's terrible at</div>
        <div class="tpd-box-txt">${esc(t.weakness)}</div>
      </div>
    </div>
    <div class="tpd-why">
      <div class="tpd-why-lbl">Why this topology — why here</div>
      <div class="tpd-why-txt">${esc(t.why)}</div>
    </div>`;
}

// ═══════════════════════════════════════════════════════
//  PAGE 3 — RUN / SSE CLIENT
// ═══════════════════════════════════════════════════════
const TOPO_META = {
  "interrupt":         { icon:"⚡", pattern:"Interrupt-driven",   why:"Priority preemption — urgency overrides in-progress work." },
  "swarm":             { icon:"🐜", pattern:"Swarm / Stigmergy",   why:"Agents annotate the environment; no direct messages between them." },
  "adversarial":       { icon:"⚖️",  pattern:"Adversarial",        why:"Prosecution and defence argue to a judge — never to each other." },
  "master-apprentice": { icon:"🎓", pattern:"Master–Apprentice",   why:"The apprentice rewrites its own system prompt based on feedback." },
  "blackboard":        { icon:"🔬", pattern:"Blackboard",          why:"No leader — agents post findings; synthesis fires on convergence." },
  "hierarchy":         { icon:"📰", pattern:"Hierarchy",           why:"Strict editorial chain — one gatekeeper, top-down delegation only." },
  "market":            { icon:"🏪", pattern:"Market / Auction",    why:"Specialist agents bid for tasks; the auction discovers the best match." },
};
const ROLE_CLASS = { prosecution:"fm-prosecution", defense:"fm-defense", judge:"fm-judge", editor:"fm-editor", master:"fm-master", apprentice:"fm-apprentice", blackboard:"fm-blackboard" };

let _sse = null, _t0 = null, _timer = null;
let _incidents = [];

async function loadIncidents() {
  try {
    const res = await fetch('/api/incidents');
    _incidents = await res.json();
    const sel = document.getElementById('incident-select');
    sel.innerHTML = '';
    _incidents.forEach(inc => {
      const opt = document.createElement('option');
      opt.value = inc.id;
      opt.textContent = `[${inc.severity.toUpperCase()}] ${inc.title}`;
      sel.appendChild(opt);
    });
    onIncidentChange();
  } catch(e) { console.error('Failed to load incidents', e); }
}

function onIncidentChange() {
  const id = document.getElementById('incident-select').value;
  const inc = _incidents.find(i => i.id === id);
  if (!inc) return;
  const bar = document.getElementById('inc-hint-bar');
  bar.classList.remove('hidden');
  const sevEl = document.getElementById('ihb-sev');
  sevEl.textContent = inc.severity.toUpperCase();
  sevEl.className = `ihb-sev ${inc.severity.toLowerCase()}`;
  document.getElementById('ihb-title').textContent = inc.title;
  document.getElementById('ihb-status').textContent = inc.status;
}

function startRun() {
  if (_sse) { _sse.close(); _sse = null; }
  const incId = document.getElementById('incident-select').value;
  if (!incId) return;
  document.getElementById('topology-grid').innerHTML = '';
  document.getElementById('run-idle').style.display = 'none';
  document.getElementById('cost-bar').classList.remove('hidden');
  document.getElementById('incident-banner').classList.add('hidden');
  document.getElementById('run-btn').disabled = true;
  _t0 = Date.now();
  _timer = setInterval(() => {
    document.getElementById('total-time').textContent = `${((Date.now()-_t0)/1000).toFixed(1)}s`;
  }, 100);
  _sse = new EventSource(`/api/stream/${encodeURIComponent(incId)}`);
  _sse.onmessage = e => {
    let ev; try { ev = JSON.parse(e.data); } catch { return; }
    switch(ev.type) {
      case 'run:start':         onRunStart(ev); break;
      case 'topology:pending':  onPending(ev);  break;
      case 'topology:start':    onStart(ev);    break;
      case 'message':           onMsg(ev);      break;
      case 'topology:complete': onComplete(ev); break;
      case 'topology:error':    onError(ev);    break;
      case 'run:complete':      onRunDone(ev);  break;
    }
  };
  _sse.onerror = () => {
    if (_sse && _sse.readyState === EventSource.CLOSED) {
      setStatus('Closed', 'failed');
      document.getElementById('run-btn').disabled = false;
      clearInterval(_timer);
    }
  };
}

function onRunStart(ev) {
  const b = document.getElementById('incident-banner');
  b.classList.remove('hidden');
  const sevEl = document.getElementById('banner-severity');
  sevEl.textContent = (ev.incident_severity||'').toUpperCase();
  sevEl.className = `ib-sev sev-${(ev.incident_severity||'p3').toLowerCase()}`;
  document.getElementById('banner-title').textContent = ev.incident_title || ev.incident_id;
  document.getElementById('banner-id').textContent = ev.incident_id;
  document.getElementById('run-id-display').textContent = ev.run_id || '—';
  setStatus('Running…', 'running');
}

function onPending(ev) {
  const m = TOPO_META[ev.topology] || { icon:'◈', pattern:ev.topology, why:'' };
  const card = document.createElement('div');
  card.className = 'topo-card state-pending';
  card.dataset.topology = ev.topology;
  card.innerHTML = `
    <div class="card-head">
      <div class="card-head-l">
        <div class="card-title-row">
          <span class="card-ico">${m.icon}</span>
          <span class="card-name">${esc(ev.label)}</span>
          <span class="card-step">step ${TOPOS.findIndex(t=>t.id===ev.topology)+1}/7</span>
        </div>
        <div class="card-pattern">${esc(m.pattern)}</div>
      </div>
      <span class="card-badge cb-pending">Pending</span>
    </div>
    <div class="card-why">${esc(m.why)}</div>`;
  document.getElementById('topology-grid').appendChild(card);
}

function onStart(ev) {
  const card = getCard(ev.topology);
  if (!card) return;
  card.className = 'topo-card state-active';
  setBadge(card, 'cb-active', 'Active');
  rmEl(card, '.card-spinner');
  const s = document.createElement('div');
  s.className = 'card-spinner';
  s.innerHTML = `<div class="spinner-ring"></div><span>Processing…</span>`;
  card.appendChild(s);
}

function onMsg(ev) {
  const card = getCard(ev.topology);
  if (!card) return;
  let feed = card.querySelector('.card-feed');
  if (!feed) {
    feed = document.createElement('div');
    feed.className = 'card-feed';
    const sp = card.querySelector('.card-spinner');
    sp ? card.insertBefore(feed, sp) : card.appendChild(feed);
  }
  const rc = ROLE_CLASS[ev.sender] || '';
  const div = document.createElement('div');
  div.className = `feed-msg ${rc}`;
  div.innerHTML = `
    <div class="feed-meta">
      <span class="feed-from">${esc(ev.sender)}</span>
      ${ev.recipient && ev.recipient !== '—' ? `<span class="feed-arr">→</span><span class="feed-to">${esc(ev.recipient)}</span>` : ''}
    </div>
    <div class="feed-text">${esc(ev.text)}</div>`;
  feed.appendChild(div);
  feed.scrollTop = feed.scrollHeight;
}

function onComplete(ev) {
  const card = getCard(ev.topology);
  if (!card) return;
  card.className = 'topo-card state-complete';
  setBadge(card, 'cb-complete', 'Done ✓');
  rmEl(card, '.card-spinner');
  if (ev.output) {
    const p = document.createElement('div');
    p.className = 'card-output';
    p.innerHTML = `<div class="out-lbl">Output</div><div class="out-txt">${esc(ev.output)}</div>`;
    card.appendChild(p);
  }
  const m = document.createElement('div');
  m.className = 'card-metrics';
  m.innerHTML = `
    <div class="cmet"><span class="cmet-l">Cost</span><span class="cmet-v">$${(ev.cost_usd||0).toFixed(4)}</span></div>
    <div class="cmet"><span class="cmet-l">Tokens</span><span class="cmet-v">${fmt(ev.tokens)}</span></div>
    <div class="cmet"><span class="cmet-l">Time</span><span class="cmet-v">${(ev.wall_time_s||0).toFixed(1)}s</span></div>
    ${extraMets(ev.metrics)}`;
  card.appendChild(m);
}

function onError(ev) {
  const card = getCard(ev.topology);
  if (!card) return;
  card.className = 'topo-card state-error';
  setBadge(card, 'cb-error', 'Error');
  rmEl(card, '.card-spinner');
  const p = document.createElement('div');
  p.className = 'card-err';
  p.innerHTML = `<div class="err-txt">${esc(ev.error)}</div>`;
  card.appendChild(p);
}

function onRunDone(ev) {
  clearInterval(_timer);
  _sse.close(); _sse = null;
  document.getElementById('run-btn').disabled = false;
  document.getElementById('total-cost').textContent   = `$${(ev.total_cost_usd||0).toFixed(4)}`;
  document.getElementById('total-tokens').textContent = fmt(ev.total_tokens);
  document.getElementById('total-time').textContent   = `${(ev.wall_time_s||0).toFixed(1)}s`;
  setStatus('Complete ✓', 'done');
}

// ── helpers ────────────────────────────────────────────
function getCard(id) { return document.querySelector(`.topo-card[data-topology="${CSS.escape(id)}"]`); }
function setBadge(card, cls, txt) { const b = card.querySelector('.card-badge'); if(b){b.className=`card-badge ${cls}`;b.textContent=txt;} }
function rmEl(card, sel) { const e = card.querySelector(sel); if(e) e.remove(); }
function setStatus(txt, cls) { const e = document.getElementById('run-status'); e.textContent=txt; e.className=`cstatus ${cls}`; }
function extraMets(m) {
  if (!m || typeof m !== 'object') return '';
  return Object.keys(m).slice(0,3).map(k=>`<div class="cmet"><span class="cmet-l">${esc(k.replace(/_/g,' '))}</span><span class="cmet-v">${esc(String(m[k]))}</span></div>`).join('');
}
function esc(s) { return String(s??'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
function fmt(n) { return Number(n??0).toLocaleString(); }

// ═══════════════════════════════════════════════════════
//  INIT
// ═══════════════════════════════════════════════════════
document.addEventListener('DOMContentLoaded', () => {
  initCompanyPage();
  loadIncidents();
});
