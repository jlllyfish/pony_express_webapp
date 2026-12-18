param([string]$config = "contrat_pedagogique", [switch]$generer, [switch]$colonnes, [string]$tables = "", [switch]$tout, [switch]$reference, [switch]$comparer)

Set-Location $PSScriptRoot
# le code du projet (src\pony_express) est trouvé sans installation préalable
$env:PYTHONPATH = "$PSScriptRoot\src"
Get-Content .env | Where-Object { $_ -match '^\s*[^#].*=' } | ForEach-Object {
    $k, $v = $_ -split '=', 2
    Set-Item "env:$($k.Trim())" $v.Trim()
}

if ($tout) {
    # vérifie les 12 kits d'un coup ; rapport complet dans verification.txt
    $kits = "contrat_pedagogique", "contrat_financier", "attestation_presence",
            "contrat_pedagogique_groupe", "contrat_financier_groupe", "attestation_presence_groupe",
            "contrat_pedagogique_personnel", "contrat_financier_personnel", "attestation_presence_personnel",
            "contrat_expert_invite", "contrat_financier_expert", "attestation_presence_expert"
    Remove-Item verification.txt -ErrorAction SilentlyContinue
    Remove-Item snapshots\dernier -Recurse -ErrorAction SilentlyContinue
    # un seul processus : chaque table Grist n'est lue qu'une fois pour les 12 kits
    .\.venv\Scripts\python.exe check_mapping.py @kits --limit 0 --compile --snapshot snapshots\dernier 2>&1 |
        ForEach-Object { "$_" } | Tee-Object -FilePath verification.txt
    # -reference : cette vérification devient l'état de référence (avant optimisation)
    if ($reference) {
        Remove-Item snapshots\reference -Recurse -ErrorAction SilentlyContinue
        Copy-Item snapshots\dernier snapshots\reference -Recurse
        "`nEmpreinte de référence enregistrée dans snapshots\reference"
    }
    # -comparer : chaque PDF reçoit-il les mêmes données qu'à la référence ?
    if ($comparer) {
        "`n==================== COMPARAISON AVEC LA RÉFÉRENCE ===================="
        .\.venv\Scripts\python.exe compare_snapshots.py snapshots\reference snapshots\dernier
    }
} elseif ($colonnes) {
    .\.venv\Scripts\python.exe lister_colonnes.py $tables
} elseif ($generer) {
    .\.venv\Scripts\python.exe "src\pony_express\templates\$config.py"
    Invoke-Item generated
} else {
    .\.venv\Scripts\python.exe check_mapping.py $config --limit 0 --compile
}