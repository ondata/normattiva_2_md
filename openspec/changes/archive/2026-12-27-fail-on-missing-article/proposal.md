# Change: errore se l'articolo richiesto non esiste

## Why

Con `--art 999` o `~art999` la CLI scrive un file con la sola intestazione ed esce con 0. Uno script lo scambia per una conversione riuscita.

## What Changes

- **BREAKING** se l'articolo non esiste nell'atto la CLI non scrive nulla, mostra un errore su stderr ed esce con 1
- Gli articoli negli allegati (codici) vengono estratti, usando il numero di allegato dell'URN (#33)
- L'API Python restituisce già `None` se l'articolo non esiste, e segue le stesse regole per gli allegati

## Impact

- Affected specs: cli-interface, markdown-conversion
- Affected code: `src/normattiva2md/xml_parser.py`, `src/normattiva2md/akoma_utils.py`, `src/normattiva2md/api.py`, `src/normattiva2md/markdown_converter.py`, `src/normattiva2md/cli.py`
