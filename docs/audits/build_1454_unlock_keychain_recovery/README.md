# Build 1454: macOS Unlock Keychain Recovery

## Failure reproduced

When debrief starts while macOS is locked, the login Keychain can temporarily
reject a non-interactive read with status `-25293`. The credential remains in
Keychain, but the running process previously stayed in the model-recovery state
after the Mac was unlocked.

Observed in the installed Build 1453 log:

```text
macOS Keychain refused the current application identity, status -25293
LLMRouter started without an API key and kept model tasks pending
```

No credential value is written to this audit.

## Change

- Listen for the application becoming active after unlock.
- Retry only when the in-memory API key is empty and ConfigManager reports a
  recoverable Keychain read failure.
- Recover silently without opening the model picker.
- Resynchronize the router, model command, saved course entry, pending lesson,
  and debt generation after a successful read.
- Leave the existing recovery UI unchanged when the retry still fails.

## Verification

The regression test uses a Keychain backend that returns `-25293` on the first
read and the saved credential on the second read. It verifies that application
activation restores the router and resumes the pending course without opening
any dialog.

```text
4 targeted Keychain/model-epoch tests passed
256 config, model picker, main window, and curriculum recovery tests passed
1245 full tests passed
```

The packaged-app gates and installed-app checks are recorded after Build 1454 is
produced from the exact committed source.
