# Figma worker (vc/figma.py) - note e misure

## Come parte
Sessione `claude -p` persistente, separata dal cervello, che vede SOLO il connettore "claude.ai Figma"
(https://mcp.figma.com/mcp, gia' collegato all'account Claude) e solo 12 suoi strumenti:

    claude.exe -p --verbose --input-format stream-json --output-format stream-json
      --model claude-opus-5-5 --effort low --no-session-persistence
      --tools "" --setting-sources "" --settings '{"allowedMcpServers":[{"serverUrl":"https://mcp.figma.com/*"}],"disableAllHooks":true}'
      --allowedTools mcp__claude_ai_Figma__{create_session,use_figma,get_figma_skill,create_new_file,whoami,get_metadata,get_screenshot,search_design_system,get_libraries,get_variable_defs,generate_image,generate_vector_illustration}
      --disallowedTools mcp__claude_ai_Figma__{weave_*,*code_connect*,*shader*,...}
      --permission-prompts none --disable-slash-commands --system-prompt <PROMPT + knowledge/design.md + knowledge/figma.md>

- `allowedMcpServers` per serverUrl blocca tutti gli altri connettori claude.ai (stderr: "blocked by enterprise policy: ...": normale).
- `--strict-mcp-config` NON serve e toglierebbe anche Figma; un `--mcp-config` diretto a mcp.figma.com chiederebbe un altro login OAuth.
- Nessun prompt di permesso: gli strumenti consentiti passano, il resto e' negato in automatico.
- Connessione verificata con la control request `mcp_status` (stato "connected"); se si caricano altri server il worker si rifiuta.
- Warm-up: un turno che legge `skill://figma/figma-use/SKILL.md` (regola del server), cosi' il primo comando e' gia' pronto.
- `create_session` una volta per file: l'uuid viene ricordato (fsess) e ripassato nei messaggi (SESSIONE: ...).
- Stop: control request `interrupt` -> il turno finisce in ~0.1 s e la sessione resta usabile.
- Dopo `figma_session_max_turns` comandi: sessione nuova (le sessioni Figma per file vengono riusate).

## Misure (16 dic 2026, Opus 5.5 low)
- avvio + connettore + skill: 3.7-3.9 s (connettore 1.6-1.7 s)
- "riquadro 400x300 con cerchio rosso al centro e scritta Ciao sotto": 11.6-11.9 s, prima modifica a 10.4 s (un solo use_figma)
- "fai il cerchio blu e piu' grande": 6.8-8.0 s, stesso frame, stesso cerchio
- stop: 0.03-0.13 s
- Sonnet low (1 prova): 9.2 s / 6.3 s, risultato equivalente -> tenuto Opus 5.5 low (stesso modello del cervello).
- Il tempo e' quasi tutto il modello che scrive lo script; il server Figma risponde in ~1 s.

## Da sapere
- Le modifiche avvengono sui server Figma: il file aperto in Chrome/app cambia da solo, senza clic.
- I font installati sul PC (Clash Display, General Sans...) non sono visibili a use_figma: il worker ripiega su Inter e lo dice.
- File corrente: barra indirizzi di Chrome/Edge letta con UI Automation (senza focus), prima la finestra davanti
  poi le altre con "Figma" nel titolo (si legge solo la scheda attiva di ogni finestra). App desktop: titolo
  della finestra confrontato con le schede salvate in %APPDATA%/Figma/settings.json (puo' essere non aggiornato).
- File di prova: data/figma_scratch.json ("Voce - prova (si può cancellare)" nelle bozze).
