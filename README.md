# Purgeur LaTeX et Markdown

Transforme un cours LaTeX (`.tex`) ou Markdown (`.md`) en texte simple, lisible avec un lecteur d'écran.

`$\sum_{k=0}^{n} \frac{1}{2k}$` devient `sum_(k=0)^n 1/(2k)`.

Il faut seulement Python 3, sans bibliothèque à installer.

    python purgeur.py cours.tex
    python purgeur.py cours.md --ecran

Le résultat est écrit à côté du fichier, en `.txt`. Un `.txt` existant n'est jamais remplacé sans `--ecraser`.

Les macros se personnalisent dans `macros-perso.txt`. Tout est expliqué dans [DOCUMENTATION.md](DOCUMENTATION.md).

Tests :

    python test_purgeur.py
    python test_nouveautes.py
