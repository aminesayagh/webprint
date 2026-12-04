# Publishing to Excalidraw+

`scripts/publish.py board.excalidraw "<name>"` creates a new board in the configured collection, fills
it with the whole file, and prints its link (`https://app.excalidraw.com/s/<workspace>/<id>`).

- **Always a new board.** Never PUT into an existing board: PUT replaces everything on it.
- **Settings:** each from an environment variable, or else from a file in `~/.config/excalidraw/`:
  `EXCALIDRAW_API_KEY` (`api-key`), `EXCALIDRAW_WORKSPACE` (`workspace`), `EXCALIDRAW_COLLECTION`
  (`collection`). The script checks all three before creating anything. Never print the key.
- **One collection:** the board goes to the configured collection. The user can move it in the app.
- **Size:** `section-scan board` aims to keep the images under 15 MB in the file (WebP, shrunk if needed),
  and warns when it can't: then expect the upload to fail. A 513 MB board of
  long 2× PNG pages broke the upload ("Broken pipe"); 25 MB uploaded in 10 seconds.
- **If filling fails after the board was created:** the script stops with the error and prints the
  command that fills that same board (`publish.py board.excalidraw "<name>" <board id>`): use it instead of
  creating another one. Tell the user the
  board's name if it stays empty.
- The API wants the file as `section-scan board` writes it: `type`, `version`, `source`, `elements` (each
  with its `index`), `appState`, `files`. Don't strip any of them.
