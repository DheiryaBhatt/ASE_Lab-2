# Task 1 – Short-term memory: Plan & Entscheidungen

Laufendes Entscheidungslog. Jede Entscheidung bekommt Datum, Begründung und Status.
Beobachtungen und Messwerte stehen in [results.md](results.md), nicht hier.

## Auftrag (aus dem Lab-Sheet, 18 Punkte)

- **Suite:** `explore` (7 Fragen), simuliertes Kontextfenster von 8.000 Tokens (`--context-limit`, Default für explore).
- **Bauen:** vier austauschbare Context Policies im selben Agenten, ohne den Loop anzufassen:
  - **P0** full replay (Baseline, vorhanden)
  - **P1** sliding window: System, Task und die letzten k Steps; klar sagen, was wegfällt
  - **P2** observation shaping: alle Steps behalten, Tool-Outputs schrumpfen (strukturiert, Caps, keine doppelten Dateiinhalte)
  - **P3** compaction: oberhalb einer Token-Schwelle schreibt das Modell eine Summary (State, Next Steps, Learnings), alles davor fällt weg, kombiniert mit einem dateibasierten Scratchpad, das nach der Compaction wieder gelesen wird
- **Budget-Breakdown:** Tokens pro Call aufgeteilt nach System-Prompt, Tool-Schemas, Scratchpad/Notes, Observations und History.
- **Messen:** alle 7 Fragen, ≥ 3 Runs pro Policy: Success Rate, Prompt- und Completion-Tokens getrennt, Peak Context, Steps, Wall-Clock, pass@1, pass@3, Budget-Breakdown am Anfang und Ende einer langen Trajektorie.
- **Analysieren:**
  1. Ein Compaction-Event: drei konkrete Fakten, die danach weg sind. Hat der Agent sie gebraucht? Wie haben wir das festgestellt?
  2. Wann schlägt P2 P3, und warum? Gibt es eine Frage, bei der P1 gewinnt?
  3. Lecture-5-These: „bessere Kuration ist billiger *und* besser, kein Trade-off“. Stützen unsere Daten das?
- **Punkte:** 7 Implementierung · 5 Messungen · 4 Analyse · 2 README zur Reproduktion.
- **Video (~2:30):** die vier Policies in einem Diagramm, ein Compaction-Beispiel mit Verlust, Ergebnistabelle und Budget-Breakdown.

## Ausgangslage (Stand 2026-12-10)

- Am 07.12. gab es bereits eine komplette Task-1-Auswertung (`results/task1_final_20261207_*`, 4 Policies × 7 Fragen × 3 Runs, luna).
- **Der Quellcode dazu existiert nicht mehr.** In `task1_short_term/` liegen nur `__pycache__/*.pyc` (policies, improved, runtime, report, analyze_final, Tests). Nichts davon ist in git.
- Die alten Läufe nutzten einen **eigenen Loop** `budget_aware_react` (siehe Log-Pfade). Das Sheet verlangt Policies „without touching the loop“, deshalb ist das für die Abgabe problematisch.
- Deadline: **Sa, 12.12., 23:59**. Uns bleiben gut zwei Tage.

## Entscheidungen

| # | Datum | Entscheidung | Begründung | Status |
|---|---|---|---|---|
| D1 | 2026-12-10 | Alte Ergebnisse und Logs vom 07.12. in den Papierkorb, Task 1 komplett neu bauen und neu messen | Code fehlte, eigener Loop → nicht abgebbar | **entschieden** (Tobias) |
| D2 | 2026-12-10 | Standard-Loop `react` bleibt unverändert, nur `ContextPolicy`-Subklassen; `tools.py` unverändert | Sheet-Vorgabe; Vergleichbarkeit zur Baseline | **umgesetzt** |
| D3 | 2026-12-10 | Code in `task1_short_term/policies.py`, Registrierung in `POLICIES`, Laden mit `--extra-modules` | Vorgabe aus `mini_agent/README.md` | **umgesetzt** |
| D4 | 2026-12-10 | P1 `keep_last=3` Steps (Option `keep_last`). Verworfen werden ganze Steps: die Assistant-Message samt allen Tool-Ergebnissen. Die History selbst bleibt unverändert, nur der Request wird gefiltert. Dazu kommt eine einzeilige Notiz, welche Steps fehlen | Kein Schnitt zwischen Tool-Call und Ergebnis; Wert nach dem Pilot ggf. anpassen | **umgesetzt**, k vorläufig |
| D5 | 2026-12-10 | P2: Tool-Outputs strukturiert statt Roh-JSON (list_files nach Ordner gruppiert, Suchtreffer nach Datei, run_command = Exit-Code + Ende der Ausgabe). Wiederholte `read_file` desselben Bereichs → Verweis auf den neueren Read. Caps: Steps der letzten 2 Runden 3.000 Zeichen, ältere 1.000. Notes nie kürzen | Sheet: „structured, caps, no duplicated file content“; nur Kopien, die History bleibt intakt | **umgesetzt**, Caps vorläufig |
| D6 | 2026-12-10 | P3: Schwelle 6.000 Tokens (ganzer Request inkl. Schemas). Summary mit `STATE / FACTS / NEXT STEPS / LEARNINGS`; fehlt ein Pflichtfeld, gibt es eine deterministische Fallback-Summary. Alles vor der Summary wird dauerhaft gelöscht (`messages[:]`). Die Summary wird zusätzlich ins Notes-File gehängt. Der Agent wird zu Beginn angewiesen, Funde mit `notes_write` zu sichern, und nach der Compaction, `notes_read` aufzurufen | Die Compaction läuft vor dem Limit-Check, also darf die Schwelle nah am Limit liegen. FACTS ergänzt, weil Explore-Antworten aus konkreten Namen bestehen | **umgesetzt** |
| D7 | 2026-12-10 | Finale Messung: luna, `--runs 3`, `--cache-mode off`, je Policy eigenes `--run-dir` → `task1_short_term/run_final.sh` | Sheet: ≥ 3 Runs; Cache verfälscht sonst die Messung | **vorbereitet** |
| D8 | 2026-12-10 | Budget-Breakdown aus `llm.jsonl`: system, tool_schemas, task, memory, notes/scratchpad (Summary, Policy-Notiz, Ergebnisse von notes_read/notes_write), observations, history (Assistant-Messages). Für die längste Trajektorie jeder Policy, alle Calls inkl. `refused` → `report.py` | Sheet-Kategorien; kommt ausschließlich aus den Logs | **umgesetzt** |
| D9 | – | Wer im Team macht was (Implementierung, Runs, Analyse, Videoteil) | – | offen |
| D11 | 2026-12-10 | P2 bleibt wie im Pilot (recent 2 Steps / 3.000 Zeichen, älter 1.000 Zeichen) | Ein Tuning auf Basis eines 1-Run-Piloten wäre Overfitting auf Rauschen. Der Effekt (Caps entfernen Information → neu lesen → mehr Steps und Tokens) ist selbst ein Befund für die Frage „P2 vs. P3“ | **entschieden** (Tobias hat die Wahl an Claude delegiert) |
| D10 | 2026-12-10 | `.gitignore`: Ausnahmen für `task1_short_term/{logs,results}/` und `task2_long_term/{logs,results}/`; die Workspace-Kopien in den Run-Verzeichnissen bleiben ignoriert | Team teilt über git; Abgabe-ZIP braucht die Logs, aber nicht 100 MB lumen-Kopien | **umgesetzt** |

## Arbeitsschritte

- [x] D1 klären
- [x] Seams lesen: `mini_agent/policies.py`, `agent.py`, `tools.py` (Notes-Tool, Observation-Format)
- [x] P1–P3 implementieren, mit `--model fake` getestet (P0 erreicht `context_limit`, P1–P3 nicht)
- [x] Pilot: luna, 1 Run × 7 Fragen, Cache an
- [x] Finale Runs: 4 × 7 × 3, Cache aus (`run_final.sh`, 2026-12-10)
- [x] Auswertungsskript: Tabelle, pass@1/pass@3, Budget-Breakdown (Anfang/Ende), Compaction-Event im Log
- [x] Analysefragen in `results.md` beantwortet
- [x] Logs direkt in `task1_short_term/logs/`, Tabellen in `task1_short_term/results/`
- [x] Reproduktionsbefehle ins Haupt-README
- [x] Diagramm der vier Policies fürs Video (`results/policies_diagram.svg`)
