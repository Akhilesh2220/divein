# DiveIn 🌊

DiveIn is a Python CLI for saving SSH hosts and connecting by ID or nickname. It uses your installed OpenSSH client, with an interactive host list powered by Typer and Rich.

## Installation

Requires Python 3.9+ and a POSIX system (Linux or macOS) with `ssh` installed. Password automation and database locking use POSIX APIs; Windows is not supported.

```bash
git clone https://github.com/Akhilesh2220/divein.git
cd divein
python3 -m pip install -e .
```

## Usage

```bash
divein add                     # Add a host interactively
divein                         # Open the searchable host picker
divein list                    # Open the same picker
divein 1                       # Connect by ID
divein production-server       # Connect by nickname
divein show 1                  # Show details, with passwords hidden
divein update 1                # Edit a host
divein rm 2-5,old-server        # Review and confirm deletion
divein migrate                 # Upgrade legacy credentials
divein rotate                  # Change master passwords
```

Type in the picker to filter by nickname, address, username, port or group. Use ↑/↓ to select and Enter to connect. Esc clears the search, then exits when it is empty. The picker returns after each connection and shows whether the master password is unlocked for this session.

| Shortcut | Action |
| --- | --- |
| Ctrl+A | Add a host |
| Ctrl+E | Edit the selected host |
| Ctrl+D | Review and delete the selected host |
| Ctrl+F | Toggle favorite |
| Ctrl+G | Set or clear a group |
| Ctrl+L | Lock the session and forget remembered master passwords |
| Ctrl+Q | Quit |

Favorites appear first, followed by recently connected hosts. Recency is recorded after a successful SSH session closes, including connections made with direct commands. The current search and selection are preserved when returning to the picker. Redirected output, such as `divein list > hosts.txt`, produces a plain table without opening the picker. With no hosts, the interactive picker offers to add the first one.

Add and edit ask for `key` or `password` authentication first and show only the relevant authentication prompts. Common `id_*` key files in `~/.ssh` can be selected by number, or you can enter a custom path. Edit defaults show existing values; Enter retains them and `-` explicitly clears the nickname or group. Review the connection and authentication changes before saving. Cancelling leaves the database unchanged and does not ask for the master password.

IDs remain unchanged when other hosts are deleted, and deleted IDs are not reused. Nicknames must be unique, start with a letter or underscore, and contain only letters, digits, underscores, dots or hyphens. Command names are reserved.

Choose an existing SSH key file or supply an SSH password. `~` in key paths is expanded. Key authentication is handled by OpenSSH, including its key-passphrase prompts and SSH agent support. Stored password authentication explicitly selects SSH password authentication; keyboard-interactive/MFA flows are not automated.

## Host verification

DiveIn requires OpenSSH to ask before trusting an unknown host and uses its normal known-hosts files. Verify a new host's fingerprint through a trusted channel before accepting it. Changed host keys are rejected. DiveIn never automatically accepts a host key and never disables the known-hosts file.

## Credentials and migration

New passwords use Fernet authenticated encryption with a random 16-byte salt and PBKDF2-HMAC-SHA256 (480,000 iterations). The version 2 encrypted payload also authenticates the nickname, username, address, port, key path and handshake field. Editing these details requires unlocking and re-encrypting the credential. The handshake field is retained for legacy compatibility and does not configure SSH.

New master passwords must contain at least 12 characters and are entered once, without a confirmation prompt. Use a strong, unique passphrase. An unlocked master password is reused in memory for this running DiveIn process, including connections and updates in the picker and hosts sharing a password during migration or rotation. Hosts using a different master password prompt separately. No master password is saved to disk; exiting DiveIn ends the session, and a separate command prompts again. Host metadata remains readable to someone who can access the database. A copied encrypted database permits offline password guessing; encryption does not protect against malware running as your user or root.

Existing plaintext and version 1 credentials cannot be used to connect until migrated. Run `divein migrate`, review each destination, enter its existing master password if encrypted, then enter a master password for the upgraded credential if a suitable one is not already unlocked. Migration saves only after every selected record succeeds. Old credentials have no authenticated destination, so review is essential. `show` never reveals plaintext passwords.

`divein rotate` unlocks every encrypted credential with its current master password and re-encrypts all of them under one new master password. It prompts once for each distinct current master password and once for the new master password, and writes only after all unlocks succeed. Forgotten master passwords cannot be recovered.

## Storage and recovery

Data lives in `~/.divein/database.json`. The directory uses mode `0700`; database, lock, counter and backup files use `0600`. Existing permissions are tightened when files are opened. Storage rejects symlinks and files owned by another user.

Mutating commands lock storage for the entire read/edit/save operation, including prompts. A second process waits until the first finishes. Writes use a temporary file, flush it to disk, then replace the database atomically. Invalid or unreadable databases cause an error instead of being treated as empty.

Before replacing a valid database, DiveIn saves its previous contents to `database.json.bak`. It skips this backup when the previous database contains plaintext passwords. The backup holds only one previous version and can retain credentials encrypted under an old master password after rotation; protect or retire old backups as appropriate. External backups from older versions may contain plaintext passwords.

To recover, stop all DiveIn processes, preserve the damaged database separately, then copy a known-good backup to `database.json` and set its mode to `0600`. Keep `next-id` to prevent reuse of previously allocated IDs. DiveIn validates the restored data on the next command; legacy backups may require migration again.

## Development

```bash
python3 -m pip install -e '.[test]'
python3 -m pytest -q
```

CI runs regression tests on Python 3.9 and 3.13 and audits installed dependencies with `pip-audit`. SSH command construction, interactive authentication, and picker key sequences are tested without connecting to remote servers.
