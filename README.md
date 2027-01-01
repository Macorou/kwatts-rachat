# kWatts Rachat pour Home Assistant

Publie en capteurs les données de rachat de votre compte client kWatts. Lecture
seule. Complète `daxharry/hacs_kwatts` (domaine `kwatts`) sans le modifier.

Projet personnel, sans lien avec kWatts. Il utilise l'API interne, non
documentée, de `apps.kwatts.fr` : elle peut changer sans préavis.

## Installation

### À la main

1. Copier `custom_components/kwatts_rachat` dans le dossier `custom_components`
   de Home Assistant.
2. Redémarrer Home Assistant.
3. Paramètres > Appareils et services > Ajouter une intégration > « kWatts Rachat ».
4. Saisir l'e-mail et le mot de passe du compte kWatts.

### Avec HACS

HACS > menu ⋮ > Dépôts personnalisés > `https://github.com/Macorou/kwatts-rachat`,
catégorie « Intégration », puis télécharger « kWatts Rachat » et redémarrer.

## Identifiants

Le mot de passe est enregistré **chiffré** dans la configuration de Home
Assistant ; l'e-mail reste en clair. La clé est dans un fichier à part,
`.storage/kwatts_rachat.key`. Cela empêche de lire le mot de passe dans la seule
configuration, mais **pas** avec tous les fichiers de Home Assistant ou une
sauvegarde complète : la clé doit y être pour que la reconnexion soit
automatique. Gardez des sauvegardes chiffrées et un mot de passe unique.

Depuis la version 0.1.0, le mot de passe est chiffré au premier redémarrage. Les
sauvegardes faites avant le contiennent encore en clair.

Le jeton de session reste en mémoire
et est renouvelé quand kWatts le refuse. Si le mot de passe change, Home
Assistant le redemande.

## Capteurs (`sensor.kwatts_rachat_*`), actualisés toutes les 6 heures

| Capteur | Page kWatts |
|---|---|
| `solde`, `disponible`, `reserve`, `reserve_constituee` | Mes gains |
| `vente_mois_energie`, `_gains`, `_prix_moyen`, `_effet_protect` | Ma place de marché |
| `vente_precedent_*` (mêmes quatre, mois précédent) | Ma place de marché |
| `vente_annee_energie`, `vente_annee_gains` (total depuis janvier) | Ma place de marché, mois par mois |
| `vente_totale_energie`, `vente_totale_gains` (cumul depuis la mise en service, jamais remis à zéro) | Ma place de marché, mois par mois |
| `donnees_enedis_jusquau` | Ma place de marché |
| `estimation_mois_energie`, `estimation_mois_gains` | Tableau de bord |
| `prevision_annuelle`, `realise_annee` | Mes gains |
| `prix_pre_positif` (dernier mois publié) | Conditions de marché |
| `contrat` (commission, durée, dates en attributs) | Contrat |
| `protect_fin` (coût mensuel en attribut) | kWatts Protect |

Les ventes réelles (`vente_*`) sont calculées avec les données Enedis et ont
quelques jours de retard. L'estimation du tableau de bord va plus loin : les deux
chiffres diffèrent, c'est normal.

## Limites

- `realise_annee` n'a été observé qu'à zéro : il passe à « inconnu » si kWatts
  renvoie une forme différente de celle attendue.
- Les factures et versements ne sont pas repris.

## Tests

Avec `pytest-homeassistant-custom-component` installé :

```powershell
$env:PYTHONPATH="tests\win_stubs"; python -m pytest
```

Sous Linux, `PYTHONPATH` n'est pas nécessaire.
