"""Compare deux empreintes de check_mapping.py --snapshot (avant / après une modification du code).

    python compare_snapshots.py snapshots/reference snapshots/dernier

Identique = chaque PDF reçoit exactement les mêmes données qu'avant.
"""
import difflib
import json
import sys
from pathlib import Path


def charger(dossier: Path) -> dict[str, dict]:
    return {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted(dossier.glob("*.json"))}


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    avant, apres = (charger(Path(d)) for d in sys.argv[1:])
    if not avant:
        raise SystemExit(f"Aucune empreinte dans {sys.argv[1]} : lancer d'abord .\\lancer.ps1 -tout -reference")
    differences = 0
    for kit in sorted(avant.keys() | apres.keys()):
        a, b = avant.get(kit), apres.get(kit)
        if a is None or b is None:
            print(f"✘ {kit:32} absent {'avant' if a is None else 'après'}")
            differences += 1
            continue
        changes = [n for n in sorted(a.keys() | b.keys()) if a.get(n) != b.get(n)]
        if not changes:
            print(f"✔ {kit:32} identique ({len(a)} PDF)")
            continue
        differences += 1
        print(f"✘ {kit:32} {len(changes)} PDF différent(s)")
        for nom in changes[:3]:
            if nom not in a or nom not in b:
                print(f"    {nom} : présent seulement {'après' if nom not in a else 'avant'}")
                continue
            # un paramètre par ligne pour un diff lisible
            sa, sb = (x.replace(",", ",\n").splitlines() for x in (a[nom], b[nom]))
            diff = [l for l in difflib.unified_diff(sa, sb, lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("+++", "---")]
            print(f"    {nom} :")
            for l in diff[:6]:
                print(f"      {l[:150]}")
    print("\nRésultat : " + ("identique" if not differences else f"{differences} kit(s) différent(s)"))
    sys.exit(1 if differences else 0)


if __name__ == "__main__":
    main()
