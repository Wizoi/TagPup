# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-30 ra-nr worker (GitHub runs 52803174075, 52839560706, 52842004570) | wrong: the installer's three test files ran past the test layer's 600 s in GitHub's pool on every full run since 2026-12-28 (passed alone there in 52842004570), because the tests' own PowerShell commands inherited the runner's PSModulePath: the rights reader (`Installer.rights`, 28 reads in the make-the-home file alone), `owned_by_administrators`, `running_account_as_sddl`, the DACL setter and the repair's read of its temp folder; #6187's cut confined the installer's runs alone. A cmdlet outside PowerShell's core (Get-Acl, New-Object) is looked for through every module on the path: here 400 stub modules there made a first Get-Acl 8.5 s against 0.2 s with Windows PowerShell's own, and in 52842004570 each read took 30-40 s; a module first on the path exporting Get-Acl is the one run. user action: every full run on GitHub | fixed -- one `server_installer.powershell` runs the tests' own commands with Windows PowerShell's own modules (`OWN_MODULES`, the installer runs' too); test_on_a_machine_whose_module_path_holds_other_modules_each_read_of_rights_is_powershells_own failed on the old harness (the planted Get-Acl ran) and passes; wrote 0 |
