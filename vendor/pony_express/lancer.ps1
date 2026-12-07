param([string]$config = "contrat_pedagogique", [switch]$generer, [switch]$colonnes, [string]$tables = "", [switch]$tout)

Set-Location $PSScriptRoot
# le code du projet (src\pony_express) est trouvé sans installation préalable
$env:PYTHONPATH = "$PSScriptRoot\src"
Get-Content .env | Where-Object { $_ -match '^\s*[^#].*=' } | ForEach-Object {
    $k, $v = $_ -split '=', 2
    Set-Item "env:$($k.Trim())" $v.Trim()
}

if ($tout) {
    # vérifie les 9 kits d'un coup ; rapport complet dans verification.txt
    $kits = "contrat_pedagogique", "contrat_financier", "attestation_presence",
            "contrat_pedagogique_groupe", "contrat_financier_groupe", "attestation_presence_groupe",
            "contrat_pedagogique_personnel", "contrat_financier_personnel", "attestation_presence_personnel"
    Remove-Item verification.txt -ErrorAction SilentlyContinue
    $bilan = @()
    foreach ($kit in $kits) {
        "`n==================== $kit ====================" | Tee-Object -FilePath verification.txt -Append
        $sortie = .\.venv\Scripts\python.exe check_mapping.py $kit --limit 0 --compile 2>&1 | ForEach-Object { "$_" }
        $sortie | Tee-Object -FilePath verification.txt -Append
        $resultat = ($sortie | Where-Object { $_ -match "R.sultat" } | Select-Object -Last 1)
        if (-not $resultat) { $resultat = "ERREUR (voir verification.txt)" }
        $bilan += "{0,-32} {1}" -f $kit, $resultat
    }
    "`n==================== BILAN ====================" | Tee-Object -FilePath verification.txt -Append
    $bilan | Tee-Object -FilePath verification.txt -Append
} elseif ($colonnes) {
    .\.venv\Scripts\python.exe lister_colonnes.py $tables
} elseif ($generer) {
    .\.venv\Scripts\python.exe "src\pony_express\templates\$config.py"
    Invoke-Item generated
} else {
    .\.venv\Scripts\python.exe check_mapping.py $config --limit 0 --compile
}