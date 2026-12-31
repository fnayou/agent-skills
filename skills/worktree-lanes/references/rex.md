# Rex

Apply this reference when the manager is Rex: `REX_BLOCK` is set, or the
operator names Rex. It extends [manager workspaces](manager-workspaces.md),
whose gates still govern, and uses the terms in
[the canonical terminology](terminology.md). Every command here was seen on
Rex 1.0.1 (API revision 31). On another version, `rex COMMAND --help` and
`rex api describe METHOD` are the authority.

## Map the terms

| Term | Rex |
|---|---|
| manager workspace group | a **session**, one per repository |
| manager workspace | a **tab** (a `window` in the CLI), one per lane, labelled with the lane's branch |
| manager tab | not-applicable: a Rex tab has no subdivision; report its panes as the layout |
| manager pane | a **block** |
| agent occupancy | the pane's `program_status` records and its `process` foreground |

Find the group from current inventory: the session the operator names, or the
single session whose label names the repository. When no session matches,
create one. When more than one matches, report the group as ambiguous and stop.
Naming the session per repository is the operator's standing choice, so reusing
it needs no further authorization. It still holds other lanes' tabs, and those
tabs are active work.

Pass full IDs (`session:…`, `window:…`, `block:…`). Labels and ID suffixes can
match more than one object.

## Resolve a tab's worktree

Rex records no worktree path for a tab. Resolve it from the tab's panes:

1. Read each pane's `foreground.cwd` from `process`.
2. Resolve that directory with `git -C <cwd> rev-parse --show-toplevel`. Compare
   the result with the worktree roots from `git worktree list`. Compare whole
   roots, never prefixes: a linked worktree beside the primary one, such as
   `repo.feature-x` next to `repo`, shares the primary root's path prefix.
3. The tab is a lane's manager workspace only when every pane resolves to that
   lane's root. If its panes resolve to different lanes, or to no worktree,
   report the tab as ambiguous and act on nothing in it.

The cwd is the foreground program's current directory, and it changes on
`cd`. Read it again before each gate. The tab label is a name, not evidence.

## Inventory

```sh
rex ls --json                                  # sessions: session_id, label
rex session inspect SESSION --json             # windows: window_id, label, focused_block_id, layers
rex block ls -s SESSION --json                 # blocks, each with its window_id
rex block call -s SESSION -b BLOCK process     # foreground {name, cwd}, ancestors
rex block call -s SESSION -b BLOCK program_status   # agent records: app, state
```

Classify each pane from `process` and `program_status`:

- **idle shell:** the foreground program is the pane's login shell, and
  `program_status` returns `{"records":[]}`.
- **live agent:** a record names the agent's `app`, such as `claude-code`,
  whatever its `state` is (`idle`, `working`, `done` or `blocked`).
- **foreground command:** anything else. Right after a pane opens, `process`
  names `login` for about a second. Read it again until it names the shell.

## Create a lane's tab

1. With no group session yet:
   `rex new <label> -c <worktree-root> --window <branch> --json`. Take
   `.session_id` and `.initial_windows[0].block_ids[0]` from the response.
2. Otherwise:
   `rex window new <branch> -s <session_id> -c <worktree-root> --focus=false --json`.
   Take `.window_id` and `.block_ids[0]` from the response.
3. Resolve the new pane as in [Resolve a tab's worktree](#resolve-a-tabs-worktree).
   Continue only when it resolves to the lane's root.
4. Start an agent only once `process` names the shell. Type the command with
   `rex send -s <session_id> -b <block> "env -u REX_SESSION -u REX_BLOCK <agent command>"`.
   With these IDs unset, Rex's start-up hook stays silent. Otherwise it tells
   the new agent to rename the session, and that rename would change the
   group's label for every lane in it. The agent is ready when
   `program_status` shows its record.

## Close

| Command | Effect | Kind |
|---|---|---|
| `rex block close -s S BLOCK` | closes one pane | single |
| `rex window close -s S WINDOW` | closes the tab and every pane in it | compound |
| `rex kill S` | ends the session and every program in every tab | compound, across every lane in the group |

- Closing a session's last tab has not been measured. Close a lane's tab only
  while its session holds another tab, or when the authorization also covers
  the session.
- Removing the group with `rex kill` needs authorization that covers every
  member lane reported at that moment.
- Rex runs no worktree tool. Closing a tab leaves the worktree and branch in
  place, and a merge leaves the tab in place. Read both inventories.

## Remote hosts

`rex -S HOST` reaches panes on another machine. They work in that machine's
clone. Take Git state and manager inventory on the same host, and match a
pane's cwd only against worktrees on its own host.
