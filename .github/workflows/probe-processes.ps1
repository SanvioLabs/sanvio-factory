# Probe only (#1052): every 5 minutes, the test-related processes, their parents and command lines.
for ($i = 1; $i -le 13; $i++) {
  Start-Sleep -Seconds 300
  Get-CimInstance Win32_Process |
    Where-Object { $_.Name -match '^(git|git-remote-[a-z]+|python[0-9.]*|py|bash|sh|cmd|agent|claude|gh|codex|az|sandbox-exec|ollama|kiro-cli|opencode|copilot|goose|uname|cat|sleep|test)\.exe$' -and $_.CommandLine -notmatch 'Runner\.|actions-runner|hosted-compute' } |
    Select-Object ProcessId, ParentProcessId, Name, CreationDate, CommandLine |
    Format-List | Out-String -Width 4000 | Set-Content "windows-suite/processes-$i.txt"
}
