# Publishing to Excalidraw+

`scripts/publish.py board.excalidraw "<name>"` creates a new board in the collection **Main**, fills it
with the whole file, and prints its link (`https://app.excalidraw.com/s/5hCHI8t6PZ6/<id>`).

- **Always a new board.** Never PUT into an existing board: PUT replaces everything on it.
- **Key:** read from `~/.config/excalidraw/api-key` by the script. Never print it.
- **Only Main:** the key reaches no other collection. The user can move the board in the app.
- **Size:** a 25 MB board (45 section screenshots) uploaded in 10 seconds. No limit was hit.
- **If filling fails after the board was created:** the script stops with the API's message, and an
  empty board is left in Main. Fix the cause, then fill that same board with
  `publish.py board.excalidraw "<name>" <board id>` instead of creating another one. Tell the user the
  board's name if it stays empty.
- The API wants the file as `section-scan board` writes it: `type`, `version`, `source`, `elements` (each
  with its `index`), `appState`, `files`. Don't strip any of them.
