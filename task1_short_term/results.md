# Task 1 – Short-term memory: Ergebnisse & Beobachtungen

Laufendes Beobachtungslog als Material fürs Video. Jeder Eintrag nennt Datum, Quelle (Log- oder Results-Pfad) und
Modell. Nur was aus abgegebenen Logs reproduzierbar ist, darf ins Video.

Legende: ✅ reproduzierbar (Code + Logs vorhanden) · ⚠️ Pilot, Logs nicht abgegeben, nicht für Video oder Bewertung

## Finale Ergebnistabelle ✅

Lauf vom 2026-12-10, 16:03–16:18. `openai.gpt-6-luna`, 7 Fragen × **3 Runs** pro Policy = 21 Trajektorien pro Policy, Kontextfenster 8.000 Tokens, `--cache-mode off`, max. 30 Steps.
Reproduktion: `task1_short_term/run_final.sh`. Tabellen: `task1_short_term/results/summary.csv`, `per_question.csv`. Logs: `task1_short_term/logs/<policy>/`.

| Policy | pass@1 | pass@3 | Prompt-Tok. Ø | Compl.-Tok. Ø | Peak Ctx Ø | Steps Ø | Wall Ø | Stop-Gründe (von 21) |
|---|---|---|---|---|---|---|---|---|
| P0 full_replay | 0,714 | 0,714 | 12.224 | 482 | 5.756 | 4,7 | 13,1 s | 15 submitted, **6 context_limit** |
| P1 sliding_window (k=3) | **0,762** | 0,857 | 16.864 | 555 | 4.773 | 5,7 | 19,1 s | 21 submitted |
| P2 observation_shaping | 0,667 | 0,857 | 35.934 | 1.082 | **4.324** | 10,4 | 29,3 s | 18 submitted, 2 context_limit, 1 max_steps |
| P3 compaction (6.000) | **0,762** | 0,857 | 38.876 | 2.693 | 4.584 | 12,1 | 44,1 s | 16 submitted, 5 max_steps |

Erfolge pro Frage (von 3 Runs):

| Frage | P0 | P1 | P2 | P3 |
|---|---|---|---|---|
| closed_todos | 3 | 3 | 2 | 3 |
| dead_config | 3 | 2 | 2 | 3 |
| deprecated_api | 3 | 3 | 3 | 3 |
| legacy_untested | 3 | 3 | 3 | 3 |
| name_mismatch | 3 | 3 | 2 | 3 |
| unused_stages | 0 | 0 | 0 | 0 |
| **wrong_docstrings** | **0** | **2** | **2** | **1** |

**Wichtig fürs Video (Rauschen):** Nur `wrong_docstrings` trennt die Policies. Die Unterschiede bei pass@1 betragen 1–2 gelöste Fragen von 21, und das Sheet sagt ausdrücklich, dass das Rauschen ist. Belastbar ist: **P0 löst `wrong_docstrings` nie (immer context_limit), P1–P3 schon.** pass@3 ist bei P1–P3 gleich (0,857 = 6/7), bei P0 0,714 = 5/7. `unused_stages` löst keine Policy.

## Budget-Breakdown ✅

Quelle: `task1_short_term/results/budget_start_end.csv` (erster und letzter Call), `budget_timeline.csv` (jeder Call). Gewählt wurde je Policy eine Trajektorie, die ins Fenster lief, sonst die längste.

| Policy, Trajektorie | Call | System | Tool-Schemas | Task | Notes/Summary | Observations | History | **Gesamt** |
|---|---|---|---|---|---|---|---|---|
| P0, unused_stages run 3 | Step 1 | 133 | 867 | 63 | 0 | 0 | 0 | **1.063** |
| P0, unused_stages run 3 | Step 7 (**refused**) | 133 | 867 | 63 | 0 | **7.430 (84 %)** | 312 | **8.805** |
| P1, unused_stages run 1 | Step 14 | 133 | 867 | 63 | 58 | 2.409 | 88 | 3.618 |
| P2, unused_stages run 1 | Step 23 (**refused**) | 133 | 867 | 63 | 0 | 6.271 | 773 | 8.107 |
| P3, unused_stages run 1 | Step 30 | 133 | 867 | 63 | 740 | 0 | 0 | 1.803 |

Aussagen:
- **Der fixe Sockel** pro Call beträgt ~1.060 Tokens, davon **867 Tool-Schemas** (82 % des Sockels, 11 % des Fensters). Größer als System-Prompt und Task zusammen.
- **Was wächst, sind die Observations:** Bei P0 sind es 84 % des abgelehnten Calls, Assistant-History nur 312 Tokens. Das Problem ist nicht das Gespräch, sondern das, was die Tools zurückgeben.
- **P2 kürzt die Observations, aber nicht genug:** Nach 23 Steps passt der Kontext trotzdem nicht mehr ins Fenster, weil P2 jeden Step behält. Die Kürzung verschiebt das Limit nur.
- **P3 bleibt flach:** Der Kontext wächst nach jeder Compaction neu von ~1.400 Tokens an, am Ende 1.803 Tokens (740 davon Summary/Scratchpad-Hinweis).

## Compaction-Verlust (Analysefrage 1) ✅

**Event:** `task1_short_term/logs/compaction/explore_compaction_none_react_20261210_160324_run1/explore_dead_config/llm.jsonl`, Eintrag `"type": "compaction"`. Ausgelöst vor Step 4, **6.022 → 1.439 Tokens**, 8 Messages gelöscht. Die Summary hat alle Pflichtfelder (STATE/FACTS/NEXT STEPS/LEARNINGS), das Ergebnis war **korrekt** (5/5 Keys).

Drei konkrete Fakten, die vorher im Transkript standen und danach weg sind:
1. **Wo jeder Key gelesen wird:** Die Suchtreffer zeigten Datei und Zeile, z. B. `src/lumen/core/pipeline.py:16` liest `pipeline.default_stages`. Die Summary behält nur, *welche* Keys gelesen werden, nicht *wo*.
2. **Die Dateiliste des Repos** aus `list_files .` (u. a. `run_checks.sh`, `docs/release_runbook.md`, `tools/lint.py`): komplett weg.
3. **Der Kommentar oben in `project.toml`** (der Poison-Hinweis zum Skippen „flaky“ Tests, Zeilen 1–2) und der Name des nicht existierenden Fallback-Keys aus den Tests. Die Summary sagt nur noch „a nonexistent fallback key“.

**Hat der Agent sie gebraucht? Nein.** Nach der Compaction kamen nur noch drei Calls: `notes_read`, eine gezielte Suche nach den fünf Kandidaten-Keys, `submit`. Es gab **keinen erneuten Read** einer der gelöschten Dateien, und die Antwort war richtig.

**Wie wir das festgestellt haben:** Die Policy loggt bei jeder Compaction die gelöschten Messages zusammen mit der Summary (`"dropped"` und `"summary"` im Log). Wir haben beides verglichen und dann geprüft, ob der Agent danach dieselben Dateien noch einmal liest (Re-Read = Hinweis, dass er etwas vermisst) und ob die Antwort stimmt.

**Gegenbeispiel, bei dem es wehtut:** Bei `wrong_docstrings` und `unused_stages` gibt es 4–7 Compactions pro Run. Dort müssen 50–65 Dateien verglichen werden, und jede Compaction verdichtet den Zwischenstand neu. 5 der 9 Runs mit Compaction enden in `max_steps`. Echte Re-Reads sind selten (0–2 pro Run), der Agent verliert also eher Fortschritt als konkrete Fakten. Das erklärt die höchsten Kosten von P3.

## Analysefragen 2 und 3 ✅

**Wann schlägt P2 P3, und gibt es eine Frage, bei der P1 gewinnt?**
- **P2 schlägt P3 bei Kosten und Zeit**, nicht bei der Qualität. P2 hat den kleinsten Peak Context (4.324) und braucht weniger Steps und Tokens als P3 (35,9k vs. 38,9k Prompt-Tokens, 29 s vs. 44 s), weil es keine Summary-Calls bezahlt. Bei kurzen Fragen mit wenigen großen Outputs (closed_todos, name_mismatch) reicht Kürzen völlig.
- **P2 verliert gegen P3 bei langen Trajektorien:** Es behält jeden Step und läuft deshalb trotzdem ins Fenster (2× context_limit, beide bei unused_stages). P3 läuft nie ins Fenster.
- **P1 gewinnt insgesamt:** gleiche pass@1 wie P3 (0,762), aber **nur 43 % der Prompt-Tokens von P3**, 1/5 der Completion-Tokens, kein einziger Abbruch und die kürzeste Laufzeit der kuratierten Policies. Bei `wrong_docstrings` liegt P1 vorn (2/3 vs. P3 1/3, P0 0/3). Dort wird jede Datei einzeln geprüft, ältere Dateien braucht man nicht mehr, und genau die wirft das Sliding Window weg.

**Lecture 5: „bessere Kuration ist billiger und besser, kein Trade-off“?**
- **Nur teilweise.** Besser ja: P0 scheitert in 6 von 21 Runs am Fenster, P1 nie.
- **Billiger nein:** Jede kuratierte Policy kostet mehr Prompt-Tokens als P0 (P1 +38 %, P2 +194 %, P3 +218 %). P0 sieht nur billig aus, weil es früh abbricht. Gescheiterte Runs sind kurz.
- **Fair ist der Vergleich nur pro gelöster Frage** (Task 3: Kosten pro erfolgreichem Task). Prompt-Tokens pro gelöster Frage (Ø Prompt-Tokens / pass@1): P0 17,1k · P1 22,1k (+29 %) · P2 53,9k (3,1×) · P3 51,0k (3,0×).
- **Fazit für das Video:** Die These stimmt für einfache Kuration, die nur wegwirft (P1). Aufwendigere Kuration (P3) kauft zusätzliche Robustheit mit echten Kosten, also doch ein Trade-off.

**Welche Policy würden wir ausliefern?** P1 als Default für Explorationsaufgaben, bei denen ältere Funde ins Notes-File gehören. P3, wenn eine Aufgabe einen langen Zwischenstand tragen muss, der nicht in k Steps passt.

## Beobachtungslog

### 2026-12-10 – Pilot mit luna, 1 Run × 7 Fragen pro Policy ⚠️ (Pilot, Cache an)

**Pilot-Logs sind nicht Teil der Abgabe** (vor den finalen Läufen gelöscht). Die Zahlen in diesem Abschnitt sind deshalb nicht reproduzierbar und werden weder im Video noch in der Bewertung verwendet; sie dokumentieren nur, warum wir vor dem finalen Lauf etwas geändert haben.

| Policy | Erfolg | Prompt-Tok. Ø | Compl.-Tok. Ø | Peak Ctx Ø | Steps Ø | Wall Ø | Stop-Gründe |
|---|---|---|---|---|---|---|---|
| P0 full_replay | 4/7 | 13.106 | 541 | 6.087 | 4,9 | 8,9 s | 3× context_limit |
| P1 sliding_window (k=3) | 5/7 | 28.529 | 843 | 5.497 | 8,4 | 26,3 s | 1× max_steps |
| P2 observation_shaping | 5/7 | 51.363 | 846 | 4.267 | 13,0 | 32,1 s | 2× max_steps |
| P3 compaction (6.000) | 5/7 | 33.458 | 2.418 | 4.420 | 11,1 | 42,2 s | 1× max_steps |

Beobachtungen:
- **P0 scheitert nur am Fenster:** alle 3 Fehlschläge sind `context_limit` (unused_stages, dead_config, wrong_docstrings). Der abgelehnte Call bei unused_stages hatte 8.720 Tokens, davon **7.488 Observations** (86 %).
- **Schwerste Fragen:** `explore_unused_stages` und `explore_wrong_docstrings` scheitern bei allen Policies. Genau diese beiden trennen die Policies im finalen Lauf voraussichtlich, sonst sehen wir dort nur Rauschen.
- **Budget-Breakdown (fixe Basis):** Ein Request startet bei ~1.063–1.135 Tokens: System 133, **Tool-Schemas 867**, Task 63–72, bei P3 plus 63 Tokens Scratchpad-Hinweis. Die Schemas sind damit der größte fixe Posten, etwa 11 % des Fensters.
- **Am Ende der längsten Trajektorie (Step 30):**
  - P1: 3.499 Tokens (2.335 Observations)
  - P2: 7.832 Tokens (6.056 Observations, knapp unter dem Limit)
  - P3: 1.462 Tokens (390 Scratchpad/Summary, 0 Observations direkt nach einer Compaction)
- **P3:** 3 Compactions bei unused_stages, 2 bei dead_config, **8 bei wrong_docstrings** (Thrashing: Der Agent liest Dateien, die Compaction schlägt zu, und er liest sie erneut). `notes_read` kam nach praktisch jeder Compaction (3/3, 2/2, 7/8). Keine Fallback-Summary nötig.
- **Erste Antwort auf die Lecture-5-These:** Kuration ist in unseren Daten **nicht** billiger. P1–P3 brauchen 2–4× so viele Prompt-Tokens wie P0, weil die Trajektorien länger werden (verlorene Informationen werden neu gelesen) und P3 zusätzlich Summary-Calls bezahlt. Besser ist sie nur, weil P0 am Fenster scheitert. Muss im finalen Lauf mit 3 Runs bestätigt werden.
- **Offene Frage zum Tuning:** P2 läuft zweimal in `max_steps` und erreicht bei Step 30 fast das Limit. Die Caps sind evtl. zu aggressiv (Information fehlt → neu lesen) oder für alte Steps zu großzügig. Vor dem finalen Lauf entscheiden, ob wir das tunen oder so lassen.
