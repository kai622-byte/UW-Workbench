# Workbench for Windows 11 x64

**Private preview 1.0.0-preview.3. Use invented data in a disposable account.** This unsigned build still needs acceptance on Windows. Keep it private. Never enter customer information, a real address, an API key or a work password.

## Before you start

- Use a standard, non-elevated Windows 11 Intel or AMD x64 account, a current default browser such as Edge, and a local NTFS profile. Allow at least 2 GiB free at setup and launch, plus space for the demonstration. Spaces and Unicode are supported by the launcher. The full preview folder path must be shorter than 100 UTF-16 code units. Redirected folders, shared profiles, network drives, Windows on ARM and server editions are outside this preview.
- Ask IT for the current [Microsoft Visual C++ v14 x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170) if the runtime check fails. Setup checks for the system runtime DLLs. It does not download or install prerequisites. Windows PowerShell 5.1 and WScript.Shell shortcut automation must be available. Leave one drive letter free for a temporary mapping in this sign-in session.
- Use an isolated PC and a private browser profile. Avoid clipboard history, cloud clipboard, screen sharing, extensions and external links. Anyone with access to this account or system administrator privileges may read the evaluation data. Keep OS protections in place. If policy, application control or SmartScreen blocks the unsigned build, stop and contact the evaluator responsible for the PC.
- Obtain the expected SHA-256 independently from the owner. Compare it with the SHA-256 of the complete EXE. A checksum detects damage. It cannot authenticate the publisher. Stop on a mismatch. The installer contains the application, migrations, both browser builds, CPython 3.14.11, Windows wheels, PostgreSQL 17.12 and PostGIS 3.7.0. It runs offline without a development environment or database service.

## Install and open

1. Double-click the verified file ending in `windows-x64-setup.exe`. Confirm the current-user installation. Wait for the completion message and dismiss it. Open **UW Workbench Preview** from Start.
2. Keep the launcher open. It opens the default browser at a temporary address on `127.0.0.1`. **Open browser** reopens the current page. During setup, reloading after unlock requires a fresh launch. Never forward a port.
3. In the launcher, choose **Setup code**. It selects the text for 45 seconds. Enter that one-use code in the browser within 15 minutes. Keep the code out of screenshots and messages. Choose **Local rehearsal** and continue through the records, original files, accounts and service settings.
4. Choose **Check settings**. Verify the local database and originals paths. Two synthetic accounts are created. AI, external providers, UW Intelligence, web research, mail and scheduling stay off. Only the local profile is accepted. Review the destinations, tick the confirmation and choose **Save configuration**.
5. Keep the launcher open while it checks the profile and stores, creates the private cluster on first use, applies migrations and verifies the schema and access. A new browser page opens for sign-in. In the launcher choose **Underwriter code** to try Intake, or **Administrator code** for the second account. Enter the new code once within 15 minutes. A fresh install opens with no submissions.
6. On **Intake**, upload an invented email with an attachment. Without AI the email waits for a person. Choose **A new submission** and **Add a broker**, enter an invented broker and office, then supply the invented insured name and choose **Save decision**. Open the email again and check the submission link. Download its attachment. Close the browser tab and choose **Stop Workbench** in the launcher. Wait for the window to close. Opening from Start again goes straight to sign-in with fresh codes. Verify the same submission and attachment in Intake.

Closing a browser tab leaves the service running. Closing the launcher requests the same graceful stop as its Stop button. A forced exit can interrupt work. Windows job supervision bounds the lifetime of child processes. If a temporary drive remains after a crash, sign out and sign back in before retrying.

## Data and recovery

The local launcher retries pending removals and verifies original files against their database digests before opening a book. An extra, missing or changed file blocks opening. Keep the entire user state together for recovery. Preserve removal receipts and holds when checking a restore. Signing the installer, qualifying the native reader process and testing device policy require a separate Windows acceptance run. The portable checks do not approve an unsigned build.

The installation root is `%LOCALAPPDATA%\UW Workbench Preview`. The current user's access list protects this folder. Startup refuses changed permissions, links and junctions. A transient [DOS drive mapping](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-definedosdevicew) lets database tools use an ASCII path. The database uses a fresh IPv4 loopback port with SCRAM authentication and distinct random credentials for migration and runtime. The browser uses separate one-time codes. There is no shared Windows identity gateway or managed identity here. The separate POSIX installation guide describes the customer deployment options.

| Place | Handling |
| --- | --- |
| `Program` | Replaceable files checked against the manifest. Add nothing here. |
| `State` | One private set including profile, receipt, cluster, credentials and originals. Keep it together. |
| `Staging` and `Previous` | Installer working folders. Leave them to setup. |
| Root markers and lock | Preserve these with the installation. They identify the owner and prevent downgrades and concurrent use. |

**Back up before maintenance.** Stop the app. With it offline, make one protected snapshot of the entire State folder with its permissions and record the build and installer hash. Treat it as confidential. Restore only as one matched set in the same protected account, with the original verified build or a supported upgrade. Never copy just the database or originals. Retain the previous complete backup until the restored app and attachment have been checked.

- **Repair or upgrade** by closing Workbench and rerunning the same or a newer verified setup. Setup stages the files, checks them and replaces the program. The next launch checks and migrates the existing stores. Only the packaged PostgreSQL major version is in scope. An older build cannot replace a newer installation, including after removal.
- **Interrupted setup** can be retried from the same installer. An interrupted launch can resume a matching store claim. A failed first database creation may leave a private `initialising-*` folder. Keep it with State during diagnosis. Stop on a changed profile, unrecognized content, missing half of a completed pair or ownership mismatch. Investigate with the operator and restore the complete backup. Never invent a marker, overwrite unknown files or relax access checks.
- **Removal** is under Settings → Apps → Installed apps → UW Workbench Preview → Uninstall. The shortcut, program and per-user registration are removed. State and installation markers stay available for reinstallation. A small cleanup process removes the running image after exit. A blocked cleanup may leave `uninstalling.exe` in the protected root. Discard the disposable account under local retention rules when finished.

## Automation and native acceptance

For silent setup run the verified installer with `--silent`. For silent removal run `Program\Workbench.exe --uninstall --silent` from the installation root. Wait for process exit. Silent setup never saves a profile. The launcher supports `--no-browser` for a foreground test session without a desktop window and `--stop` to request shutdown from a second process. Wait for the first process to exit. Never pass a proof or password on a command line.

| Exit code | Meaning |
| --- | --- |
| 0 | Completed, or interactive confirmation declined |
| 1 | Check Windows version, desktop policy, prerequisites, space and the protected store pair |
| 2 | Stop active Workbench or setup first |
| 3 | Check ownership, NTFS access and redirection |
| 4 | Obtain the installed build or a newer one |
| 5 | Check the release, repair missing or damaged files and investigate additions |
| 6 | Resolve a conflicting shortcut or per-user registration |

Use a **new disposable standard account** for the automated smoke check. Keep `windows-smoke.ps1` and `windows-probe.py` together. The script refuses an existing installation. It creates synthetic records, tests rejection of a broad ACL on an empty probe file, simulates a newer build and interrupted replacement, damages a test asset, repairs it, removes and reinstalls, checks the attachment again, removes the app a second time, and leaves the last preserved state for inspection. It checks the installer checksum before execution. Run it only where local policy permits.

```powershell
.\windows-smoke.ps1 -Installer '.\path to the verified setup.exe' -Sha256 '<owner-supplied 64 hex digits>'
```

Separately exercise the interactive steps above in a fresh account whose profile path contains a space and a non-ASCII character. Check Start, Installed apps, browser launch, keyboard use, all code buttons, timeout, normal stop and restart. Check a blocked prerequisite and forced launcher exit in a disposable session. Verify the child processes and listeners disappear and the paired stores recover. Qualify a real upgrade when a second Windows release exists. Do not approve distribution based on portable tests alone.

## Rebuilding on Apple silicon

Use a clean checkout, CPython 3.14, uv 0.13.7, Node 24.22.3, pnpm 10.28.0 with its locked store populated, and Go 1.27.5. The [Go download listing](https://go.dev/dl/) gives the macOS arm64 toolchain archive. The SHA-256 used here is `fc3e42ad253316ca380b8c79650e5949a2070035240bcba14020400eef19d2b0`. Keep tool and module caches isolated. The Go module declares its checksum in `scripts/windows/go.sum`. The Python build accepts only hashed, locked binary wheels. The builder pins the archive URLs and SHA-256 values and records them in the manifest.

```sh
umask 077
export GOTOOLCHAIN=local
(cd scripts/windows && go mod download && go mod verify && go test ./... && GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go vet ./...)
python3.14 -I scripts/build-windows.py "$HOME/.local/share/private-uw-output" "$HOME/.local/share/private-uw-cache"
```

Use a fresh output location outside Git for each build. The archive cache can be prefilled. Check [CPython](https://www.python.org/downloads/release/python-31411/) and [EDB](https://get.enterprisedb.com/postgresql/postgresql-17.12-4-windows-x64-binaries.zip.sha256) against their published SHA-256 values. The [OSGeo Windows PostgreSQL 17 directory](https://download.osgeo.org/postgis/windows/pg17/) supplied a legacy MD5 sidecar. Its SHA-256 pin was calculated locally after download, with the sidecar used only as a cross-check. Independent publisher assurance, dependency and redistribution review, production approval and signing remain outstanding. Keep this build private.
